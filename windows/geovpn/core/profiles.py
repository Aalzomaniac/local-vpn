"""WireGuard profile storage, parsing, validation, and full-tunnel enforcement."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

FULL_TUNNEL_ALLOWED_IPS = "0.0.0.0/0, ::/0"
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_-]+")


def app_data_dir() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home() / ".config"))
    d = base / "GeoVPN"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class ProfileInfo:
    name: str
    path: str
    endpoint: str = ""
    address: str = ""
    dns: str = ""
    allowed_ips: str = ""
    country_label: str = "Custom"

    @property
    def is_full_tunnel(self) -> bool:
        norm = self.allowed_ips.replace(" ", "")
        return "0.0.0.0/0" in norm


@dataclass
class GeoVpnConfig:
    active_profile: str = ""
    dns_override: str = ""
    profiles_meta: dict[str, dict[str, str]] = field(default_factory=dict)

    @classmethod
    def path(cls) -> Path:
        return app_data_dir() / "config.json"

    @classmethod
    def load(cls) -> "GeoVpnConfig":
        p = cls.path()
        if not p.exists():
            return cls()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            return cls(
                active_profile=str(raw.get("active_profile", "")),
                dns_override=str(raw.get("dns_override", "")),
                profiles_meta=dict(raw.get("profiles_meta", {})),
            )
        except Exception:
            return cls()

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")


def sanitize_profile_name(raw_name: str) -> str:
    cleaned = SAFE_NAME_RE.sub("-", raw_name.strip()).strip("-_")
    return (cleaned or "server")[:32]


def parse_wg_config(text: str) -> dict[str, str]:
    """Parse key WireGuard fields from an INI-style .conf text."""
    result: dict[str, str] = {}
    section = ""
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        k = key.lower()
        if section == "interface" and k in {"privatekey", "address", "dns", "mtu"}:
            result[k] = value
        elif section == "peer" and k in {"publickey", "presharedkey", "endpoint", "allowedips"}:
            result[k] = value
    return result


def validate_wg_config(text: str) -> tuple[bool, str]:
    fields = parse_wg_config(text)
    if "privatekey" not in fields:
        return False, "Missing [Interface] PrivateKey."
    if "publickey" not in fields:
        return False, "Missing [Peer] PublicKey."
    if "endpoint" not in fields:
        return False, "Missing [Peer] Endpoint (host:port)."
    return True, "Valid WireGuard configuration."


def rewrite_allowed_ips(text: str, allowed_ips: str = FULL_TUNNEL_ALLOWED_IPS) -> str:
    """Ensure [Peer] AllowedIPs uses full-tunnel routing for geo-lock bypass."""
    lines = text.splitlines()
    out: list[str] = []
    section = ""
    replaced = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if section == "peer" and not replaced:
                out.append(f"AllowedIPs = {allowed_ips}")
                replaced = True
            section = stripped[1:-1].strip().lower()
            out.append(line)
            continue
        if section == "peer" and stripped.lower().startswith("allowedips"):
            out.append(f"AllowedIPs = {allowed_ips}")
            replaced = True
            continue
        out.append(line)
    if section == "peer" and not replaced:
        out.append(f"AllowedIPs = {allowed_ips}")
    return "\n".join(out) + "\n"


def rewrite_dns(text: str, dns: str) -> str:
    """Replace or insert [Interface] DNS line."""
    if not dns.strip():
        return text
    lines = text.splitlines()
    out: list[str] = []
    section = ""
    replaced = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if section == "interface" and not replaced:
                out.append(f"DNS = {dns.strip()}")
                replaced = True
            section = stripped[1:-1].strip().lower()
            out.append(line)
            continue
        if section == "interface" and stripped.lower().startswith("dns"):
            out.append(f"DNS = {dns.strip()}")
            replaced = True
            continue
        out.append(line)
    if section == "interface" and not replaced:
        out.append(f"DNS = {dns.strip()}")
    return "\n".join(out) + "\n"


class ProfileStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.dir = base_dir if base_dir is not None else (app_data_dir() / "profiles")
        self.dir.mkdir(parents=True, exist_ok=True)

    def list_profiles(self, meta: dict[str, dict[str, str]] | None = None) -> list[ProfileInfo]:
        items: list[ProfileInfo] = []
        meta = meta or {}
        for conf in sorted(self.dir.glob("*.conf")):
            try:
                text = conf.read_text(encoding="utf-8")
            except Exception:
                continue
            fields = parse_wg_config(text)
            name = conf.stem
            items.append(
                ProfileInfo(
                    name=name,
                    path=str(conf),
                    endpoint=fields.get("endpoint", ""),
                    address=fields.get("address", ""),
                    dns=fields.get("dns", ""),
                    allowed_ips=fields.get("allowedips", ""),
                    country_label=meta.get(name, {}).get("country_label", "Custom"),
                )
            )
        return items

    def save_profile(
        self,
        name: str,
        conf_text: str,
        enforce_full_tunnel: bool = True,
        dns_override: str = "",
    ) -> tuple[bool, str, Path | None]:
        ok, msg = validate_wg_config(conf_text)
        if not ok:
            return False, msg, None
        safe_name = sanitize_profile_name(name)
        text = conf_text.strip() + "\n"
        if enforce_full_tunnel:
            text = rewrite_allowed_ips(text, FULL_TUNNEL_ALLOWED_IPS)
        if dns_override.strip():
            text = rewrite_dns(text, dns_override.strip())
        dest = self.dir / f"{safe_name}.conf"
        dest.write_text(text, encoding="utf-8")
        return True, safe_name, dest

    def read_profile(self, name: str) -> str:
        dest = self.dir / f"{sanitize_profile_name(name)}.conf"
        return dest.read_text(encoding="utf-8")

    def delete_profile(self, name: str) -> bool:
        dest = self.dir / f"{sanitize_profile_name(name)}.conf"
        if dest.exists():
            dest.unlink()
            return True
        return False
