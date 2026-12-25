#!/usr/bin/env bash
# GeoVPN — One-command WireGuard server setup for Ubuntu/Debian VPS
# Works on Oracle Cloud Always Free (AMD/ARM), Hetzner, DigitalOcean, Vultr, AWS.
# Usage: sudo bash setup-wireguard.sh [PORT] [DNS]
# Example: sudo bash setup-wireguard.sh 51820 1.1.1.1

set -euo pipefail

WG_PORT="${1:-51820}"
WG_DNS="${2:-1.1.1.1, 9.9.9.9}"
WG_IFACE="wg0"
WG_NET_PREFIX="10.66.66"
CLIENT_DIR="/root/geovpn-clients"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Please run as root: sudo bash $0"
  exit 1
fi

echo "==> Installing WireGuard and tools..."
apt-get update -y
DEBIAN_FRONTEND=noninteractive apt-get install -y wireguard iptables qrencode curl iproute2

# Detect default outbound network interface & public IP
EXT_IFACE="$(ip route show default | awk '{print $5}' | head -n1)"
if [[ -z "$EXT_IFACE" ]]; then
  echo "ERROR: Could not detect default network interface."
  exit 1
fi

PUBLIC_IP="$(curl -4 -fsS --max-time 10 https://api.ipify.org || curl -4 -fsS --max-time 10 https://ifconfig.me || true)"
if [[ -z "$PUBLIC_IP" ]]; then
  echo "ERROR: Could not detect server public IPv4 address."
  exit 1
fi

echo "==> Detected interface: $EXT_IFACE | Public IP: $PUBLIC_IP | Port: $WG_PORT"

mkdir -p /etc/wireguard "$CLIENT_DIR"
chmod 700 /etc/wireguard "$CLIENT_DIR"
umask 077

# Generate server keys if missing
if [[ ! -f /etc/wireguard/server_private.key ]]; then
  wg genkey | tee /etc/wireguard/server_private.key | wg pubkey > /etc/wireguard/server_public.key
fi
SERVER_PRIV="$(cat /etc/wireguard/server_private.key)"
SERVER_PUB="$(cat /etc/wireguard/server_public.key)"

# Enable IP forwarding persistently
cat > /etc/sysctl.d/99-geovpn.conf <<EOF
net.ipv4.ip_forward = 1
net.ipv6.conf.all.forwarding = 1
EOF
sysctl --system > /dev/null

# Helper to create a client config
create_client() {
  local name="$1"
  local ip_octet="$2"
  local c_priv c_pub c_psk
  c_priv="$(wg genkey)"
  c_pub="$(printf '%s' "$c_priv" | wg pubkey)"
  c_psk="$(wg genpsk)"

  cat >> "/etc/wireguard/${WG_IFACE}.conf" <<EOF

# Client: ${name}
[Peer]
PublicKey = ${c_pub}
PresharedKey = ${c_psk}
AllowedIPs = ${WG_NET_PREFIX}.${ip_octet}/32
EOF

  cat > "${CLIENT_DIR}/${name}.conf" <<EOF
[Interface]
PrivateKey = ${c_priv}
Address = ${WG_NET_PREFIX}.${ip_octet}/24
DNS = ${WG_DNS}
MTU = 1380

[Peer]
PublicKey = ${SERVER_PUB}
PresharedKey = ${c_psk}
Endpoint = ${PUBLIC_IP}:${WG_PORT}
AllowedIPs = 0.0.0.0/0, ::/0
PersistentKeepalive = 25
EOF
  chmod 600 "${CLIENT_DIR}/${name}.conf"
}

# Write base server config
cat > "/etc/wireguard/${WG_IFACE}.conf" <<EOF
[Interface]
Address = ${WG_NET_PREFIX}.1/24
ListenPort = ${WG_PORT}
PrivateKey = ${SERVER_PRIV}
SaveConfig = false
PostUp = iptables -A FORWARD -i %i -j ACCEPT; iptables -A FORWARD -o %i -j ACCEPT; iptables -t nat -A POSTROUTING -o ${EXT_IFACE} -j MASQUERADE
PostDown = iptables -D FORWARD -i %i -j ACCEPT; iptables -D FORWARD -o %i -j ACCEPT; iptables -t nat -D POSTROUTING -o ${EXT_IFACE} -j MASQUERADE
EOF

create_client "windows" 2
create_client "android" 3

# Allow UDP port in UFW if active
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  ufw allow "${WG_PORT}/udp"
fi

# Start & enable WireGuard on boot
systemctl enable --now "wg-quick@${WG_IFACE}"

echo ""
echo "============================================================"
echo " GeoVPN WireGuard Server is LIVE!"
echo " Server IP : ${PUBLIC_IP}:${WG_PORT} (UDP)"
echo " DNS       : ${WG_DNS}"
echo " Full tunnel (geo-lock bypass) enabled: AllowedIPs = 0.0.0.0/0, ::/0"
echo "============================================================"
echo ""
echo "IMPORTANT (Oracle Cloud / AWS / GCP users):"
echo "  Open UDP port ${WG_PORT} in your cloud dashboard Security List / Firewall!"
echo ""
echo "Client configs saved to:"
echo "  Windows: ${CLIENT_DIR}/windows.conf"
echo "  Android: ${CLIENT_DIR}/android.conf"
echo ""
echo "Scan this QR code in GeoVPN Android (or WireGuard Android app):"
qrencode -t ansiutf8 < "${CLIENT_DIR}/android.conf"
echo ""
echo "To copy windows.conf to your PC, run: cat ${CLIENT_DIR}/windows.conf"
echo "To add another device later, run: sudo bash add-client.sh laptop"
