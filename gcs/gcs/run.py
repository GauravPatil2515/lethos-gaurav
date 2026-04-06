#!/usr/bin/env python3
"""
run.py — One-command GCS launcher.

Usage:
  python run.py              (interactive mode picker)
  python run.py dev          (development with hot-reload)
  python run.py fly          (local GCS — laptop + phone/tablet on same WiFi)
  python run.py relay        (full stack with local relay server)
  python run.py tunnel       (relay + Cloudflare tunnels — access from anywhere)
"""
from __future__ import annotations

import os
import pathlib
import re
import secrets
import signal
import socket
import subprocess
import sys
import textwrap
import time
import urllib.request

# ─── Paths ──────────────────────────────────────────────────────────────────

ROOT   = pathlib.Path(__file__).parent.resolve()
RELAY  = ROOT / "relay"
PYTHON = sys.executable
CONFIG_JS = ROOT / "static" / "js" / "config.js"

# ─── Modes ──────────────────────────────────────────────────────────────────

MODES = {
    "dev": {
        "label":  "Development",
        "desc":   "Backend (hot-reload) + static server. Localhost only. Fast iteration.",
        "ports":  [8000, 8001],
    },
    "fly": {
        "label":  "Fly Local",
        "desc":   "Backend + static server. Open on laptop, phone & tablet (same WiFi).",
        "ports":  [8000, 8001],
    },
    "relay": {
        "label":  "Relay Stack",
        "desc":   "Local relay (9000) + bridge (8000) + static (8001). Multi-client relay testing.",
        "ports":  [9000, 8000, 8001],
    },
    "tunnel": {
        "label":  "Public Tunnel",
        "desc":   "Full relay stack + Cloudflare tunnels. Access from any network (4G, etc).",
        "ports":  [9000, 8000, 8001],
    },
}

# ─── Helpers ────────────────────────────────────────────────────────────────

def get_lan_ip() -> str:
    """Get the LAN IP that other devices on the same WiFi can reach."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def kill_ports(ports: list[int]) -> None:
    """Kill anything listening on the given ports."""
    for port in ports:
        r = subprocess.run(
            ["lsof", f"-tiTCP:{port}", "-sTCP:LISTEN"],
            capture_output=True, text=True,
        )
        for pid in r.stdout.strip().split():
            if pid:
                subprocess.run(["kill", "-9", pid], capture_output=True)
                print(f"  killed pid {pid} on :{port}")


def health_check(url: str, label: str, retries: int = 6, delay: float = 0.5) -> bool:
    """Poll a health endpoint until it responds or retries exhausted."""
    for i in range(retries):
        try:
            r = urllib.request.urlopen(url, timeout=2)
            print(f"  ✓ {label}: {r.read().decode().strip()}")
            return True
        except Exception:
            time.sleep(delay)
    print(f"  ✗ {label}: failed to respond — check /tmp/{label}.log")
    return False


def read_tokens() -> dict[str, str]:
    """Read relay/.tokens.local if it exists. Returns empty dict if not found."""
    tf = RELAY / ".tokens.local"
    if not tf.exists():
        return {}
    env = {}
    for line in tf.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def patch_config_js(relay_url: str = "", relay_token: str = "") -> None:
    """Update RELAY_URL and RELAY_TOKEN in config.js (non-destructive to other values)."""
    text = CONFIG_JS.read_text()
    text = re.sub(
        r"export const RELAY_URL\s*=\s*'[^']*';",
        f"export const RELAY_URL   = '{relay_url}';",
        text,
    )
    text = re.sub(
        r"export const RELAY_TOKEN\s*=\s*'[^']*';",
        f"export const RELAY_TOKEN = '{relay_token}';",
        text,
    )
    CONFIG_JS.write_text(text)


# ─── Process management ────────────────────────────────────────────────────

_procs: list[subprocess.Popen] = []
_log_files: list = []


def start(label: str, args: list, cwd, extra_env: dict | None = None) -> subprocess.Popen:
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    log_file = open(f"/tmp/{label}.log", "w")
    try:
        proc = subprocess.Popen(
            args, cwd=str(cwd), env=env,
            stdout=log_file, stderr=subprocess.STDOUT,
        )
    except Exception:
        log_file.close()
        raise
    _procs.append(proc)
    _log_files.append(log_file)
    print(f"  [{label}]  pid={proc.pid}")
    return proc


def cleanup(*_):
    print("\n  Stopping all services…")
    for p in _procs:
        try:
            p.terminate()
        except Exception:
            pass
    # Give processes a moment to exit
    time.sleep(0.3)
    for p in _procs:
        try:
            p.kill()
        except Exception:
            pass
    for f in _log_files:
        try:
            f.close()
        except Exception:
            pass
    print("  Done.\n")
    sys.exit(0)


signal.signal(signal.SIGINT, cleanup)
signal.signal(signal.SIGTERM, cleanup)

# ─── Mode runners ──────────────────────────────────────────────────────────


def run_dev():
    """Development mode — hot-reload backend + static server."""
    lan = get_lan_ip()

    # Ensure config.js is in local mode (no relay)
    patch_config_js("", "")

    print("\n  Starting backend (hot-reload)…")
    start("gcs_backend", [
        PYTHON, "-m", "uvicorn", "main:app",
        "--host", "0.0.0.0", "--port", "8000", "--reload",
    ], cwd=ROOT)

    print("  Starting static server…")
    start("gcs_static", [
        PYTHON, str(ROOT / "serve.py"), "8001",
    ], cwd=ROOT)

    time.sleep(2)
    health_check("http://127.0.0.1:8000/health", "backend")

    print(f"""
