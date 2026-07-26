"""
GCS Backend — Multi-vehicle Ground Control Station.

Automatically discovers and maintains connections to all available MAVLink
vehicles across UDP, TCP, and serial interfaces simultaneously.  Each
interface becomes a persistent "link"; each unique MAVLink sysid becomes
a tracked vehicle with its own telemetry parser.

Environment variables (all optional):
  MAV_CONNECTION  — lock to ONE specific interface (skip auto-scan)
  SERIAL_BAUD     — baud rate for serial (default: 57600)
  BROADCAST_HZ    — telemetry broadcast rate (default: 20 Hz)

See config.py for full configuration options.
"""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
import platform as _platform
import re
import socket
import sys
import threading
import time as _time
import queue as _queue
from contextlib import asynccontextmanager
from typing import Any

try:
    from serial.tools import list_ports as _serial_list_ports
except ImportError:
    _serial_list_ports = None

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from chatgen import UAVParser, create_connection, mavlink_reader
from pymavlink import mavutil

try:
    import websockets as _websockets          # used by relay bridge mode
except ImportError:
    _websockets = None

try:
    import httpx as _httpx
except ImportError:
    _httpx = None

# Import centralized config
from config import config, validate_config, get_config_summary

# Import core modules
from core.connection_manager import ConnectionManager
from core.vehicle_manager import VehicleManager

# Import API routers
from api import commands, connections, video, logs

# ---------------------------------------------------------------------------
# Configuration constants (from config module)
# ---------------------------------------------------------------------------

UDP_CANDIDATES = config.connection.udp_candidates
TCP_CANDIDATES = config.connection.tcp_candidates
SERIAL_BAUDS = config.connection.serial_bauds
FC_VIDS = config.connection.fc_vids

PROBE_TIMEOUT = config.connection.probe_timeout
SCAN_INTERVAL = config.connection.scan_interval
STALE_TIMEOUT = config.connection.stale_timeout

LOGS_DIR = config.logs.directory

RELAY_URL = config.relay.url
RELAY_BRIDGE_TOKEN = config.relay.bridge_token
RELAY_CHANNEL = config.relay.channel
RELAY_DEVICE_NAME = config.relay.device_name

ALLOWED_ORIGINS = config.cors.allowed_origins
ALLOWED_METHODS = config.cors.allowed_methods
ALLOWED_HEADERS = config.cors.allowed_headers

BROADCAST_HZ = config.connection.broadcast_hz

FIXED_CONNECTION = os.getenv("MAV_CONNECTION") or os.getenv("SERIAL_DEVICE")
AUTO_MODE = FIXED_CONNECTION is None

SERIAL_BAUD = config.connection.serial_baud


def _is_serial(conn: str) -> bool:
    return not any(conn.lower().startswith(p) for p in ("udp", "tcp", "serial:", "auto"))


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Global shared objects
# ---------------------------------------------------------------------------

ws_manager = ConnectionManager()
vm = VehicleManager()
_cmd_lock = threading.Lock()

_app_loop: asyncio.AbstractEventLoop | None = None
_link_tasks: dict[str, asyncio.Task] = {}
_reconnect_event = asyncio.Event()

# ---------------------------------------------------------------------------
# Broadcast loop  (reads latest state directly from VehicleManager)
# ---------------------------------------------------------------------------

async def _broadcast_loop() -> None:
    interval = 1.0 / BROADCAST_HZ
    _idle_tick = 0
    while True:
        if ws_manager.client_count > 0:
            payload = vm.get_broadcast_payload()
            if payload.get("_vehicle_count", 0) > 0:
                _idle_tick = 0
                await ws_manager.broadcast(json.dumps(payload))
            else:
                # No vehicles — send a status ping every ~2 s
                _idle_tick += 1
                if _idle_tick >= int(BROADCAST_HZ * 2):
                    _idle_tick = 0
                    await ws_manager.broadcast(json.dumps(payload))
        await asyncio.sleep(interval)


# ---------------------------------------------------------------------------
# Serial port detection
# ---------------------------------------------------------------------------

