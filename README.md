# GeoVPN — Self-Hosted WireGuard Geo-Lock Bypass (Windows + Android + VPS)

A complete self-hosted VPN toolkit to **overcome geo-blocks and ISP restrictions** using your own WireGuard server (e.g., Oracle Cloud Always Free, Hetzner, Vultr, or DigitalOcean) with full-tunnel encrypted routing and DNS privacy.

## What's Included

| Folder | Output | Purpose |
| --- | --- | --- |
| `server/` | `setup-wireguard.sh`, `add-client.sh` | One-command Ubuntu/Debian VPS WireGuard setup with NAT, full-tunnel routing (`AllowedIPs = 0.0.0.0/0, ::/0`), DNS privacy, and QR codes. |
| `windows/` | **`GeoVPN.exe`** | Dark CustomTkinter desktop app to import/manage multi-country WireGuard `.conf` profiles, connect/disconnect (via WireGuardNT), enforce full-tunnel mode, check live Public IP & Country (geo-bypass verification), show QR codes for your phone, and run from the system tray. |
| `android/` | **`GeoVPN.apk`** | Native Kotlin + Jetpack Compose Android app embedding the official `com.wireguard.android:tunnel` (`GoBackend`) library for real full-tunnel WireGuard VPN connections, `.conf` import/paste, profile switching, and live Public IP & Country check. |

## Quick Start (3 Steps)

### 1. Set up a VPS in the country you want to appear from
Spin up an Ubuntu VM (e.g., **Oracle Cloud Always Free** — AMD micro ~50 Mbps or ARM A1 up to 1 Gbps, 10 TB/mo free egress) and run:
```bash
sudo bash setup-wireguard.sh 51820 "1.1.1.1, 9.9.9.9"
```
Remember to allow **UDP 51820** in your cloud provider's Security List / Firewall.

### 2. Import the generated config
- **Windows (`GeoVPN.exe`):** Open the **Profiles** tab → import or paste `windows.conf` → click **Connect** on the **Home** tab. *(Requires official [WireGuard for Windows](https://www.wireguard.com/install/) installed for the signed kernel driver.)*
- **Android (`GeoVPN.apk`):** Open the **Profiles** tab → import or paste `android.conf` → tap **Connect** on the **Home** tab.

### 3. Verify geo-lock bypass
Use the built-in **Geo & Leak Check** button in either app to confirm your **Public IP and Country** now match your VPS location.

## Builds (GitHub Actions)
- **Windows:** `.github/workflows/build-windows.yml` → artifact **`GeoVPN-windows-exe`** (`GeoVPN.exe`)
- **Android:** `.github/workflows/build-android.yml` → artifact **`GeoVPN-android-apk`** (`app-debug.apk`)