╔══════════════════════════════════════════════════════════════╗
║  GCS — DEV MODE                                              ║
║                                                              ║
║  Browser    →  http://localhost:8001                         ║
║  LAN/Phone  →  http://{lan}:8001{' ' * (25 - len(lan))}.     ║
║  API        →  http://localhost:8000/health                  ║
║                                                              ║
║  Backend hot-reloads on file save.                           ║
║  Logs: /tmp/gcs_backend.log, /tmp/gcs_static.log             ║
╚══════════════════════════════════════════════════════════════╝
""")


def run_fly():
    """Fly Local mode — clean start, designed for phone/tablet access."""
    lan = get_lan_ip()

    # Ensure config.js is in local mode (no relay)
    patch_config_js("", "")

    print("\n  Starting backend…")
    start("gcs_backend", [
        PYTHON, "-m", "uvicorn", "main:app",
        "--host", "0.0.0.0", "--port", "8000",
    ], cwd=ROOT)

    print("  Starting static server…")
    start("gcs_static", [
        PYTHON, str(ROOT / "serve.py"), "8001",
    ], cwd=ROOT)

    time.sleep(2)
    health_check("http://127.0.0.1:8000/health", "backend")

    print(f"""
╔══════════════════════════════════════════════════════════════╗
║  GCS — FLY LOCAL                                             ║
║                                                              ║
║  Laptop     →  http://localhost:8001                         ║
║                                                              ║
║  Phone/Tab  →  http://{lan}:8001{' ' * (25 - len(lan))}      ║
║               (same WiFi network)                            ║
║                                                              ║
║  Just open the Phone/Tab URL on your device.                 ║
║  All devices share the same live telemetry.                  ║
║                                                              ║
║  Logs: /tmp/gcs_backend.log, /tmp/gcs_static.log             ║
╚══════════════════════════════════════════════════════════════╝
""")


def run_relay():
    """Full relay stack — local relay + bridge + static."""
    tokens = read_tokens()
    if not tokens.get("RELAY_SECRET") or not tokens.get("RELAY_BRIDGE_TOKEN"):
        print("\n  ✗ relay/.tokens.local not found or incomplete.")
        print("    Run:  cd relay && python generate_tokens.py")
        print("    Then retry.\n")
        sys.exit(1)

    lan = get_lan_ip()
    admin_key = secrets.token_hex(16)
    op_token = tokens.get("RELAY_OPERATOR_TOKEN", "")

    # Set config.js to connect via relay
    relay_ws = f"ws://{lan}:9000"
    patch_config_js(relay_ws, op_token)

    print("\n  Starting relay server…")
    start("relay", [
        PYTHON, "-m", "uvicorn", "server:app",
        "--host", "0.0.0.0", "--port", "9000",
    ], cwd=RELAY, extra_env={
        "RELAY_SECRET": tokens["RELAY_SECRET"],
        "RELAY_ADMIN_KEY": admin_key,
    })

    time.sleep(1.5)
    health_check("http://127.0.0.1:9000/health", "relay")

    print("  Starting backend (bridge mode)…")
    start("gcs_backend", [
        PYTHON, "-m", "uvicorn", "main:app",
        "--host", "0.0.0.0", "--port", "8000",
    ], cwd=ROOT, extra_env={
        "RELAY_URL": "ws://127.0.0.1:9000",
        "RELAY_BRIDGE_TOKEN": tokens["RELAY_BRIDGE_TOKEN"],
        "RELAY_CHANNEL": tokens.get("RELAY_CHANNEL", "my-fleet"),
    })

    print("  Starting static server…")
    start("gcs_static", [
        PYTHON, str(ROOT / "serve.py"), "8001",
    ], cwd=ROOT)

    time.sleep(2)
    health_check("http://127.0.0.1:8000/health", "backend")

    print(f"""