def _get_serial_candidates() -> list[str]:
    """Return deduplicated serial port device paths for likely FCs.

    On macOS, pyserial lists BOTH ``/dev/cu.<name>`` (callout — correct for
    data) and ``/dev/tty.<name>`` (dial-in) for every USB serial adapter.
    Opening both simultaneously causes port contention and drops the link.
    We keep only the ``cu.`` variant on macOS.
    """
    if _serial_list_ports is None:
        return []
    results: list[str] = []
    _seen_names: set[str] = set()   # canonical base-name (without cu./tty. prefix)
    try:
        for port in _serial_list_ports.comports():
            dev  = port.device
            vid  = getattr(port, "vid", None)
            name = dev.lower()

            is_candidate = (
                vid in FC_VIDS
                or "ttyacm"    in name
                or "ttyusb"    in name
                or "usbmodem"  in name
                or "usbserial" in name
                or bool(re.search(r'(^|[/\\])com\d+', name))
            )
            if not is_candidate:
                continue

            # macOS deduplication: prefer cu.* over tty.*
            if _platform.system() == "Darwin":
                basename = re.sub(r'^/dev/(cu|tty)\.', '', dev)
                if name.startswith("/dev/tty.") and basename in _seen_names:
                    continue          # drop tty.* duplicate
                _seen_names.add(basename)

            results.append(dev)
    except Exception:
        pass
    return results


# ---------------------------------------------------------------------------
# Link runners  (one async task per interface, self-cleaning)
# ---------------------------------------------------------------------------

async def _run_network_link(conn_str: str, baud: int) -> None:
    """Open a UDP/TCP link and read until death."""
    # For TCP links, do a quick reachability check before calling pymavlink
    if conn_str.lower().startswith("tcp:"):
        parts = conn_str.split(":", 2)   # ['tcp', 'host', 'port']
        if len(parts) == 3:
            host, port_str = parts[1], parts[2]
            try:
                port = int(port_str)
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(1.0)
                result = sock.connect_ex((host, port))
                sock.close()
                if result != 0:
                    log.debug("TCP probe skip: %s (port closed)", conn_str)
                    return
            except Exception:
                return

    try:
        conn = await _app_loop.run_in_executor(
            None, create_connection, conn_str, baud, PROBE_TIMEOUT,
        )
    except Exception as exc:
        log.debug("Probe failed: %s — %s", conn_str, exc)
        return

    stop = vm.register_link(conn_str, conn, baud)

    # Open tlog file for this link
    tlog_path = LOGS_DIR / f"flight_{datetime.datetime.now():%Y%m%d_%H%M%S}_{conn_str.replace(':', '_')}.tlog"
    tlog_file = tlog_path.open("wb")
    log.info("Recording tlog to %s", tlog_path)

    def _on_msg(msg, _cs=conn_str):
        vm.on_message(msg, _cs)

    try:
        await _app_loop.run_in_executor(
            None, mavlink_reader, conn, _on_msg, stop, 60.0, tlog_file,
        )
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        log.warning("Link reader error (%s): %s", conn_str, exc)
    finally:
        vm.unregister_link(conn_str)
        try:
            tlog_file.close()
        except Exception:
            pass


async def _run_serial_link(dev: str) -> None:
    """Try each baud rate sequentially until one works, then read until death."""
    for baud in SERIAL_BAUDS:
        if vm.has_link(dev):
            return
        try:
            conn = await _app_loop.run_in_executor(
                None, create_connection, dev, baud, PROBE_TIMEOUT,
            )
        except Exception:
            continue   # wrong baud or device busy — try next

        stop = vm.register_link(dev, conn, baud)

        # Open tlog file for this link
        tlog_path = LOGS_DIR / f"flight_{datetime.datetime.now():%Y%m%d_%H%M%S}_{dev.replace('/', '_')}.tlog"
        tlog_file = tlog_path.open("wb")
        log.info("Recording tlog to %s", tlog_path)

        def _on_msg(msg, _dev=dev):
            vm.on_message(msg, _dev)

        try:
            await _app_loop.run_in_executor(
                None, mavlink_reader, conn, _on_msg, stop, 60.0, tlog_file,
            )
        finally:
            vm.unregister_link(dev)
            try:
                tlog_file.close()
            except Exception:
                pass
        return   # link died — connector will re-launch next cycle

    log.debug("Serial: no working baud for %s", dev)


# ---------------------------------------------------------------------------
# Main connector loop (replaces old _mavlink_connector)
# ---------------------------------------------------------------------------

