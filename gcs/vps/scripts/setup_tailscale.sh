#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════
#  setup_tailscale.sh — Install & configure Tailscale VPN
#
#  Creates a persistent VPN tunnel so the GCS can reach the
#  Pi 5 over the cellular network, bypassing CGNAT.
#
#  Run once:  sudo bash setup_tailscale.sh
# ═══════════════════════════════════════════════════════════
set -euo pipefail

echo "=== VPS Tailscale Setup ==="

# 1. Install Tailscale (idempotent)
if command -v tailscale &>/dev/null; then
    echo "✓ Tailscale already installed: $(tailscale version | head -1)"
else
    echo "Installing Tailscale..."
    curl -fsSL https://tailscale.com/install.sh | sh
    echo "✓ Tailscale installed"
fi

# 2. Enable and start tailscaled
systemctl enable --now tailscaled
echo "✓ tailscaled service enabled"

# 3. Authenticate
# If TAILSCALE_AUTHKEY is set (e.g. for headless Pi), use it.
# Otherwise, interactive login will print a URL to visit.
if [[ -n "${TAILSCALE_AUTHKEY:-}" ]]; then
    echo "Authenticating with auth key..."
    tailscale up --authkey="$TAILSCALE_AUTHKEY" --accept-routes
else
    echo "Starting interactive login..."
    echo "(If running headless, set TAILSCALE_AUTHKEY env var instead)"
    tailscale up --accept-routes
fi

# 4. Enable IP forwarding (needed for subnet routing if used later)
if sysctl net.ipv4.ip_forward | grep -q '= 1'; then
    echo "✓ IPv4 forwarding already enabled"
else
    sysctl -w net.ipv4.ip_forward=1
    echo "net.ipv4.ip_forward=1" >> /etc/sysctl.d/99-tailscale.conf
    echo "✓ Enabled IPv4 forwarding"
fi

# 5. Show status
echo ""
echo "=== Tailscale Status ==="
tailscale status
echo ""
TS_IP=$(tailscale ip -4 2>/dev/null || echo "unknown")
echo "This Pi's Tailscale IPv4: $TS_IP"
echo ""
echo "Set GCS_IP=$TS_IP in your vps/.env file on the Pi."
echo "Install Tailscale on your GCS machine and join the same network."
echo ""
echo "Test connectivity from GCS:  ping $TS_IP"
