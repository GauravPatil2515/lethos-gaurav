#!/usr/bin/env python3
"""
start_all.py — Starts relay server, GCS bridge, and static frontend server.
Run from the repo root:  python start_all.py
"""
import os, subprocess, sys, time, pathlib, urllib.request, textwrap, secrets

ROOT   = pathlib.Path(__file__).parent.resolve()
RELAY  = ROOT / "relay"
STATIC = ROOT / "static"

# ── Read tokens ─────────────────────────────────────────────────────────────
tokens_file = RELAY / ".tokens.local"
if not tokens_file.exists():
    print("ERROR: relay/.tokens.local not found. Run: python relay/generate_tokens.py")
    sys.exit(1)

env_vars = {}
for line in tokens_file.read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        env_vars[k.strip()] = v.strip()

RELAY_SECRET       = env_vars.get("RELAY_SECRET", "")
RELAY_BRIDGE_TOKEN = env_vars.get("RELAY_BRIDGE_TOKEN", "")
RELAY_CHANNEL      = env_vars.get("RELAY_CHANNEL", "my-fleet")
# If deploy.py has been run, RELAY_URL_PUBLIC points to Fly.io (wss://).
# Otherwise fall back to local relay on port 9000.
RELAY_URL_PUBLIC   = env_vars.get("RELAY_URL_PUBLIC", "")

# Device name displayed in the GCS bridge selector.
# Override with: RELAY_DEVICE_NAME=my-laptop python start_all.py
import socket as _socket
RELAY_DEVICE_NAME  = os.environ.get("RELAY_DEVICE_NAME", _socket.gethostname())

if not RELAY_SECRET or not RELAY_BRIDGE_TOKEN:
    print("ERROR: RELAY_SECRET or RELAY_BRIDGE_TOKEN missing from .tokens.local")
    sys.exit(1)

RELAY_ADMIN_KEY = secrets.token_hex(16)

PYTHON = sys.executable

# ── Helper ───────────────────────────────────────────────────────────────────
def start(label, args, cwd, extra_env=None):
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    log_file = open(f"/tmp/{label}.log", "w")
    try:
        proc = subprocess.Popen(
            args, cwd=cwd, env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    except Exception:
        log_file.close()
        raise
    print(f"  [{label}]  pid={proc.pid}  cwd={cwd}")
    log_files.append(log_file)
    return proc

procs = []
log_files = []
USE_PUBLIC_RELAY = bool(RELAY_URL_PUBLIC)
BRIDGE_RELAY_URL = RELAY_URL_PUBLIC if USE_PUBLIC_RELAY else "ws://127.0.0.1:9000"

print("\n=== GCS — starting services ===\n")
print(f"  Relay mode: {'PUBLIC (Fly.io) → ' + RELAY_URL_PUBLIC if USE_PUBLIC_RELAY else 'LOCAL (127.0.0.1:9000)'}")

# 1. Relay server (only started locally when NOT using public relay)
if not USE_PUBLIC_RELAY:
    procs.append(start(
        "relay",
        [PYTHON, "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "9000"],
        cwd=RELAY,
        extra_env={"RELAY_SECRET": RELAY_SECRET, "RELAY_ADMIN_KEY": RELAY_ADMIN_KEY},
    ))
    time.sleep(1.5)
    # health-check relay
    try:
        r = urllib.request.urlopen("http://127.0.0.1:9000/health", timeout=3).read()
        print(f"  relay health: {r.decode()}")
    except Exception as e:
        print(f"  relay health check failed: {e} — check /tmp/relay.log")
    print(f"  Relay admin key: {RELAY_ADMIN_KEY}")
else:
    print(f"  Skipping local relay — using {RELAY_URL_PUBLIC}")

# 2. GCS bridge (main.py)
procs.append(start(
    "gcs_bridge",
    [PYTHON, "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"],
    cwd=ROOT,
    extra_env={
        "RELAY_URL":          BRIDGE_RELAY_URL,
        "RELAY_BRIDGE_TOKEN": RELAY_BRIDGE_TOKEN,
        "RELAY_CHANNEL":      RELAY_CHANNEL,
        "RELAY_DEVICE_NAME":  RELAY_DEVICE_NAME,
    },
))

time.sleep(1.5)

# health-check bridge
try:
    r = urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=3).read()
    print(f"  bridge health: {r.decode()}")
except Exception as e:
    print(f"  bridge health check failed: {e} — check /tmp/gcs_bridge.log")

# 3. Static file server — serve.py redirects / → /static/index.html
procs.append(start(
    "static",
    [PYTHON, str(ROOT / "serve.py"), "8001"],
    cwd=ROOT,
))

time.sleep(0.5)

# get LAN IP
import socket
lan_ip = socket.gethostbyname(socket.gethostname())
# sometimes returns 127.0.0.1 on macOS; use a more reliable method
try:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
except Exception:
    pass

print(textwrap.dedent(f"""
╔══════════════════════════════════════════════════════════════╗
║  All services running!                                       ║
║                                                              ║
║  Laptop browser (you)  → http://localhost:8001               ║
║  Same Wi-Fi (phone)    → http://{lan_ip}:8001           ║
║  Anywhere (after deploy) → deploy relay first                ║
║                                                              ║
║  This device's bridge name: {RELAY_DEVICE_NAME:<33}║
║  Relay: {'PUBLIC → ' + RELAY_URL_PUBLIC if USE_PUBLIC_RELAY else 'LOCAL → ws://127.0.0.1:9000'}
║                                                              ║
║  To add another device as a bridge, on that device run:      ║
║    RELAY_URL={BRIDGE_RELAY_URL}
║    RELAY_BRIDGE_TOKEN=<bridge-token>                         ║
║    RELAY_DEVICE_NAME=tablet-1                                ║
║    python -m uvicorn main:app --host 0.0.0.0 --port 8000     ║
║                                                              ║
║  If the UI shows 'reconnecting', hard-refresh the page:      ║
║    Mac: Cmd+Shift+R    Android/iOS: hold refresh button      ║
╚══════════════════════════════════════════════════════════════╝
"""))

print("Press Ctrl-C to stop all services.\n")
try:
    for p in procs:
        p.wait()
except KeyboardInterrupt:
    print("\nStopping all services...")
    for p in procs:
        p.terminate()
    for f in log_files:
        try:
            f.close()
        except Exception:
            pass
    print("Done.")
