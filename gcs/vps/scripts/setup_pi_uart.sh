#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════
#  setup_pi_uart.sh — Prepare Pi 5 GPIO UART for SiK radio
#
#  Disables serial console/getty so /dev/serial0 can be used
#  by mavlink-router to talk to the 3DR SiK 900 MHz radio.
#
#  Run once:  sudo bash setup_pi_uart.sh
#  Then REBOOT the Pi.
# ═══════════════════════════════════════════════════════════
set -euo pipefail

echo "=== VPS Pi UART Setup ==="

# 1. Backup /boot/cmdline.txt (or /boot/firmware/cmdline.txt on bookworm)
CMDLINE=""
for f in /boot/firmware/cmdline.txt /boot/cmdline.txt; do
    if [[ -f "$f" ]]; then
        CMDLINE="$f"
        break
    fi
done

if [[ -z "$CMDLINE" ]]; then
    echo "ERROR: Could not find cmdline.txt"
    exit 1
fi

echo "Found cmdline at: $CMDLINE"

if grep -q 'console=serial0' "$CMDLINE"; then
    cp "$CMDLINE" "${CMDLINE}.bak.$(date +%s)"
    sed -i 's/console=serial0,[0-9]* //g' "$CMDLINE"
    echo "✓ Removed serial console from $CMDLINE"
else
    echo "✓ Serial console not in $CMDLINE (already clean)"
fi

# 2. Disable serial-getty on all likely UART names
for tty in ttyAMA0 ttyS0 serial0; do
    SERVICE="serial-getty@${tty}.service"
    if systemctl is-enabled "$SERVICE" 2>/dev/null | grep -q enabled; then
        systemctl disable --now "$SERVICE"
        echo "✓ Disabled $SERVICE"
    else
        echo "✓ $SERVICE already disabled or not found"
    fi
done

# 3. Enable UART in config.txt (Pi 5 / bookworm)
CONFIG=""
for f in /boot/firmware/config.txt /boot/config.txt; do
    if [[ -f "$f" ]]; then
        CONFIG="$f"
        break
    fi
done

if [[ -n "$CONFIG" ]]; then
    if ! grep -q 'enable_uart=1' "$CONFIG"; then
        echo "enable_uart=1" >> "$CONFIG"
        echo "✓ Added enable_uart=1 to $CONFIG"
    else
        echo "✓ enable_uart=1 already in $CONFIG"
    fi
fi

# 4. Verify serial0 symlink exists
if [[ -L /dev/serial0 ]]; then
    TARGET=$(readlink -f /dev/serial0)
    echo "✓ /dev/serial0 → $TARGET"
else
    echo "⚠ /dev/serial0 not found — will appear after reboot with enable_uart=1"
fi

# 5. Add current user to dialout group
if groups | grep -q dialout; then
    echo "✓ User already in dialout group"
else
    usermod -aG dialout "$USER" 2>/dev/null || true
    echo "✓ Added $USER to dialout group (re-login required)"
fi

echo ""
echo "=== REBOOT REQUIRED ==="
echo "Run: sudo reboot"
echo "After reboot, verify: ls -l /dev/serial0 /dev/ttyAMA0"
