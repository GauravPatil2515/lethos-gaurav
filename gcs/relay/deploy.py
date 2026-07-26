#!/usr/bin/env python3
"""
deploy.py — Deploy the GCS relay to Fly.io and update config.js automatically.

Run from repo root:
    python relay/deploy.py

Prerequisites:
    1. fly CLI installed  (curl -L https://fly.io/install.sh | sh)
    2. Logged in          (fly auth login)
    3. relay/.tokens.local exists (python relay/generate_tokens.py)
"""
from __future__ import annotations
import os, pathlib, subprocess, sys, re

ROOT      = pathlib.Path(__file__).parent.parent.resolve()
RELAY_DIR = ROOT / "relay"
CONFIG_JS = ROOT / "static" / "js" / "config.js"
FLY_BIN   = pathlib.Path.home() / ".fly" / "bin" / "fly"
FLY       = str(FLY_BIN) if FLY_BIN.exists() else "fly"

# ── Helpers ──────────────────────────────────────────────────────────────────

def run(args, **kw):
    print(f"  $ {' '.join(str(a) for a in args)}")
    result = subprocess.run(args, **kw)
    if result.returncode != 0:
        sys.exit(result.returncode)
    return result

def run_out(args):
    r = subprocess.run(args, capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


# ── Load tokens ───────────────────────────────────────────────────────────────

tokens_file = RELAY_DIR / ".tokens.local"
if not tokens_file.exists():
    print("ERROR: relay/.tokens.local not found.")
    print("       Run first:  python relay/generate_tokens.py")
    sys.exit(1)

env = {}
for line in tokens_file.read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()

RELAY_SECRET       = env.get("RELAY_SECRET", "")
RELAY_ADMIN_KEY    = os.urandom(16).hex()          # fresh admin key each deploy
RELAY_BRIDGE_TOKEN = env.get("RELAY_BRIDGE_TOKEN", "")
RELAY_OP_TOKEN     = env.get("RELAY_OPERATOR_TOKEN", "")

if not RELAY_SECRET or not RELAY_BRIDGE_TOKEN:
    print("ERROR: RELAY_SECRET or RELAY_BRIDGE_TOKEN missing from .tokens.local")
    sys.exit(1)

# ── 1. Check fly auth ─────────────────────────────────────────────────────────

print("\n[1/5] Checking Fly.io authentication…")
whoami = run_out([FLY, "auth", "whoami"])
if "No access token" in whoami or "login" in whoami.lower():
    print("  Not logged in. Please run:  fly auth login")
    print("  Then re-run this script.")
    sys.exit(1)
print(f"  Logged in as: {whoami}")

# ── 2. Read app name from fly.toml ────────────────────────────────────────────

print("\n[2/5] Reading app name from fly.toml…")
toml_text = (RELAY_DIR / "fly.toml").read_text()
match = re.search(r'^app\s*=\s*"([^"]+)"', toml_text, re.MULTILINE)
if not match:
    print("ERROR: could not find app = \"...\" in relay/fly.toml")
    sys.exit(1)
APP_NAME = match.group(1)
print(f"  App name: {APP_NAME}")

# ── 3. Create app if it doesn't exist ─────────────────────────────────────────

print("\n[3/5] Ensuring Fly.io app exists…")
existing = run_out([FLY, "apps", "list"])
if APP_NAME not in existing:
    print(f"  Creating new app: {APP_NAME}")
    run([FLY, "apps", "create", APP_NAME, "--machines"], cwd=RELAY_DIR)
else:
    print(f"  App {APP_NAME!r} already exists — skipping create")

# ── 4. Set secrets ────────────────────────────────────────────────────────────

print("\n[4/5] Setting Fly.io secrets…")
run([FLY, "-a", APP_NAME, "secrets", "set",
     f"RELAY_SECRET={RELAY_SECRET}",
     f"RELAY_ADMIN_KEY={RELAY_ADMIN_KEY}",
     ], cwd=RELAY_DIR)
print(f"  RELAY_ADMIN_KEY (for /channels): {RELAY_ADMIN_KEY}")
# Update .tokens.local with new admin key
updated = ""
found_admin = False
for line in tokens_file.read_text().splitlines():
    if line.startswith("RELAY_ADMIN_KEY="):
        updated += f"RELAY_ADMIN_KEY={RELAY_ADMIN_KEY}\n"
        found_admin = True
    else:
        updated += line + "\n"
if not found_admin:
    updated += f"RELAY_ADMIN_KEY={RELAY_ADMIN_KEY}\n"
tokens_file.write_text(updated)

# ── 5. Deploy ─────────────────────────────────────────────────────────────────

print("\n[5/5] Deploying relay to Fly.io…")
run([FLY, "deploy", "--remote-only", "-a", APP_NAME], cwd=RELAY_DIR)

# ── Done — update config.js ───────────────────────────────────────────────────

public_url  = f"wss://{APP_NAME}.fly.dev"
bridge_url  = f"wss://{APP_NAME}.fly.dev"   # bridge connects via wss too

print(f"\n  Public relay URL: {public_url}")

# Patch RELAY_URL in config.js
config_text = CONFIG_JS.read_text()
config_text = re.sub(
    r"export const RELAY_URL\s*=\s*'[^']*';",
    f"export const RELAY_URL   = '{public_url}';",
    config_text,
)
config_text = re.sub(
    r"export const RELAY_TOKEN\s*=\s*'[^']*';",
    f"export const RELAY_TOKEN = '{RELAY_OP_TOKEN}';",
    config_text,
)
CONFIG_JS.write_text(config_text)
print(f"  config.js updated → RELAY_URL = {public_url!r}")

# Patch bridge token in .tokens.local for the bridge startup
bridge_line = f"RELAY_URL_PUBLIC={bridge_url}\n"
if "RELAY_URL_PUBLIC=" not in tokens_file.read_text():
    with tokens_file.open("a") as f:
        f.write(bridge_line)

sep = "═" * 64
print(f"""
{sep}
  DEPLOYMENT COMPLETE
{sep}

  Public relay:    {public_url}
  Admin health:    https://{APP_NAME}.fly.dev/health

  Your phone/tablet — open from any network:
    http://192.168.1.106:8001     (while on same Wi-Fi)
    — OR serve static publicly (GitHub Pages / Netlify)

  To restart bridge pointing at Fly.io relay:
    RELAY_URL={bridge_url} \\
    RELAY_BRIDGE_TOKEN={RELAY_BRIDGE_TOKEN[:40]}... \\
    RELAY_CHANNEL=my-fleet \\
    uvicorn main:app --host 0.0.0.0 --port 8000

  Note: Fly.io free machines sleep after ~5 min of no connections.
  First connection wakes the relay in ~2-3 seconds (normal).
{sep}
""")