╔══════════════════════════════════════════════════════════════╗
║  GCS — RELAY STACK                                           ║
║                                                              ║
║  Laptop     →  http://localhost:8001                         ║
║  Phone/Tab  →  http://{lan}:8001{' ' * (25 - len(lan))}      ║
║                                                              ║
║  Relay      →  ws://{lan}:9000{' ' * (26 - len(lan))}        ║
║  Admin key  →  {admin_key}                                   ║
║                                                              ║
║  Phone/tablet connects through the relay — commands          ║
║  and telemetry flow both ways.                               ║
║                                                              ║
║  Logs: /tmp/relay.log, /tmp/gcs_backend.log,                 ║
║        /tmp/gcs_static.log                                   ║
╚══════════════════════════════════════════════════════════════╝
""")


def run_tunnel():
    """Full stack + Cloudflare Quick Tunnels for public internet access."""
    # Check cloudflared is installed
    if subprocess.run(["which", "cloudflared"], capture_output=True).returncode != 0:
        print("\n  ✗ cloudflared not found.")
        print("    Install:  brew install cloudflared")
        print("    Then retry.\n")
        sys.exit(1)

    tokens = read_tokens()
    if not tokens.get("RELAY_SECRET") or not tokens.get("RELAY_BRIDGE_TOKEN"):
        print("\n  ✗ relay/.tokens.local not found or incomplete.")
        print("    Run:  cd relay && python generate_tokens.py")
        print("    Then retry.\n")
        sys.exit(1)

    lan = get_lan_ip()
    admin_key = secrets.token_hex(16)
    op_token = tokens.get("RELAY_OPERATOR_TOKEN", "")

    # 1. Start relay
    print("\n  Starting relay server…")
    start("relay", [
        PYTHON, "-m", "uvicorn", "server:app",
        "--host", "0.0.0.0", "--port", "9000",
    ], cwd=RELAY, extra_env={
        "RELAY_SECRET": tokens["RELAY_SECRET"],
        "RELAY_ADMIN_KEY": admin_key,
    })

    time.sleep(1.5)
    health_check("http://127.0.0.1:9000/health", "relay")

    # 2. Start backend in bridge mode
    print("  Starting backend (bridge mode)…")
    start("gcs_backend", [
        PYTHON, "-m", "uvicorn", "main:app",
        "--host", "0.0.0.0", "--port", "8000",
    ], cwd=ROOT, extra_env={
        "RELAY_URL": "ws://127.0.0.1:9000",
        "RELAY_BRIDGE_TOKEN": tokens["RELAY_BRIDGE_TOKEN"],
        "RELAY_CHANNEL": tokens.get("RELAY_CHANNEL", "my-fleet"),
    })

    # 3. Start static server
    print("  Starting static server…")
    start("gcs_static", [
        PYTHON, str(ROOT / "serve.py"), "8001",
    ], cwd=ROOT)

    time.sleep(2)
    health_check("http://127.0.0.1:8000/health", "backend")

    # 4. Start Cloudflare tunnels
    print("\n  Starting Cloudflare tunnels (≈10s each)…\n")
    URL_RE = re.compile(r"https://[a-z0-9\-]+\.trycloudflare\.com")

    def start_cf_tunnel(port: int, label: str) -> str | None:
        proc = subprocess.Popen(
            ["cloudflared", "tunnel", "--url", f"http://127.0.0.1:{port}"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        _procs.append(proc)
        deadline = time.time() + 40
        print(f"  [{label}] ", end="", flush=True)
        for line in proc.stdout:
            print(".", end="", flush=True)
            m = URL_RE.search(line)
            if m:
                print(" ✓")
                return m.group(0)
            if time.time() > deadline:
                break
        print(" ✗ (timeout)")
        return None

    relay_url = start_cf_tunnel(9000, "relay tunnel")
    static_url = start_cf_tunnel(8001, "static tunnel")

    if not relay_url or not static_url:
        print("\n  ✗ Failed to get tunnel URL(s). Check cloudflared.")
        print("    Falling back to LAN-only relay mode.\n")
        relay_ws = f"ws://{lan}:9000"
        patch_config_js(relay_ws, op_token)
    else:
        relay_wss = relay_url.replace("https://", "wss://")
        patch_config_js(relay_wss, op_token)

    if relay_url and static_url:
        relay_wss = relay_url.replace("https://", "wss://")
        print(f"""
