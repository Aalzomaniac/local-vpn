#!/usr/bin/env bash
# Add a new client peer to an existing GeoVPN WireGuard server.
# Usage: sudo bash add-client.sh <device-name>

set -euo pipefail

NAME="${1:-}"
if [[ -z "$NAME" ]]; then
  echo "Usage: sudo bash $0 <device-name>"
  exit 1
fi
if [[ "$(id -u)" -ne 0 ]]; then
  echo "Please run as root: sudo bash $0 $NAME"
  exit 1
fi

WG_IFACE="wg0"
WG_NET_PREFIX="10.66.66"
CLIENT_DIR="/root/geovpn-clients"
CONF_FILE="/etc/wireguard/${WG_IFACE}.conf"

if [[ ! -f "$CONF_FILE" ]]; then
  echo "ERROR: ${CONF_FILE} not found. Run setup-wireguard.sh first."
  exit 1
fi

# Find next free last octet
USED_OCTETS="$(grep -oE "${WG_NET_PREFIX}\.[0-9]+" "$CONF_FILE" | awk -F. '{print $4}' | sort -n | tail -n1)"
NEXT_OCTET="$((USED_OCTETS + 1))"
if [[ "$NEXT_OCTET" -gt 254 ]]; then
  echo "ERROR: No free IP addresses left in ${WG_NET_PREFIX}.0/24."
  exit 1
fi

WG_PORT="$(grep -E '^ListenPort' "$CONF_FILE" | awk '{print $3}')"
PUBLIC_IP="$(curl -4 -fsS --max-time 10 https://api.ipify.org || curl -4 -fsS --max-time 10 https://ifconfig.me)"
SERVER_PUB="$(cat /etc/wireguard/server_public.key)"

umask 077
C_PRIV="$(wg genkey)"
C_PUB="$(printf '%s' "$C_PRIV" | wg pubkey)"
C_PSK="$(wg genpsk)"

cat >> "$CONF_FILE" <<EOF

# Client: ${NAME}
[Peer]
PublicKey = ${C_PUB}
PresharedKey = ${C_PSK}
AllowedIPs = ${WG_NET_PREFIX}.${NEXT_OCTET}/32
EOF

mkdir -p "$CLIENT_DIR"
OUT="${CLIENT_DIR}/${NAME}.conf"
cat > "$OUT" <<EOF
[Interface]
PrivateKey = ${C_PRIV}
Address = ${WG_NET_PREFIX}.${NEXT_OCTET}/24
DNS = 1.1.1.1, 9.9.9.9
MTU = 1380

[Peer]
PublicKey = ${SERVER_PUB}
PresharedKey = ${C_PSK}
Endpoint = ${PUBLIC_IP}:${WG_PORT}
AllowedIPs = 0.0.0.0/0, ::/0
PersistentKeepalive = 25
EOF
chmod 600 "$OUT"

# Apply without dropping existing peers
wg syncconf "$WG_IFACE" <(wg-quick strip "$WG_IFACE")

echo "==> Added client '${NAME}' (${WG_NET_PREFIX}.${NEXT_OCTET}/24)"
echo "Saved: ${OUT}"
qrencode -t ansiutf8 < "$OUT"
