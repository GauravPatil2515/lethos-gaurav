#!/usr/bin/env python3
"""
tunnel.py — Start TWO Cloudflare Quick Tunnels:
  1. Port 9000 (relay WebSocket)  → wss://xxxx.trycloudflare.com
  2. Port 8001 (static GCS UI)    → https://yyyy.trycloudflare.com

No account, no credit card, completely free.
URL changes every restart (see Cloudflare named tunnels for permanent URLs).

Usage (from repo root):
    python relay/tunnel.py

Requirements — ONE of:
  • cloudflared binary  (recommended)
      macOS:   brew install cloudflared
      Linux:   See INSTALL section below or run:
                 wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -O /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared
      Windows: scoop install cloudflared  OR  choco install cloudflared
  • pycloudflared package  (pip-installable cross-platform alternative)
      pip install pycloudflared
      (automatically downloads the correct cloudflared binary for your OS)

NOTE: 'pip install cloudflare' is the Cloudflare API SDK — it does NOT include
      the tunnel binary.  Use pycloudflared or the native binary instead.
"""
from __future__ import annotations
import re, subprocess, sys, threading, time, pathlib, urllib.request, socket, shutil

ROOT      = pathlib.Path(__file__).parent.parent.resolve()
CONFIG_JS = ROOT / "static" / "js" / "config.js"
URL_RE    = re.compile(r"https://[a-z0-9\-]+\.trycloudflare\.com")

# ── helpers ───────────────────────────────────────────────────────────────────

def port_up(port: int) -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2)
        return True
    except urllib.error.HTTPError:
        return True  # got HTTP response — server is up
    except Exception:
        pass
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except Exception:
        return False


def _find_cloudflared() -> list[str]:
    """
    Locate the cloudflared executable and return the argv prefix to invoke it.

    Strategy (in order):
      1. System PATH  (installed via brew / apt / dnf / scoop / choco)
      2. pycloudflared Python package  (pip install pycloudflared)
         — downloads the real binary and exposes it via a Python wrapper.
    Returns the command-list prefix, e.g. ['cloudflared'] or ['python', '-m', 'pycloudflared'].
    Raises SystemExit with a helpful message if neither is available.
    """
    # 1. Native binary in PATH
    if shutil.which("cloudflared"):
        return ["cloudflared"]

    # 2. pycloudflared Python package (cross-platform, pip-installable)
    try:
        import pycloudflared as _pcf  # noqa: F401
        return [sys.executable, "-m", "pycloudflared"]
    except ImportError:
        pass

    # Neither found — print install instructions and exit
    import platform
    os_name = platform.system().lower()
    print("\nERROR: cloudflared not found.\n")
    print("       'pip install cloudflare' is the Cloudflare API SDK — it does NOT")
    print("       include the tunnel binary.  Install cloudflared one of these ways:\n")
    if os_name == "darwin":
        print("  macOS:    brew install cloudflared")
    elif os_name == "linux":
        arch = platform.machine().lower()
        arch_suffix = "amd64" if arch in ("x86_64", "amd64") else ("arm64" if "arm" in arch else "amd64")
        print(f"  Linux:    wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-{arch_suffix}")
        print(f"              -O /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared")
    elif os_name == "windows":
        print("  Windows:  scoop install cloudflared")
        print("       OR:  choco install cloudflared")
    print("\n  Any OS (pip):  pip install pycloudflared")
    print("    (pycloudflared downloads the real cloudflared binary automatically)\n")
    sys.exit(1)


