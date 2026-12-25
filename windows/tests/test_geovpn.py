"""Unit tests for GeoVPN WireGuard profile parsing and full-tunnel enforcement."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from geovpn.core.profiles import (
    FULL_TUNNEL_ALLOWED_IPS,
    ProfileStore,
    parse_wg_config,
    rewrite_allowed_ips,
    rewrite_dns,
    validate_wg_config,
)

SAMPLE_CONF = """[Interface]
PrivateKey = AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=
Address = 10.66.66.2/24
DNS = 8.8.8.8

[Peer]
PublicKey = BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=
Endpoint = 203.0.113.10:51820
AllowedIPs = 10.66.66.0/24
"""


class TestGeoVpnProfiles(unittest.TestCase):
    def test_validate_and_parse(self) -> None:
        ok, _ = validate_wg_config(SAMPLE_CONF)
        self.assertTrue(ok)
        fields = parse_wg_config(SAMPLE_CONF)
        self.assertEqual(fields["endpoint"], "203.0.113.10:51820")
        self.assertEqual(fields["allowedips"], "10.66.66.0/24")

    def test_reject_invalid_config(self) -> None:
        ok, msg = validate_wg_config("[Interface]\nAddress = 10.0.0.2/24\n")
        self.assertFalse(ok)
        self.assertIn("PrivateKey", msg)

    def test_enforce_full_tunnel_and_dns(self) -> None:
        updated = rewrite_allowed_ips(SAMPLE_CONF, FULL_TUNNEL_ALLOWED_IPS)
        updated = rewrite_dns(updated, "1.1.1.1, 9.9.9.9")
        fields = parse_wg_config(updated)
        self.assertEqual(fields["allowedips"], FULL_TUNNEL_ALLOWED_IPS)
        self.assertEqual(fields["dns"], "1.1.1.1, 9.9.9.9")

    def test_store_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ProfileStore(Path(tmp))
            ok, saved_name, path = store.save_profile("Singapore #1", SAMPLE_CONF, enforce_full_tunnel=True)
            self.assertTrue(ok)
            self.assertIsNotNone(path)
            items = store.list_profiles({saved_name: {"country_label": "SG"}})
            self.assertEqual(len(items), 1)
            self.assertTrue(items[0].is_full_tunnel)
            self.assertEqual(items[0].country_label, "SG")
            self.assertTrue(store.delete_profile(saved_name))
            self.assertEqual(store.list_profiles(), [])


if __name__ == "__main__":
    unittest.main()
