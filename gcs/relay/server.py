"""
GCS Relay Server
================
Acts as a WebSocket hub between bridge devices (laptops/RPis with drones
attached) and remote GCS clients anywhere on the internet.

Architecture:
  Bridge  ──ws──► /ws/bridge  ──telemetry fan-out──► Operators + Viewers
  Operator ──ws──► /ws/gcs    ──commands──► Bridge(s) ──ack──► Operators

WebSocket endpoints:
  /ws/bridge?token=<JWT>   — bridge device (publishes telemetry, executes commands)
  /ws/gcs?token=<JWT>      — remote GCS client (operator or viewer)

REST endpoints:
  GET  /health             — server health (public)
  GET  /channels           — active channel status (requires X-Admin-Key header)

Authentication:
  Every WebSocket connection requires a signed JWT in the `token` query parameter.
  Tokens are generated with auth.py and verified using RELAY_SECRET.

Environment variables  (set in .env or as container env):
  RELAY_SECRET      REQUIRED — HMAC-SHA256 signing secret (32+ random bytes)
  RELAY_ADMIN_KEY   Optional — protects /channels endpoint
  PORT              Optional — TCP port to listen on (default: 8080)

Deployment:
  uvicorn server:app --host 0.0.0.0 --port 8080
  (TLS is terminated by Fly.io / Nginx / Cloudflare in front)
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import jwt
from fastapi import FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

# auth.py lives in the same directory
from auth import verify_token

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

RELAY_ADMIN_KEY: str | None = os.environ.get("RELAY_ADMIN_KEY")

# ---------------------------------------------------------------------------
# Channel state
# ---------------------------------------------------------------------------

@dataclass
class BridgeMeta:
    """Metadata about a connected bridge device."""
    ws_id:       str
    device_name: str
    connected_at: float
    ws:          WebSocket


@dataclass
class ChannelState:
    """All live connections grouped by a logical channel name."""
    name: str
    # ws_id → WebSocket
    bridges:   dict[str, WebSocket] = field(default_factory=dict)
    operators: dict[str, WebSocket] = field(default_factory=dict)
    viewers:   dict[str, WebSocket] = field(default_factory=dict)
    # ws_id → BridgeMeta  (device name, connect time, etc.)
    bridge_meta: dict[str, BridgeMeta] = field(default_factory=dict)
    # Latest telemetry per bridge: ws_id → payload
    last_telemetry_by_bridge: dict[str, dict] = field(default_factory=dict)
    # Latest merged telemetry payload — replayed to new joiners so the UI isn't blank
    last_telemetry: dict | None = None

    def is_empty(self) -> bool:
        return not self.bridges and not self.operators and not self.viewers

    def all_clients(self) -> dict[str, WebSocket]:
        return {**self.operators, **self.viewers}

    def bridge_list_payload(self) -> list[dict]:
        """Return a serialisable list of connected bridges for the UI."""
        return [
            {
                "bridge_id":    meta.ws_id,
                "device_name":  meta.device_name,
                "connected_at": meta.connected_at,
            }
            for meta in self.bridge_meta.values()
        ]


# Global channel registry (in-memory; no persistence needed)
_channels: dict[str, ChannelState] = {}


def _get_or_create(name: str) -> ChannelState:
    if name not in _channels:
        _channels[name] = ChannelState(name=name)
        log.info("Channel created: %s", name)
    return _channels[name]


def _cleanup(ch: ChannelState) -> None:
    """Remove an empty channel from the registry."""
    if ch.is_empty() and ch.name in _channels:
        del _channels[ch.name]
        log.info("Channel removed (empty): %s", ch.name)


# ---------------------------------------------------------------------------
# WebSocket helpers
# ---------------------------------------------------------------------------

async def _send(ws: WebSocket, msg: dict) -> bool:
    """Send a JSON message; return False if the socket is dead."""
    try:
        await ws.send_text(json.dumps(msg))
        return True
    except Exception:
        return False


async def _broadcast(targets: dict[str, WebSocket], msg: dict) -> set[str]:
    """
    Broadcast a JSON message to all targets.
    Returns the set of ws_ids whose sockets are dead and should be removed.
    """
    payload = json.dumps(msg)
    dead: set[str] = set()
    for ws_id, ws in list(targets.items()):
        try:
            await ws.send_text(payload)
        except Exception:
            dead.add(ws_id)
    return dead


# ---------------------------------------------------------------------------
# Authentication helper
# ---------------------------------------------------------------------------

def _authenticate(token: str | None, expected_role: str | set[str]) -> dict:
    """
    Validate a JWT token and check the role claim.

    Accepts token from ?token= query param OR Authorization: Bearer <token> header.
    Returns the decoded payload on success.
    Raises HTTPException on any auth failure (to be caught and converted to
    a WebSocket close before the connection is accepted).
    """
    if not token:
        raise HTTPException(status_code=401, detail="Missing token (query param or Authorization header)")
    try:
        claims = verify_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid token: {exc}")

    allowed = {expected_role} if isinstance(expected_role, str) else set(expected_role)
    if claims.get("role") not in allowed:
        raise HTTPException(
            status_code=403,
            detail=f"Token role {claims.get('role')!r} is not allowed here (need {sorted(allowed)})",
        )
    return claims


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(_app: FastAPI):
    log.info("GCS Relay server started — admin key: %s",
             "set" if RELAY_ADMIN_KEY else "NOT SET (public /channels)")
    yield
    log.info("GCS Relay server stopped")


app = FastAPI(title="GCS Relay", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# /ws/bridge — bridge device endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws/bridge")
async def bridge_ws(
    websocket: WebSocket,
    token:       str = Query(default=None),
    device_name: str = Query(default=None),
):
    """
    Bridge device WebSocket.

    Auth: ?token=<JWT> query param  OR  Authorization: Bearer <JWT> header.
    Optional: ?device_name=<label>  Override the bridge's display name.
              Falls back to the JWT `device_name` claim, then the hostname claim.

    Expected message types from bridge → relay:
      {"type": "hello",        "device_name": "tablet-1"}    ← first frame (optional)
      {"type": "telemetry",    "payload": {...}}
      {"type": "command_ack",  "mid": "uuid",  "result": {...}}
      {"type": "ping"}

    Expected message types from relay → bridge:
      {"type": "welcome",      "bridge_id": "hex"}           ← server sends after hello
      {"type": "command",      "endpoint": "/cmd/arm", "body": {...}, "mid": "uuid"}
      {"type": "pong"}
    """
    import time as _time

    # Accept first so we can close with a meaningful code if auth fails
    await websocket.accept()

    # Prefer Authorization header over query param (avoids token in server logs)
    auth_header = websocket.headers.get("authorization", "")
    effective_token = token
    if auth_header.lower().startswith("bearer "):
        effective_token = auth_header[7:].strip()

    try:
        claims = _authenticate(effective_token, "bridge")
    except HTTPException as exc:
        log.warning("Bridge auth failed: %s", exc.detail)
        await websocket.close(code=4001, reason=exc.detail)
        return

    channel_name: str = claims["channel"]
    ws_id: str = uuid.uuid4().hex

    # Resolve device name: query param > JWT claim > generic label
    resolved_name: str = (
        device_name
        or claims.get("device_name")
        or claims.get("hostname")
        or f"bridge-{ws_id[:6]}"
    )

    ch = _get_or_create(channel_name)
    ch.bridges[ws_id]     = websocket
    ch.bridge_meta[ws_id] = BridgeMeta(
        ws_id=ws_id,
        device_name=resolved_name,
        connected_at=_time.time(),
        ws=websocket,
    )

    log.info("Bridge connected   channel=%-20s device=%-16s ws=%s  total=%d",
             channel_name, resolved_name, ws_id[:8], len(ch.bridges))

    # Tell this bridge its assigned ID so it can stamp telemetry
    await _send(websocket, {"type": "welcome", "bridge_id": ws_id, "device_name": resolved_name})

    # Notify all GCS clients that a new bridge is available
    bridge_list_msg = {"type": "bridge_list", "bridges": ch.bridge_list_payload()}
    await _broadcast(ch.all_clients(), bridge_list_msg)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg: dict = json.loads(raw)
            except json.JSONDecodeError:
                log.debug("Bridge sent non-JSON frame, ignoring")
                continue

            mtype = msg.get("type")

            if mtype == "hello":
                # Late rename (bridge sent hello after connect)
                new_name = msg.get("device_name") or resolved_name
                resolved_name = new_name
                ch.bridge_meta[ws_id].device_name = new_name
                await _send(websocket, {"type": "welcome", "bridge_id": ws_id, "device_name": new_name})
                await _broadcast(ch.all_clients(),
                                 {"type": "bridge_list", "bridges": ch.bridge_list_payload()})

            elif mtype == "telemetry":
                # Cache + fan-out to all operators and viewers in this channel.
                # Include bridge_id so the UI can attribute telemetry to a device.
                payload: dict = msg.get("payload") or {}
                payload["_bridge_id"]   = ws_id
                payload["_device_name"] = resolved_name
                ch.last_telemetry_by_bridge[ws_id] = payload
                ch.last_telemetry = payload
                tele_msg = {"type": "telemetry", "payload": payload, "bridge_id": ws_id}
                dead_ops = await _broadcast(ch.operators, tele_msg)
                dead_vws = await _broadcast(ch.viewers,   tele_msg)
                for d in dead_ops: ch.operators.pop(d, None)
                for d in dead_vws: ch.viewers.pop(d, None)

            elif mtype == "command_ack":
                # Forward the ack back to all operators so they can match by mid
                ack = {
                    "type":      "command_ack",
                    "mid":       msg.get("mid"),
                    "result":    msg.get("result") or {},
                    "bridge_id": ws_id,
                }
                dead = await _broadcast(ch.operators, ack)
                for d in dead: ch.operators.pop(d, None)

            elif mtype == "ping":
                await _send(websocket, {"type": "pong"})

            else:
                log.debug("Bridge unknown message type %r — ignored", mtype)

    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        log.warning("Bridge ws error  channel=%s  %s", channel_name, exc)
    finally:
        ch.bridges.pop(ws_id, None)
        ch.bridge_meta.pop(ws_id, None)
        ch.last_telemetry_by_bridge.pop(ws_id, None)
        # Notify remaining GCS clients that this bridge left
        gone_msg = {"type": "bridge_list", "bridges": ch.bridge_list_payload()}
        await _broadcast(ch.all_clients(), gone_msg)
        _cleanup(ch)
        log.info("Bridge disconnected channel=%-20s device=%-16s ws=%s",
                 channel_name, resolved_name, ws_id[:8])


# ---------------------------------------------------------------------------
# /ws/gcs — remote GCS client endpoint (operator or viewer)
# ---------------------------------------------------------------------------

@app.websocket("/ws/gcs")
async def gcs_ws(websocket: WebSocket, token: str = Query(default=None)):
    """
    Remote GCS client WebSocket.

    Auth: ?token=<JWT> query param  OR  Authorization: Bearer <JWT> header.
    (Browser WebSocket API cannot set headers, so query param is kept.)

    Expected message types from operator → relay:
      {"type": "command",   "endpoint": "/cmd/arm", "body": {...}, "mid": "uuid"}
      {"type": "ping"}

    Viewers may connect but any messages they send are silently ignored.

    Expected message types from relay → client:
      {"type": "telemetry",   "payload": {...}}
      {"type": "command_ack", "mid": "uuid", "result": {...}}
      {"type": "pong"}
    """
    await websocket.accept()

    # Prefer Authorization header over query param
    auth_header = websocket.headers.get("authorization", "")
    effective_token = token
    if auth_header.lower().startswith("bearer "):
        effective_token = auth_header[7:].strip()

    try:
        claims = _authenticate(effective_token, {"operator", "viewer"})
    except HTTPException as exc:
        log.warning("GCS auth failed: %s", exc.detail)
        await websocket.close(code=4001, reason=exc.detail)
        return

    channel_name: str = claims["channel"]
    role: str         = claims["role"]
    ws_id: str        = uuid.uuid4().hex

    ch = _get_or_create(channel_name)
    if role == "operator":
        ch.operators[ws_id] = websocket
    else:
        ch.viewers[ws_id] = websocket

    log.info("GCS connected      channel=%-20s role=%-8s ws=%s",
             channel_name, role, ws_id[:8])

    # Replay the latest cached telemetry so the UI isn't blank
    if ch.last_telemetry:
        await _send(websocket, {"type": "telemetry", "payload": ch.last_telemetry})

    # Send the current bridge list so the UI immediately knows which devices are live
    await _send(websocket, {"type": "bridge_list", "bridges": ch.bridge_list_payload()})

    try:
        while True:
            raw = await websocket.receive_text()

            # Viewers can connect but cannot send commands
            if role != "operator":
                continue

            try:
                msg: dict = json.loads(raw)
            except json.JSONDecodeError:
                continue

            mtype = msg.get("type")

            if mtype == "command":
                # Forward to a specific bridge (if bridge_id given) or all bridges.
                target_bridge_id: str | None = msg.get("bridge_id")

                if not ch.bridges:
                    # No bridge available — send immediate error ack
                    await _send(websocket, {
                        "type":   "command_ack",
                        "mid":    msg.get("mid"),
                        "result": {
                            "result": "error",
                            "error":  "No bridge device connected in this channel",
                        },
                    })
                    continue

                cmd_fwd = {
                    "type":     "command",
                    "endpoint": msg.get("endpoint"),
                    "body":     msg.get("body") or {},
                    "mid":      msg.get("mid") or uuid.uuid4().hex,
                }

                if target_bridge_id:
                    # Route to specific bridge
                    target_ws = ch.bridges.get(target_bridge_id)
                    if not target_ws:
                        await _send(websocket, {
                            "type":   "command_ack",
                            "mid":    msg.get("mid"),
                            "result": {
                                "result": "error",
                                "error":  f"Bridge {target_bridge_id!r} not found in channel",
                            },
                        })
                        continue
                    ok = await _send(target_ws, cmd_fwd)
                    if not ok:
                        ch.bridges.pop(target_bridge_id, None)
                        ch.bridge_meta.pop(target_bridge_id, None)
                else:
                    # Broadcast to ALL bridges in the channel
                    dead = await _broadcast(ch.bridges, cmd_fwd)
                    for d in dead:
                        ch.bridges.pop(d, None)
                        ch.bridge_meta.pop(d, None)

            elif mtype == "ping":
                await _send(websocket, {"type": "pong"})

            else:
                log.debug("GCS unknown message type %r — ignored", mtype)

    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        log.warning("GCS ws error  channel=%s role=%s  %s", channel_name, role, exc)
    finally:
        if role == "operator":
            ch.operators.pop(ws_id, None)
        else:
            ch.viewers.pop(ws_id, None)
        _cleanup(ch)
        log.info("GCS disconnected   channel=%-20s role=%-8s ws=%s",
                 channel_name, role, ws_id[:8])


# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health() -> dict[str, Any]:
    """Public health endpoint — useful for uptime monitors."""
    total_bridges   = sum(len(c.bridges)   for c in _channels.values())
    total_operators = sum(len(c.operators) for c in _channels.values())
    total_viewers   = sum(len(c.viewers)   for c in _channels.values())
    return {
        "status":          "ok",
        "channels":        len(_channels),
        "total_bridges":   total_bridges,
        "total_operators": total_operators,
        "total_viewers":   total_viewers,
    }


@app.get("/channels")
async def channels_info(x_admin_key: str | None = Header(default=None, alias="X-Admin-Key")) -> dict:
    """
    Detailed channel listing.
    Protected by X-Admin-Key header when RELAY_ADMIN_KEY env var is set.
    """
    if RELAY_ADMIN_KEY and x_admin_key != RELAY_ADMIN_KEY:
        raise HTTPException(status_code=403, detail="Invalid or missing X-Admin-Key")
    return {
        name: {
            "bridges":       len(ch.bridges),
            "operators":     len(ch.operators),
            "viewers":       len(ch.viewers),
            "has_telemetry": ch.last_telemetry is not None,
            "bridge_devices": ch.bridge_list_payload(),
        }
        for name, ch in _channels.items()
    }
