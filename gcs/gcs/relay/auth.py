"""
JWT authentication helpers for the GCS relay server.

Tokens are signed HMAC-SHA256 JWTs.  The signing secret is read from the
RELAY_SECRET environment variable.

CLI usage (requires PyJWT installed):
  python auth.py generate --channel my-fleet --role bridge   [--expire 365d]
  python auth.py generate --channel my-fleet --role operator [--expire 30d]
  python auth.py generate --channel my-fleet --role viewer   [--expire 7d]
  python auth.py verify   <token>

Roles:
  bridge   — GCS backend that has drones physically connected.
             Publishes telemetry, receives & acknowledges commands.
  operator — Remote GCS client with full command authority.
  viewer   — Read-only observer (receives telemetry, cannot send commands).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Literal

import jwt  # PyJWT ≥ 2.x

ALGORITHM = "HS256"
VALID_ROLES: set[str] = {"bridge", "operator", "viewer"}


# ---------------------------------------------------------------------------
# Secret loader
# ---------------------------------------------------------------------------

def _secret() -> bytes:
    """Read RELAY_SECRET from environment.  Aborts if not set."""
    s = os.environ.get("RELAY_SECRET", "").strip()
    if not s:
        print(
            "ERROR: RELAY_SECRET environment variable is not set.\n"
            "       Generate one with:  python -c \"import secrets; print(secrets.token_hex(32))\"",
            file=sys.stderr,
        )
        sys.exit(1)
    if len(s) < 32:
        print(
            "WARNING: RELAY_SECRET is shorter than 32 characters — use a longer secret.",
            file=sys.stderr,
        )
    return s.encode()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def make_token(
    channel: str,
    role: str,
    expire_seconds: int,
    *,
    device_name: str | None = None,
) -> str:
    """Sign and return a JWT token.

    Args:
        channel:        Logical channel (e.g. 'my-fleet').
        role:           'bridge', 'operator', or 'viewer'.
        expire_seconds: Validity window in seconds.
        device_name:    Optional human-readable label for bridge tokens
                        (e.g. 'tablet-1', 'laptop-base').  Ignored for non-bridge roles.
    """
    if role not in VALID_ROLES:
        raise ValueError(f"role must be one of {sorted(VALID_ROLES)}, got {role!r}")
    now = int(time.time())
    payload = {
        "channel": channel,
        "role": role,
        "iat": now,
        "exp": now + expire_seconds,
    }
    if device_name and role == "bridge":
        payload["device_name"] = device_name
    return jwt.encode(payload, _secret(), algorithm=ALGORITHM)


def verify_token(token: str) -> dict:
    """
    Verify a JWT token and return its payload.

    Raises:
        jwt.ExpiredSignatureError — token has expired
        jwt.InvalidTokenError    — bad signature, malformed, missing claims, etc.
    """
    payload = jwt.decode(token, _secret(), algorithms=[ALGORITHM])
    # Enforce required claims
    for field in ("channel", "role", "exp"):
        if field not in payload:
            raise jwt.InvalidTokenError(f"Missing claim: {field}")
    if payload["role"] not in VALID_ROLES:
        raise jwt.InvalidTokenError(f"Unknown role: {payload['role']!r}")
    return payload


# ---------------------------------------------------------------------------
# Expiry parser
# ---------------------------------------------------------------------------

def _parse_expire(s: str) -> int:
    """Parse human-friendly durations into seconds.

    Examples: '30d', '24h', '90m', '3600' (raw seconds).
    """
    s = s.strip().lower()
    if s.endswith("d"):
        return int(s[:-1]) * 86_400
    if s.endswith("h"):
        return int(s[:-1]) * 3_600
    if s.endswith("m"):
        return int(s[:-1]) * 60
    return int(s)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="GCS Relay — JWT token tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Generate a bridge token valid for 1 year:
  RELAY_SECRET=mysecret python auth.py generate --channel my-fleet --role bridge --expire 365d

  # Generate an operator token valid for 30 days:
  RELAY_SECRET=mysecret python auth.py generate --channel my-fleet --role operator --expire 30d

  # Verify a token:
  RELAY_SECRET=mysecret python auth.py verify eyJhbGci...
""",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    # --- generate sub-command ---
    gen = sub.add_parser("generate", help="Generate a signed JWT token")
    gen.add_argument("--channel",  required=True,
                     help="Channel name (e.g. 'my-fleet')")
    gen.add_argument("--role",     required=True,
                     choices=sorted(VALID_ROLES),
                     help="Token role")
    gen.add_argument("--expire",      default="30d",
                     help="Expiry duration: 30d, 24h, 90m, or raw seconds (default: 30d)")
    gen.add_argument("--device-name", default=None,
                     help="Human-readable label for bridge tokens (e.g. 'tablet-1')")

    # --- verify sub-command ---
    ver = sub.add_parser("verify", help="Decode and verify an existing token")
    ver.add_argument("token", help="JWT string to verify")

    args = parser.parse_args()

    if args.cmd == "generate":
        exp_sec = _parse_expire(args.expire)
        dev_name = getattr(args, "device_name", None)
        token   = make_token(args.channel, args.role, exp_sec, device_name=dev_name)
        line    = "─" * 60
        print(f"\n{line}")
        print(f"  Channel : {args.channel}")
        print(f"  Role    : {args.role}")
        if dev_name:
            print(f"  Device  : {dev_name}")
        print(f"  Expires : in {exp_sec // 3600:.1f} h  ({exp_sec // 86400:.0f} d)")
        print(f"\n  TOKEN:\n")
        print(f"  {token}")
        print(f"{line}\n")

    elif args.cmd == "verify":
        try:
            payload = verify_token(args.token)
            import json
            print("VALID  ✓")
            print(json.dumps(payload, indent=2))
        except jwt.ExpiredSignatureError:
            print("INVALID ✗  Token has expired", file=sys.stderr)
            sys.exit(1)
        except jwt.InvalidTokenError as exc:
            print(f"INVALID ✗  {exc}", file=sys.stderr)
            sys.exit(1)
