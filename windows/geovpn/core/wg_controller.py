"""Controller for the official WireGuard for Windows tunnel service."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

WIREGUARD_INSTALL_URL = "https://www.wireguard.com/install/"


def find_wireguard_exe() -> str | None:
    if found := shutil.which("wireguard.exe") or shutil.which("wireguard"):
        return found
    candidates = [
        Path(r"C:\Program Files\WireGuard\wireguard.exe"),
        Path(r"C:\Program Files (x86)\WireGuard\wireguard.exe"),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def service_name_for(profile_path: str | Path) -> str:
    stem = Path(profile_path).stem
    return f"WireGuardTunnel${stem}"


def is_tunnel_active(profile_path: str | Path) -> bool:
    if sys.platform != "win32":
        return False
    svc = service_name_for(profile_path)
    try:
        proc = subprocess.run(
            ["sc", "query", svc],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return "RUNNING" in (proc.stdout or "")
    except Exception:
        return False


def connect_tunnel(profile_path: str | Path) -> tuple[bool, str]:
    wg_exe = find_wireguard_exe()
    if not wg_exe:
        return (
            False,
            "WireGuard for Windows is not installed. Click 'Install WireGuard' in Setup & Info first.",
        )
    conf = Path(profile_path)
    if not conf.exists():
        return False, f"Profile file not found: {conf}"
    try:
        proc = subprocess.run(
            [wg_exe, "/installtunnelservice", str(conf)],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0:
            return True, f"Connected tunnel '{conf.stem}'."
        err = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip()
        return False, f"Could not start tunnel (try running GeoVPN as Administrator): {err}"
    except Exception as exc:
        return False, f"Tunnel start error: {exc}"


def disconnect_tunnel(profile_name: str) -> tuple[bool, str]:
    wg_exe = find_wireguard_exe()
    if not wg_exe:
        return False, "WireGuard for Windows is not installed."
    try:
        proc = subprocess.run(
            [wg_exe, "/uninstalltunnelservice", profile_name],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0:
            return True, f"Disconnected tunnel '{profile_name}'."
        err = (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip()
        return False, f"Disconnect error (try running as Administrator): {err}"
    except Exception as exc:
        return False, f"Disconnect error: {exc}"