def start_tunnel(port: int, cmd_prefix: list[str]) -> tuple[subprocess.Popen, str | None]:
    """Launch cloudflared and return (process, https_url) once URL is known."""
    proc = subprocess.Popen(
        cmd_prefix + ["tunnel", "--url", f"http://127.0.0.1:{port}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    deadline = time.time() + 60
    print(f"  Tunnel :{port}", end="", flush=True)
    for line in proc.stdout:
        print(".", end="", flush=True)
        m = URL_RE.search(line)
        if m:
            print()
            return proc, m.group(0)
        if time.time() > deadline:
            break
    print()
    return proc, None

def drain(proc: subprocess.Popen, tag: str, stop_ev: threading.Event) -> None:
    try:
        for line in proc.stdout:
            if stop_ev.is_set():
                break
            if any(k in line for k in ("ERR", "WRN", "disconnect", "failed", "Registered")):
                print(f"  [{tag}] {line.rstrip()}")
    except Exception:
        pass

# ── 1. Pre-flight ─────────────────────────────────────────────────────────────

print("\n=== GCS Cloudflare Tunnels ===\n")
for port, label in [(9000, "relay"), (8001, "static UI")]:
    if port_up(port):
        print(f"  :{port} ({label}) ✓")
    else:
        print(f"  :{port} ({label}) ✗ — not running. Start first: python start_all.py")
        sys.exit(1)

# ── 2. Locate cloudflared ─────────────────────────────────────────────────────

cmd_prefix = _find_cloudflared()
print(f"\n  Using cloudflared via: {' '.join(cmd_prefix)}\n")

# ── 3. Start tunnels sequentially (cloudflared needs a moment between starts) ─

print("Starting tunnels (≈15 s each)…\n")

relay_proc, relay_https = start_tunnel(9000, cmd_prefix)
if not relay_https:
    print("ERROR: Could not get relay tunnel URL — check cloudflared output above.")
    relay_proc.terminate()
    sys.exit(1)

static_proc, static_https = start_tunnel(8001, cmd_prefix)
if not static_https:
    print("ERROR: Could not get static UI tunnel URL.")
    static_proc.terminate()
    relay_proc.terminate()
    sys.exit(1)

relay_wss = relay_https.replace("https://", "wss://")

# ── 4. Patch config.js ────────────────────────────────────────────────────────

config = CONFIG_JS.read_text()
config = re.sub(
    r"export const RELAY_URL\s*=\s*'[^']*';",
    f"export const RELAY_URL   = '{relay_wss}';",
    config,
)
CONFIG_JS.write_text(config)

# ── 5. Get LAN IP for same-WiFi reference ────────────────────────────────────

try:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
except Exception:
    lan_ip = "192.168.1.x"

# ── 6. Print banner ───────────────────────────────────────────────────────────

sep = "═" * 64
print(f"""
{sep}
  TUNNELS LIVE — open on ANY device, ANY network (4G etc.)

  ┌──────────────────────────────────────────────────────────────┐
  │  GCS UI →  {static_https:<50} │
  └──────────────────────────────────────────────────────────────┘

  Just open that link in any browser on your phone/tablet.

  Relay WS:  {relay_wss}
  Static UI: {static_https}
  config.js: updated ✓

  Same-WiFi shortcut: http://{lan_ip}:8001

  Multi-bridge: any device running main.py with RELAY_URL + RELAY_BRIDGE_TOKEN
  will appear as a selectable bridge in the GCS top bar.

  ⚠  URLs change each restart.
     Permanent URL → free Cloudflare account + named tunnel.
{sep}

Ctrl-C to stop tunnels (config.js restored to local).
""")

# ── 7. Keep alive — drain logs ────────────────────────────────────────────────

stop_ev = threading.Event()
threading.Thread(target=drain, args=(relay_proc, "relay", stop_ev), daemon=True).start()
threading.Thread(target=drain, args=(static_proc, "static", stop_ev), daemon=True).start()

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    pass
finally:
    stop_ev.set()
    relay_proc.terminate()
    static_proc.terminate()
    # Restore config.js
    config = CONFIG_JS.read_text()
    config = re.sub(
        r"export const RELAY_URL\s*=\s*'[^']*';",
        "export const RELAY_URL   = '';",
        config,
    )
    CONFIG_JS.write_text(config)
    print("\nTunnels stopped. config.js restored to local relay.")
