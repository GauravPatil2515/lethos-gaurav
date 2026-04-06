#!/usr/bin/env python3
"""Generate relay secret + tokens and write relay/.tokens.local.

Usage:
  # Basic (one bridge token):
  RELAY_SECRET=... python generate_tokens.py

  # Multiple named bridge devices — one token per device:
  RELAY_DEVICES="laptop,tablet-1,pi-zero" python generate_tokens.py

  # Let the script generate a random secret:
  python generate_tokens.py

If RELAY_SECRET is not set, a random 32-byte hex secret will be generated.
Each device in RELAY_DEVICES gets its own bridge token that embeds the device
name so the GCS UI can display "laptop", "tablet-1", etc. in the bridge selector.
"""
from __future__ import annotations
import os
import pathlib
import secrets
from auth import make_token

_HERE = pathlib.Path(__file__).parent

secret = os.environ.get('RELAY_SECRET')
if not secret:
    secret = secrets.token_hex(32)
    os.environ['RELAY_SECRET'] = secret

channel = os.environ.get('RELAY_CHANNEL', 'my-fleet')

# Devices: comma-separated names, e.g. "laptop,tablet-1,raspberry-pi"
devices_env = os.environ.get('RELAY_DEVICES', '').strip()
device_names = [d.strip() for d in devices_env.split(',') if d.strip()] if devices_env else []

# Always generate at least one generic bridge token (backward-compatible)
bridge_tok = make_token(channel, 'bridge', 365 * 24 * 3600)

operator_tok = make_token(channel, 'operator', 30 * 24 * 3600)

lines = [
    f"RELAY_SECRET={secret}",
    f"RELAY_CHANNEL={channel}",
    f"RELAY_BRIDGE_TOKEN={bridge_tok}",
    f"RELAY_OPERATOR_TOKEN={operator_tok}",
]

# Named bridge tokens — one per device
named_toks: dict[str, str] = {}
for dev in device_names:
    tok = make_token(channel, 'bridge', 365 * 24 * 3600, device_name=dev)
    safe_key = dev.upper().replace('-', '_').replace(' ', '_')
    key = f"RELAY_BRIDGE_TOKEN_{safe_key}"
    named_toks[dev] = tok
    lines.append(f"{key}={tok}")

out = '\n'.join(lines) + '\n'
with open(_HERE / '.tokens.local', 'w') as f:
    f.write(out)

print(out)
print('Wrote relay/.tokens.local  (chmod 600 recommended)\n')

if named_toks:
    print('Per-device bridge tokens generated:')
    for dev, tok in named_toks.items():
        print(f'  {dev}: …{tok[-12:]}')
    print()
    print('On each device, set:')
    print('  export RELAY_DEVICE_NAME=<device-name>')
    print('  export RELAY_BRIDGE_TOKEN=<that-device-token>')
    print('  export RELAY_URL=<your-relay-wss-url>')
    print('  python -m uvicorn main:app --host 0.0.0.0 --port 8000')
else:
    print('Tip: set RELAY_DEVICES="laptop,tablet-1" to generate per-device named tokens.')