async def _connector_loop() -> None:
    """
    Periodically discovers new interfaces and launches link runner tasks.
    Prunes stale vehicles.  In manual mode only opens the fixed link.
    """
    global AUTO_MODE, FIXED_CONNECTION

    while True:
        try:
            _reconnect_event.clear()

            # Clean up finished tasks
            dead = [k for k, t in _link_tasks.items() if t.done()]
            for k in dead:
                del _link_tasks[k]

            # Build candidate list
            if AUTO_MODE:
                candidates: list[tuple[str, bool]] = []   # (conn_str, is_serial)
                for c in UDP_CANDIDATES:
                    if c not in _link_tasks:
                        candidates.append((c, False))
                for c in TCP_CANDIDATES:
                    if c not in _link_tasks:
                        candidates.append((c, False))
                serial_devs = await _app_loop.run_in_executor(None, _get_serial_candidates)
                for dev in serial_devs:
                    if dev not in _link_tasks:
                        candidates.append((dev, True))
            else:
                candidates = []
                if FIXED_CONNECTION and FIXED_CONNECTION not in _link_tasks:
                    candidates.append((FIXED_CONNECTION, _is_serial(FIXED_CONNECTION)))

            # Launch link tasks
            for conn_str, is_ser in candidates:
                if conn_str not in _link_tasks:
                    if is_ser:
                        task = asyncio.create_task(_run_serial_link(conn_str))
                    else:
                        baud = SERIAL_BAUD if _is_serial(conn_str) else 115200
                        task = asyncio.create_task(_run_network_link(conn_str, baud))
                    _link_tasks[conn_str] = task

            # Update scan status
            vc = vm.vehicle_count()
            lc = vm.link_count()
            if vc > 0:
                vm.scan_status = (
                    f"{vc} vehicle{'s' if vc != 1 else ''} on "
                    f"{lc} link{'s' if lc != 1 else ''}"
                )
            elif _link_tasks:
                vm.scan_status = f"Probing {len(_link_tasks)} interface(s)…"
            else:
                vm.scan_status = "No interfaces found"

            vm.prune_stale(STALE_TIMEOUT)

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.error("Connector error: %s", exc)

        # Wait for next cycle — or immediate wake on reconnect signal
        try:
            await asyncio.wait_for(_reconnect_event.wait(), timeout=SCAN_INTERVAL)
        except asyncio.TimeoutError:
            pass


# ---------------------------------------------------------------------------
# Relay bridge — command executor + upstream WebSocket loop
# ---------------------------------------------------------------------------

