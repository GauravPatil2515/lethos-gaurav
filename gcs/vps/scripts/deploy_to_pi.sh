#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════
#  deploy_to_pi.sh — Deploy VPS stack to Raspberry Pi 5
#
#  Usage:  bash deploy_to_pi.sh pi@<pi-ip-or-hostname>
#          bash deploy_to_pi.sh pi@10.10.10.2
#
#  Syncs vps/ directory, builds Docker images on Pi, installs
#  systemd service, and starts the stack.
# ═══════════════════════════════════════════════════════════
set -euo pipefail

TARGET="${1:?Usage: deploy_to_pi.sh user@host}"
REMOTE_DIR="/opt/vps"
SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "=== Deploying VPS to $TARGET:$REMOTE_DIR ==="

# 1. Rsync entire vps/ directory to Pi
echo "Syncing files..."
rsync -avz --delete \
    --exclude='data/dem/*.tif' \
    --exclude='data/satellite_db/*.faiss' \
    --exclude='__pycache__' \
    --exclude='.env' \
    --exclude='node_a/target' \
    "$SCRIPT_DIR/" "$TARGET:$REMOTE_DIR/"

echo "✓ Files synced"

# 2. Copy .env if it doesn't exist on Pi yet
ssh "$TARGET" "test -f $REMOTE_DIR/.env || cp $REMOTE_DIR/.env.example $REMOTE_DIR/.env"

# 3. Build Docker images on Pi
echo "Building Docker images on Pi (this may take a while)..."
ssh "$TARGET" "cd $REMOTE_DIR && docker compose build"
echo "✓ Images built"

# 4. Install systemd service
echo "Installing systemd service..."
ssh "$TARGET" "sudo tee /etc/systemd/system/vps.service > /dev/null" <<EOF
[Unit]
Description=VPS (Visual Positioning System)
Requires=docker.service
After=docker.service network-online.target tailscaled.service
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$REMOTE_DIR
ExecStartPre=/usr/bin/docker compose pull --ignore-pull-failures
ExecStart=/usr/bin/docker compose up --remove-orphans
ExecStop=/usr/bin/docker compose down
Restart=always
RestartSec=10
TimeoutStartSec=120
TimeoutStopSec=30
User=root

[Install]
WantedBy=multi-user.target
EOF

ssh "$TARGET" "sudo systemctl daemon-reload && sudo systemctl enable vps.service"
echo "✓ Systemd service installed and enabled"

# 5. Start the stack
echo "Starting VPS stack..."
ssh "$TARGET" "sudo systemctl restart vps.service"
echo "✓ VPS started"

echo ""
echo "=== Deployment Complete ==="
echo "Check status:  ssh $TARGET 'sudo systemctl status vps.service'"
echo "View logs:     ssh $TARGET 'cd $REMOTE_DIR && docker compose logs -f'"
echo "Dashboard:     http://<tailscale-ip>:8081"
