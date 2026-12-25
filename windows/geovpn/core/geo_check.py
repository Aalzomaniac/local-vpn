"""Public IP, country, and ISP lookup to verify geo-lock bypass."""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass


@dataclass
class GeoStatus:
    ok: bool
    ip: str = "Unknown"
    country: str = "Unknown"
    country_code: str = ""
    city: str = ""
    isp: str = ""
    error: str = ""


def _get_json(url: str, timeout: float = 7.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "GeoVPN/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def check_public_geo() -> GeoStatus:
    # Primary: ipapi.co
    try:
        data = _get_json("https://ipapi.co/json/")
        if data.get("ip"):
            return GeoStatus(
                ok=True,
                ip=str(data.get("ip", "")),
                country=str(data.get("country_name", "Unknown")),
                country_code=str(data.get("country_code", "")),
                city=str(data.get("city", "")),
                isp=str(data.get("org", "")),
            )
    except Exception:
        pass

    # Fallback: ipinfo.io
    try:
        data = _get_json("https://ipinfo.io/json")
        if data.get("ip"):
            return GeoStatus(
                ok=True,
                ip=str(data.get("ip", "")),
                country=str(data.get("country", "Unknown")),
                country_code=str(data.get("country", "")),
                city=str(data.get("city", "")),
                isp=str(data.get("org", "")),
            )
    except Exception as exc:
        return GeoStatus(ok=False, error=f"Could not check public IP: {exc}")

    return GeoStatus(ok=False, error="No response from geo lookup services.")