async def _execute_relay_command(endpoint: str, body: dict) -> dict:
    """
    Execute a MAVLink command received from a remote relay operator.
    Returns a result dict identical to the local REST command endpoints.
    """
    endpoint = endpoint.strip().rstrip("/")
    try:
        if endpoint == "/cmd/arm":
            await commands._send_command_long(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, [1])
            return {"result": "ok", "command": "arm"}

        elif endpoint == "/cmd/disarm":
            await commands._send_command_long(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, [0])
            return {"result": "ok", "command": "disarm"}

        elif endpoint == "/cmd/rtl":
            await commands._send_command_long(mavutil.mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH, [])
            return {"result": "ok", "command": "rtl"}

        elif endpoint == "/cmd/takeoff":
            alt = float(body.get("alt", 10.0))
            await commands._send_command_long(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, [0, 0, 0, 0, 0, 0, alt])
            return {"result": "ok", "command": "takeoff", "alt": alt}

        elif endpoint == "/cmd/land":
            alt = float(body.get("alt", 0.0))
            await commands._send_command_long(mavutil.mavlink.MAV_CMD_NAV_LAND, [0, 0, 0, 0, 0, 0, alt])
            return {"result": "ok", "command": "land", "alt": alt}

        elif endpoint == "/cmd/loiter":
            t   = float(body.get("time", 10.0))
            alt = float(body.get("alt",  0.0))
            await commands._send_command_long(mavutil.mavlink.MAV_CMD_NAV_LOITER_TIME, [t, 0, 0, 0, 0, 0, alt])
            return {"result": "ok", "command": "loiter", "time": t, "alt": alt}

        elif endpoint == "/cmd/mission":
            return {"result": "error", "error": "Mission upload via relay is not supported yet"}

        elif endpoint == "/cmd/guided_goto":
            conn, ts, tc = commands._conn_targets()
            if conn is None:
                raise RuntimeError("No active MAVLink connection")
            lat = float(body.get("lat", 0))
            lon = float(body.get("lon", 0))
            alt = float(body.get("alt", 10.0))
            async with commands._cmd_lock:
                conn.mav.set_position_target_global_int_send(
                    0,
                    int(ts), int(tc),
                    mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                    0b0000111111111000,
                    int(lat * 1e7),
                    int(lon * 1e7),
                    alt,
                    0, 0, 0,
                    0, 0, 0,
                    0, 0
                )
            return {"result": "ok", "command": "guided_goto", "lat": lat, "lon": lon, "alt": alt}

        elif endpoint == "/cmd/set_mode":
            conn, ts, tc = commands._conn_targets()
            if conn is None:
                raise RuntimeError("No active MAVLink connection")
            mode = body.get("mode", "GUIDED")
            async with commands._cmd_lock:
                if isinstance(mode, int):
                    conn.mav.set_mode_send(int(ts), mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, mode)
                else:
                    mode_map = conn.mode_mapping()
                    if mode_map and mode.upper() in mode_map:
                        mode_id = mode_map[mode.upper()]
                        conn.mav.set_mode_send(int(ts), mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, mode_id)
                    else:
                        conn.mav.command_long_send(
                            int(ts), int(tc),
                            mavutil.mavlink.MAV_CMD_DO_SET_MODE, 0,
                            mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
                            0, 0, 0, 0, 0, 0
                        )
            return {"result": "ok", "command": "set_mode", "mode": mode}

        else:
            return {"result": "error", "error": f"Unknown endpoint: {endpoint!r}"}

    except RuntimeError as exc:
        return {"result": "error", "error": str(exc)}
    except Exception as exc:
        log.error("Relay command error (%s): %s", endpoint, exc)
        return {"result": "error", "error": str(exc)}


async def _relay_bridge_loop() -> None:
    """
    Bridge mode: maintain an upstream WebSocket to the relay server.

    - Pushes full telemetry at BROADCAST_HZ to remote clients.
    - Receives command messages, executes them locally, replies with command_ack.
    - Reconnects with exponential back-off on disconnect.
    """
    if not RELAY_URL or not RELAY_BRIDGE_TOKEN:
        return
    if _websockets is None:
        log.error("Relay bridge: 'websockets' package is not installed — bridge disabled")
        return

    url = f"{RELAY_URL.rstrip('/')}/ws/bridge"
    _bridge_headers = {"Authorization": f"Bearer {RELAY_BRIDGE_TOKEN}"}
    log.info("Relay bridge enabled  relay=%s  channel=%s  device=%s",
             RELAY_URL, RELAY_CHANNEL, RELAY_DEVICE_NAME)

    backoff     = 1.0
    MAX_BACKOFF = 60.0

    _assigned_bridge_id: list[str] = [""]

    while True:
        try:
            async with _websockets.connect(
                url,
                additional_headers = _bridge_headers,
                ping_interval  = 20,
                ping_timeout   = 15,
                max_size       = 4 * 1024 * 1024,   # 4 MB
            ) as ws:
                log.info("Relay bridge connected  channel=%s  device=%s",
                         RELAY_CHANNEL, RELAY_DEVICE_NAME)
                backoff = 1.0  # reset on success

                # Send hello immediately so the server knows our device name.
                await ws.send(json.dumps({
                    "type":        "hello",
                    "device_name": RELAY_DEVICE_NAME,
                }))

                # ── Telemetry sender sub-task ─────────────────────────────
                async def _sender() -> None:
                    interval = 1.0 / BROADCAST_HZ
                    while True:
                        payload = vm.get_broadcast_payload()
                        await ws.send(json.dumps({"type": "telemetry", "payload": payload}))
                        await asyncio.sleep(interval)

                sender_task = asyncio.create_task(_sender())

                # ── Command receiver ──────────────────────────────────────
                try:
                    async for raw in ws:
                        try:
                            msg = json.loads(raw)
                        except (json.JSONDecodeError, TypeError):
                            continue

                        mtype = msg.get("type")

                        if mtype == "welcome":
                            _assigned_bridge_id[0] = msg.get("bridge_id", "")
                            log.info("Relay welcome  bridge_id=%s  device=%s",
                                     _assigned_bridge_id[0][:8], msg.get("device_name"))

                        elif mtype == "command":
                            endpoint: str = msg.get("endpoint") or ""
                            body:     dict = msg.get("body") or {}
                            mid:      str  = msg.get("mid") or ""
                            log.info("Relay cmd: %s  mid=%s", endpoint, mid[:8] if mid else "?")
                            result = await _execute_relay_command(endpoint, body)
                            await ws.send(json.dumps({
                                "type":   "command_ack",
                                "mid":    mid,
                                "result": result,
                            }))

                        elif mtype == "ping":
                            await ws.send(json.dumps({"type": "pong"}))

                except Exception as exc:
                    log.warning("Relay bridge receive error: %s", exc)
                finally:
                    sender_task.cancel()
                    try:
                        await sender_task
                    except asyncio.CancelledError:
                        pass

        except asyncio.CancelledError:
            log.info("Relay bridge loop cancelled — shutting down")
            return
        except Exception as exc:
            log.warning("Relay bridge disconnected: %s  — retry in %.0f s", exc, backoff)

        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, MAX_BACKOFF)