╔══════════════════════════════════════════════════════════════╗
║  GCS — PUBLIC TUNNEL                                         ║
║                                                              ║
║  ┌──────────────────────────────────────────────────────────┐║
║  │  Open on ANY device, ANY network:                        │║
║  │  {static_url:<54}                                        │║
║  └──────────────────────────────────────────────────────────┘║
║                                                              ║
║  Same WiFi  →  http://{lan}:8001{' ' * (25 - len(lan))}      ║
║  Relay WS   →  {relay_wss:<42}                               ║
║                                                              ║
║  config.js updated ✓                                         ║
║  ⚠  URLs change each restart.                                ║
║                                                              ║
║  Logs: /tmp/relay.log, /tmp/gcs_backend.log,                 ║
║        /tmp/gcs_static.log                                   ║
╚══════════════════════════════════════════════════════════════╝
""")
    else:
        print(f"""
╔══════════════════════════════════════════════════════════════╗
║  GCS — RELAY (tunnel failed, LAN only)                       ║
║                                                              ║
║  Laptop     →  http://localhost:8001                         ║
║  Phone/Tab  →  http://{lan}:8001{' ' * (25 - len(lan))}      ║
║  Relay WS   →  ws://{lan}:9000{' ' * (26 - len(lan))}        ║
╚══════════════════════════════════════════════════════════════╝
""")


# ─── Mode picker ────────────────────────────────────────────────────────────

RUNNERS = {
    "dev":    run_dev,
    "fly":    run_fly,
    "relay":  run_relay,
    "tunnel": run_tunnel,
}


def pick_mode() -> str:
    """Interactive mode selection."""
    print("""
╔══════════════════════════════════════════════════════════════╗
║                   GCS — Ground Control Station               ║
╚══════════════════════════════════════════════════════════════╝
""")
    entries = list(MODES.items())
    for i, (key, m) in enumerate(entries, 1):
        print(f"  {i}. {m['label']:<16} — {m['desc']}")
    print()

    while True:
        try:
            choice = input("  Pick a mode [1-4]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            sys.exit(0)
        if choice in ("1", "2", "3", "4"):
            return entries[int(choice) - 1][0]
        # Also accept mode names directly
        if choice.lower() in MODES:
            return choice.lower()
        print("  → Enter 1–4 or a mode name (dev/fly/relay/tunnel)")


# ─── Main ───────────────────────────────────────────────────────────────────

def main():
    os.chdir(ROOT)

    # Parse mode from CLI or prompt interactively
    if len(sys.argv) > 1:
        mode = sys.argv[1].lower().strip()
        if mode in ("--help", "-h"):
            print(__doc__)
            sys.exit(0)
        if mode not in MODES:
            print(f"  Unknown mode: {mode!r}\n  Available: {', '.join(MODES)}")
            sys.exit(1)
    else:
        mode = pick_mode()

    info = MODES[mode]
    print(f"\n  Mode: {info['label']}")
    print(f"  {info['desc']}\n")

    # Kill anything on the ports we need
    print("  Clearing ports…")
    kill_ports(info["ports"])

    # Run it
    RUNNERS[mode]()

    # Wait for all children
    print("  Press Ctrl-C to stop.\n")
    try:
        for p in _procs:
            p.wait()
    except KeyboardInterrupt:
        pass
    finally:
        cleanup()


if __name__ == "__main__":
    main()