# ---------------------------------------------------------------------------
# Environment validation
# ---------------------------------------------------------------------------

def _validate_env() -> None:
    """Log warnings for missing critical environment variables on startup."""
    warnings = validate_config()
    for w in warnings:
        log.warning("CONFIGURATION: %s", w)


# ---------------------------------------------------------------------------
# Lifespan — startup / shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _app_loop
    _app_loop = asyncio.get_running_loop()

    # Validate environment on startup
    _validate_env()

    # Ensure the logs directory exists on every startup
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log.info("Flight logs directory: %s", LOGS_DIR.resolve())

    # Set up global references for API modules
    commands.set_dependencies(vm, _app_loop, _cmd_lock)
    connections.set_globals(vm, _app_loop)

    broadcast_task = asyncio.create_task(_broadcast_loop())
    connector_task = asyncio.create_task(_connector_loop())
    relay_task     = asyncio.create_task(_relay_bridge_loop()) if RELAY_URL else None

    log.info("GCS backend started — mode: %s",
             "AUTO" if AUTO_MODE else FIXED_CONNECTION)
    if RELAY_URL:
        log.info("Relay bridge mode ON  relay=%s  channel=%s", RELAY_URL, RELAY_CHANNEL)

    yield

    connector_task.cancel()
    broadcast_task.cancel()
    if relay_task:
        relay_task.cancel()
    # Cancel all link tasks
    for t in _link_tasks.values():
        t.cancel()
    vm.close_all()
    for t in filter(None, (connector_task, broadcast_task, relay_task)):
        try:
            await t
        except asyncio.CancelledError:
            pass
    log.info("GCS backend shut down.")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(title="GCS Telemetry Backend", lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=ALLOWED_METHODS,
    allow_headers=ALLOWED_HEADERS,
)

# Include API routers
app.include_router(commands.router)
app.include_router(connections.router)
app.include_router(video.router)
app.include_router(logs.router)


# ---------------------------------------------------------------------------
# Root & Health endpoints
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
async def index():
    return FileResponse("static/index.html")


@app.get("/health")
async def health():
    return get_config_summary()


@app.get("/ready")
async def ready():
    """Readiness probe — returns 503 if no vehicle is connected."""
    if vm.vehicle_count() > 0:
        return {"status": "ready", "vehicles": vm.vehicle_count()}
    return JSONResponse(
        status_code=503,
        content={"status": "not_ready", "vehicles": 0, "message": "No MAVLink vehicle connected"},
    )


@app.get("/state")
async def get_state():
    """Return the latest telemetry snapshot as JSON (for polling clients)."""
    return vm.get_broadcast_payload()


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws/telemetry")
async def telemetry_ws(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        log.warning("WebSocket error: %s", exc)
    finally:
        await ws_manager.disconnect(websocket)


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    reload_enabled = os.getenv("RELOAD", "0") == "1"

    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=reload_enabled,
        log_level="info",
    )