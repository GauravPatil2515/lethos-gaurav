"""
GCS Backend — Multi-vehicle Ground Control Station.

Automatically discovers and maintains connections to all available MAVLink
vehicles across UDP, TCP, and serial interfaces simultaneously.  Each
interface becomes a persistent “link”; each unique MAVLink sysid becomes
a tracked vehicle with its own telemetry parser.

Environment variables (all optional):
  MAV_CONNECTION  — lock to ONE specific interface (skip auto-scan)
  SERIAL_BAUD     — baud rate for serial (default: 57600)
  BROADCAST_HZ    — telemetry broadcast rate (default: 20 Hz)
"""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
import pathlib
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
from pydantic import BaseModel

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

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_explicit_conn  = os.getenv("MAV_CONNECTION") or os.getenv("SERIAL_DEVICE")
SERIAL_BAUD:  int   = int(os.getenv("SERIAL_BAUD", "57600"))
BROADCAST_HZ: float = float(os.getenv("BROADCAST_HZ", "20"))

# When set, only this one interface is used (manual mode).
FIXED_CONNECTION: str | None = _explicit_conn
AUTO_MODE: bool = _explicit_conn is None

# ---------------------------------------------------------------------------
# Relay bridge configuration  (optional — mirrors telemetry to a relay server)
# Set RELAY_URL + RELAY_BRIDGE_TOKEN to enable.  Leave blank for standalone use.
# ---------------------------------------------------------------------------

RELAY_URL: str | None          = os.getenv("RELAY_URL")            # wss://relay.example.com
RELAY_BRIDGE_TOKEN: str | None = os.getenv("RELAY_BRIDGE_TOKEN")   # bridge-role JWT
RELAY_CHANNEL: str             = os.getenv("RELAY_CHANNEL", "default")
RELAY_DEVICE_NAME: str         = os.getenv("RELAY_DEVICE_NAME") or socket.gethostname()

# Probe / scan tunables
PROBE_TIMEOUT: float = 6.0    # heartbeat wait per candidate (probe)
SCAN_INTERVAL: float = 8.0    # seconds between scan cycles
STALE_TIMEOUT: float = 120.0  # remove vehicles silent for this long

# Flight-log storage directory
LOGS_DIR: pathlib.Path = pathlib.Path("logs")

# Candidate interfaces
UDP_CANDIDATES = [
    "udpin:0.0.0.0:14550",
    "udpin:0.0.0.0:14551",
    "udpin:0.0.0.0:18570",
]
TCP_CANDIDATES = [
    "tcp:127.0.0.1:5760",
    "tcp:127.0.0.1:5761",
]
SERIAL_BAUDS = [57600, 115200, 921600]
FC_VIDS = {0x26AC, 0x0483, 0x3162, 0x10C4, 0x0403, 0x1546, 0x1209}


def _is_serial(conn: str) -> bool:
    return not any(conn.lower().startswith(p) for p in ("udp", "tcp", "serial:", "auto"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Connection manager
# ---------------------------------------------------------------------------

class ConnectionManager:
    """Tracks active WebSocket connections and broadcasts messages."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._clients.add(ws)
        log.info("Client connected  — total: %d", len(self._clients))

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(ws)
        log.info("Client disconnected — total: %d", len(self._clients))

    async def broadcast(self, payload: str) -> None:
        if not self._clients:
            return
        dead: list[WebSocket] = []
        async with self._lock:
            snapshot = list(self._clients)
        for ws in snapshot:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._clients.discard(ws)

    @property
    def client_count(self) -> int:
        return len(self._clients)


# ---------------------------------------------------------------------------
# Vehicle Manager  (thread-safe — manages all links + vehicles)
# ---------------------------------------------------------------------------

class _Vehicle:
    """One autopilot identified by MAVLink sysid."""
    __slots__ = ("sysid", "parser", "link", "last_seen")
    def __init__(self, sysid: int, link: str):
        self.sysid     = sysid
        self.parser    = UAVParser()
        self.link      = link
        self.last_seen = _time.monotonic()


class _Link:
    """One pymavlink connection + its reader thread."""
    __slots__ = ("conn_str", "conn", "stop", "baud")
    def __init__(self, conn_str: str, conn, baud: int):
        self.conn_str = conn_str
        self.conn     = conn
        self.stop     = threading.Event()
        self.baud     = baud


class VehicleManager:
    """Central registry for MAVLink links and vehicles."""

    # GCS / non-vehicle heartbeat types to ignore
    _IGNORE_TYPES = {6, 18, 26, 27}   # GCS, ONBOARD_CONTROLLER, ADSB, GIMBAL

    def __init__(self):
        self._lock      = threading.Lock()
        self._vehicles:  dict[int, _Vehicle] = {}
        self._links:     dict[str, _Link]    = {}
        self._active:    int | None           = None
        self.scan_status: str                 = "Idle"
        # --- message listener queues (for download protocols) ---
        self._listeners: list[tuple[set, _queue.Queue]] = []
        self._lsn_lock  = threading.Lock()
        # --- ADS-B traffic (from ADSB_VEHICLE MAVLink messages) ---
        self._adsb_vehicles: dict[int, dict] = {}   # keyed by ICAO address
        self._adsb_lock = threading.Lock()

    # --- vehicle access --------------------------------------------------

    @property
    def active_sysid(self) -> int | None:
        with self._lock:
            if self._active not in self._vehicles and self._vehicles:
                self._active = next(iter(self._vehicles))
            return self._active if self._active in (self._vehicles or {}) else None

    @active_sysid.setter
    def active_sysid(self, sid: int | None):
        with self._lock:
            self._active = sid

    def vehicle_count(self) -> int:
        with self._lock:
            return len(self._vehicles)

    def link_count(self) -> int:
        with self._lock:
            return len(self._links)

    def has_link(self, conn_str: str) -> bool:
        with self._lock:
            return conn_str in self._links

    def all_vehicle_sysids(self) -> list[int]:
        with self._lock:
            return list(self._vehicles.keys())

    # --- message routing (called from reader threads) --------------------

    def on_message(self, msg, link_str: str) -> None:
        sysid = msg.get_srcSystem()
        if sysid == 0:
            return
        # Skip GCS / non-vehicle heartbeats
        if msg.get_type() == "HEARTBEAT" and msg.type in self._IGNORE_TYPES:
            return

        with self._lock:
            v = self._vehicles.get(sysid)
            if v is None:
                v = _Vehicle(sysid, link_str)
                self._vehicles[sysid] = v
                if self._active is None:
                    self._active = sysid
                log.info("Vehicle discovered: sysid=%d on %s", sysid, link_str)
            v.last_seen = _time.monotonic()
            v.link = link_str

        # Parser update outside lock (per-vehicle, no contention)
        v.parser.update(msg)

        # --- ADS-B traffic forwarding ---
        if msg.get_type() == "ADSB_VEHICLE":
            self._handle_adsb(msg)

        # --- route to any waiting listeners (download protocols) ---
        mtype = msg.get_type()
        with self._lsn_lock:
            for (types, q) in self._listeners:
                if mtype in types:
                    q.put(msg)

    # --- ADS-B handler ---------------------------------------------------

    def _handle_adsb(self, msg) -> None:
        """Parse an ADSB_VEHICLE message and store the contact."""
        try:
            icao = int(msg.ICAO_address)
            callsign = getattr(msg, 'callsign', '').rstrip('\x00').strip()
            lat = getattr(msg, 'lat', 0) / 1e7
            lon = getattr(msg, 'lon', 0) / 1e7
            alt_mm = getattr(msg, 'altitude', 0)
            alt_m = alt_mm / 1000.0
            heading_cdeg = getattr(msg, 'heading', 0)
            heading_deg = heading_cdeg / 100.0
            hor_vel = getattr(msg, 'hor_velocity', 0) / 100.0   # cm/s → m/s
            ver_vel = getattr(msg, 'ver_velocity', 0) / 100.0
            emitter = getattr(msg, 'emitter_type', 0)
            squawk = getattr(msg, 'squawk', 0)
            flags = getattr(msg, 'flags', 0)
            tslc = getattr(msg, 'tslc', 0)
            icao_hex = f"{icao:06X}"
            with self._adsb_lock:
                self._adsb_vehicles[icao] = {
                    "icao":         icao,
                    "icao_hex":     icao_hex,
                    "callsign":     callsign or icao_hex,
                    "lat":          lat,
                    "lon":          lon,
                    "alt_m":        round(alt_m, 1),
                    "heading_deg":  round(heading_deg, 1),
                    "hor_vel_ms":   round(hor_vel, 1),
                    "ver_vel_ms":   round(ver_vel, 1),
                    "emitter_type": emitter,
                    "squawk":       squawk,
                    "flags":        flags,
                    "tslc":         tslc,
                    "_seen":        _time.monotonic(),
                }
        except Exception as exc:
            log.debug("ADSB_VEHICLE parse error: %s", exc)

    def get_adsb_vehicles(self) -> dict[str, Any]:
        """Return current ADS-B contacts as a serialisable dict."""
        now = _time.monotonic()
        with self._adsb_lock:
            return {
                str(icao): {k: v for k, v in contact.items() if k != '_seen'}
                for icao, contact in self._adsb_vehicles.items()
                if now - contact.get('_seen', 0) < 60.0
            }

    # --- broadcast payload -----------------------------------------------

    def get_broadcast_payload(self) -> dict[str, Any]:
        """Full telemetry for ALL vehicles + summary metadata."""
        now = _time.monotonic()
        with self._lock:
            active_sid = self._active
            if active_sid not in self._vehicles and self._vehicles:
                active_sid = self._active = next(iter(self._vehicles))

            vehicles_summary: dict[str, Any] = {}
            vehicle_states: dict[str, Any] = {}
            for sid, v in self._vehicles.items():
                hb   = v.parser.state.get("heartbeat", {})
                pos  = v.parser.state.get("position", {})
                batt = v.parser.state.get("battery", {})
                gps  = v.parser.state.get("gps", {})
                vehicles_summary[str(sid)] = {
                    "sysid":    sid,
                    "type":     hb.get("vehicle_type_name", ""),
                    "mode":     hb.get("mode", ""),
                    "armed":    hb.get("armed", False),
                    "lat":      pos.get("lat_deg"),
                    "lon":      pos.get("lon_deg"),
                    "alt":      pos.get("alt_rel_m") or pos.get("alt_msl_m") or 0,
                    "heading":  pos.get("heading_deg") or 0,
                    "link":     v.link,
                    "age":      round(now - v.last_seen, 1),
                    "batt_pct": batt.get("remaining_pct"),
                    "batt_v":   batt.get("voltage_v"),
                    "gps_fix":  gps.get("fix_type_id", 0),
                    "gps_sats": gps.get("satellites_visible"),
                }
                # Full parser state for each vehicle (enables client-side selection)
                vehicle_states[str(sid)] = v.parser.get_state()

            active_state: dict[str, Any] = {}
            if active_sid and active_sid in self._vehicles:
                active_state = self._vehicles[active_sid].parser.get_state()

            n_links    = len(self._links)
            n_vehicles = len(self._vehicles)

        # Active vehicle state spread at top level (backward-compatible)
        payload = dict(active_state)
        payload["_link"]            = n_links > 0 and n_vehicles > 0
        payload["_vehicles"]        = vehicles_summary
        payload["_vehicle_states"]  = vehicle_states
        payload["_active"]          = active_sid
        payload["_scan"]            = self.scan_status
        payload["_vehicle_count"]   = n_vehicles
        payload["_auto"]            = AUTO_MODE
        payload["_adsb_vehicles"]   = self.get_adsb_vehicles()
        return payload

    # --- command routing --------------------------------------------------

    def wait_for_message(self, types: list[str], timeout: float = 5.0):
        """
        Block until a MAVLink message of one of the given types arrives.
        Uses the listener queue — safe to call from any thread since
        the reader thread routes messages here via on_message.
        """
        q: _queue.Queue = _queue.Queue()
        type_set = set(types)
        with self._lsn_lock:
            self._listeners.append((type_set, q))
        try:
            return q.get(timeout=timeout)
        except _queue.Empty:
            return None
        finally:
            with self._lsn_lock:
                self._listeners.remove((type_set, q))

    def get_active_conn(self) -> tuple[mavutil.mavfile | None, int]:
        """Return (connection, sysid) for the active vehicle."""
        with self._lock:
            sid = self._active
            if sid is None or sid not in self._vehicles:
                return None, 0
            v = self._vehicles[sid]
            link = self._links.get(v.link)
            return (link.conn if link else None), sid

    # --- link lifecycle ---------------------------------------------------

    def register_link(self, conn_str: str, conn, baud: int) -> threading.Event:
        link = _Link(conn_str, conn, baud)
        with self._lock:
            self._links[conn_str] = link
        log.info("Link opened: %s", conn_str)
        return link.stop

    def unregister_link(self, conn_str: str) -> None:
        with self._lock:
            link = self._links.pop(conn_str, None)
        if link:
            link.stop.set()
            try:
                link.conn.close()
            except Exception:
                pass
            log.info("Link closed: %s", conn_str)

    def close_all(self) -> None:
        with self._lock:
            links = list(self._links.values())
            self._links.clear()
            self._vehicles.clear()
            self._active = None
        for link in links:
            link.stop.set()
            try:
                link.conn.close()
            except Exception:
                pass

    def prune_stale(self, max_age: float) -> None:
        now = _time.monotonic()
        with self._lock:
            stale = [sid for sid, v in self._vehicles.items()
                     if now - v.last_seen > max_age]
            for sid in stale:
                log.info("Vehicle sysid=%d timed out (%.0fs)", sid, max_age)
                del self._vehicles[sid]
            if self._active not in self._vehicles:
                self._active = next(iter(self._vehicles), None)
        # Prune stale ADS-B contacts (60 s timeout)
        with self._adsb_lock:
            stale_adsb = [icao for icao, c in self._adsb_vehicles.items()
                          if now - c.get('_seen', 0) > 60.0]
            for icao in stale_adsb:
                del self._adsb_vehicles[icao]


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
            _send_command_long(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, [1])
            return {"result": "ok", "command": "arm"}

        elif endpoint == "/cmd/disarm":
            _send_command_long(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, [0])
            return {"result": "ok", "command": "disarm"}

        elif endpoint == "/cmd/rtl":
            _send_command_long(mavutil.mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH, [])
            return {"result": "ok", "command": "rtl"}

        elif endpoint == "/cmd/takeoff":
            alt = float(body.get("alt", 10.0))
            _send_command_long(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
                               [0, 0, 0, 0, 0, 0, alt])
            return {"result": "ok", "command": "takeoff", "alt": alt}

        elif endpoint == "/cmd/land":
            alt = float(body.get("alt", 0.0))
            _send_command_long(mavutil.mavlink.MAV_CMD_NAV_LAND,
                               [0, 0, 0, 0, 0, 0, alt])
            return {"result": "ok", "command": "land", "alt": alt}

        elif endpoint == "/cmd/loiter":
            t   = float(body.get("time", 10.0))
            alt = float(body.get("alt",  0.0))
            _send_command_long(mavutil.mavlink.MAV_CMD_NAV_LOITER_TIME,
                               [t, 0, 0, 0, 0, 0, alt])
            return {"result": "ok", "command": "loiter", "time": t, "alt": alt}

        elif endpoint == "/cmd/mission":
            # Mission upload is complex; skip relay for now
            return {"result": "error",
                    "error": "Mission upload via relay is not supported yet"}

        elif endpoint == "/cmd/guided_goto":
            conn, ts, tc = _conn_targets()
            if conn is None:
                raise RuntimeError("No active MAVLink connection")
            lat = float(body.get("lat", 0))
            lon = float(body.get("lon", 0))
            alt = float(body.get("alt", 10.0))
            with _cmd_lock:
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
            conn, ts, tc = _conn_targets()
            if conn is None:
                raise RuntimeError("No active MAVLink connection")
            mode = body.get("mode", "GUIDED")
            with _cmd_lock:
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
        # Typical: "No active MAVLink connection"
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

    # Assigned by the server after the hello/welcome handshake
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
                        await ws.send(json.dumps({"type": "telemetry",
                                                  "payload": payload}))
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
                            # Server confirmed our registration and assigned us a bridge_id
                            _assigned_bridge_id[0] = msg.get("bridge_id", "")
                            log.info("Relay welcome  bridge_id=%s  device=%s",
                                     _assigned_bridge_id[0][:8], msg.get("device_name"))

                        elif mtype == "command":
                            endpoint: str = msg.get("endpoint") or ""
                            body:     dict = msg.get("body") or {}
                            mid:      str  = msg.get("mid") or ""
                            log.info("Relay cmd: %s  mid=%s",
                                     endpoint, mid[:8] if mid else "?")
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
# Global shared objects
# ---------------------------------------------------------------------------

ws_manager = ConnectionManager()
vm         = VehicleManager()
_cmd_lock  = threading.Lock()

_app_loop: asyncio.AbstractEventLoop | None = None
_link_tasks: dict[str, asyncio.Task]  = {}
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
                # Skip tty.* if we already queued the matching cu.*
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
    # to avoid the internal "Connection refused sleeping" spam.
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

    def _on_msg(msg, _cs=conn_str):
        vm.on_message(msg, _cs)

    try:
        # silence_timeout=60 — tolerate brief gaps without killing the link
        await _app_loop.run_in_executor(
            None, mavlink_reader, conn, _on_msg, stop, 60.0,
        )
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        log.warning("Link reader error (%s): %s", conn_str, exc)
    finally:
        vm.unregister_link(conn_str)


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

        def _on_msg(msg, _dev=dev):
            vm.on_message(msg, _dev)

        try:
            # silence_timeout=60 — tolerate brief gaps without killing the link
            await _app_loop.run_in_executor(
                None, mavlink_reader, conn, _on_msg, stop, 60.0,
            )
        finally:
            vm.unregister_link(dev)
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
# Lifespan — startup / shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _app_loop
    _app_loop = asyncio.get_running_loop()

    # Ensure the logs directory exists on every startup
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log.info("Flight logs directory: %s", LOGS_DIR.resolve())

    # TODO: auto-tlog on connection — wire into VehicleManager to open
    #   logs/flight_YYYYMMDD_HHMMSS.tlog and stream raw MAVLink bytes as
    #   each link is established.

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
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
async def index():
    return FileResponse("static/index.html")


@app.get("/health")
async def health():
    return {
        "status":        "ok",
        "clients":       ws_manager.client_count,
        "auto_mode":     AUTO_MODE,
        "vehicles":      vm.vehicle_count(),
        "links":         vm.link_count(),
        "active_sysid":  vm.active_sysid,
        "scan_status":   vm.scan_status,
    }


# ---------------------------------------------------------------------------
# Connection management endpoints
# ---------------------------------------------------------------------------

class ConnectRequest(BaseModel):
    connection: str
    baud: int = 57600


@app.post("/connect")
async def post_connect(req: ConnectRequest):
    """Open a new connection. Pass connection='auto' to switch to auto-scan."""
    global AUTO_MODE, FIXED_CONNECTION
    conn_str = req.connection.strip()
    if conn_str.lower() == "auto":
        AUTO_MODE        = True
        FIXED_CONNECTION = None
        vm.scan_status   = "Auto-scan requested…"
        log.info("MAVLink: switching to AUTO mode")
    else:
        AUTO_MODE        = False
        FIXED_CONNECTION = conn_str
        vm.scan_status   = f"Connecting to {conn_str}…"
        log.info("MAVLink: manual connect to %s", conn_str)
    _reconnect_event.set()
    return {"result": "ok", "connection": conn_str, "auto": AUTO_MODE}


@app.get("/vehicles")
async def get_vehicles():
    """Return all tracked vehicles with summary info."""
    payload = vm.get_broadcast_payload()
    return {
        "active": payload.get("_active"),
        "vehicles": payload.get("_vehicles", {}),
    }


@app.post("/vehicles/{sysid}/select")
async def select_vehicle(sysid: int):
    """Select a vehicle as the active one for commands and telemetry."""
    if sysid not in vm.all_vehicle_sysids():
        return {"result": "error", "error": f"Vehicle sysid={sysid} not found"}
    vm.active_sysid = sysid
    return {"result": "ok", "active": sysid}


@app.get("/connection/scan")
async def get_scan_candidates():
    serial_devs = await _app_loop.run_in_executor(None, _get_serial_candidates)
    return {
        "udp":    UDP_CANDIDATES,
        "tcp":    TCP_CANDIDATES,
        "serial": serial_devs,
    }


@app.get("/state")
async def get_state():
    """Return the latest telemetry snapshot as JSON (for polling clients)."""
    return vm.get_broadcast_payload()


# ---------------------------------------------------------------------------
# Command helpers + endpoints
# ---------------------------------------------------------------------------

def _conn_targets(sysid: int = 0):
    """Return (connection, target_system, target_component) for commands."""
    conn, sid = vm.get_active_conn()
    if conn is None:
        return None, 0, 0
    return conn, sysid or sid, 1


def _send_command_long(command: int, params: list[float], sysid: int = 0) -> None:
    """Send a MAV_CMD (command_long) to the active (or specified) vehicle."""
    conn, ts, tc = _conn_targets(sysid)
    if conn is None:
        raise RuntimeError("No active MAVLink connection")
    p = list(params) + [0.0] * (7 - len(params))
    with _cmd_lock:
        conn.mav.command_long_send(
            int(ts), int(tc), int(command), 0,
            float(p[0]), float(p[1]), float(p[2]),
            float(p[3]), float(p[4]), float(p[5]), float(p[6]),
        )


@app.post("/cmd/arm")
async def cmd_arm():
    try:
        _send_command_long(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, [1])
        return {"result": "ok", "command": "arm"}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@app.post("/cmd/disarm")
async def cmd_disarm():
    try:
        _send_command_long(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, [0])
        return {"result": "ok", "command": "disarm"}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@app.post("/cmd/takeoff")
async def cmd_takeoff(payload: dict | None = None):
    """Takeoff — JSON: {"alt": 10.0} (alt in meters, optional)."""
    try:
        alt = float((payload or {}).get("alt", 10.0))
        # param7 = altitude for MAV_CMD_NAV_TAKEOFF
        _send_command_long(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, [0, 0, 0, 0, 0, 0, alt])
        return {"result": "ok", "command": "takeoff", "alt": alt}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@app.post("/cmd/land")
async def cmd_land(payload: dict | None = None):
    """Land — optional JSON: {"alt": 0.0} (target altitude)."""
    try:
        alt = float((payload or {}).get("alt", 0.0))
        _send_command_long(mavutil.mavlink.MAV_CMD_NAV_LAND, [0, 0, 0, 0, 0, 0, alt])
        return {"result": "ok", "command": "land", "alt": alt}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@app.post("/cmd/rtl")
async def cmd_rtl():
    try:
        _send_command_long(mavutil.mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH, [])
        return {"result": "ok", "command": "rtl"}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@app.post("/cmd/loiter")
async def cmd_loiter(payload: dict | None = None):
    """Loiter — JSON: {"time": seconds, "alt": meters} (time optional)."""
    try:
        params = payload or {}
        t = float(params.get("time", 10.0))
        alt = float(params.get("alt", 0.0))
        # MAV_CMD_NAV_LOITER_TIME: param1 = time (s), param7 = altitude
        _send_command_long(mavutil.mavlink.MAV_CMD_NAV_LOITER_TIME, [t, 0, 0, 0, 0, 0, alt])
        return {"result": "ok", "command": "loiter", "time": t, "alt": alt}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


def _upload_mission_blocking(conn, ts: int, tc: int, waypoints: list[dict]) -> dict:
    """
    Upload a mission using the MAVLink mission protocol.
    Uses vm.wait_for_message() so the reader thread routes messages to us
    without concurrent recv_match conflicts.
    """
    count = len(waypoints)
    frame  = mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT
    wp_cmd = mavutil.mavlink.MAV_CMD_NAV_WAYPOINT
    TIMEOUT = 5.0

    # 1. Clear
    with _cmd_lock:
        conn.mav.mission_clear_all_send(int(ts), int(tc))
    vm.wait_for_message(["MISSION_ACK"], 2.0)   # ignore timeout — some FCs skip this ACK

    # 2. Send count
    with _cmd_lock:
        conn.mav.mission_count_send(int(ts), int(tc), count)

    # 3. Respond to each MISSION_REQUEST_INT
    sent = set()
    deadline = _time.monotonic() + TIMEOUT * count + TIMEOUT
    while len(sent) < count:
        if _time.monotonic() > deadline:
            return {"result": "error",
                    "error": f"Timed out waiting for MISSION_REQUEST (sent {len(sent)}/{count})"}
        msg = vm.wait_for_message(
            ["MISSION_REQUEST_INT", "MISSION_REQUEST", "MISSION_ACK"], TIMEOUT)
        if msg is None:
            return {"result": "error",
                    "error": f"No response from autopilot (sent {len(sent)}/{count})"}

        mtype = msg.get_type()
        if mtype in ("MISSION_REQUEST_INT", "MISSION_REQUEST"):
            seq = msg.seq
            if seq < 0 or seq >= count:
                return {"result": "error", "error": f"Unexpected WP seq {seq}"}
            wp  = waypoints[seq]
            lat = int(round(float(wp["lat"]) * 1e7))
            lon = int(round(float(wp["lon"]) * 1e7))
            alt = float(wp.get("alt", 10.0))
            with _cmd_lock:
                conn.mav.mission_item_int_send(
                    int(ts), int(tc), seq, frame, int(wp_cmd), 0, 1,
                    0, 0, 0, 0, lat, lon, alt,
                )
            sent.add(seq)

        elif mtype == "MISSION_ACK":
            result_code = msg.type
            if result_code == 0:
                return {"result": "ok", "mission_count": count}
            return {"result": "error", "error": f"MISSION_ACK error code {result_code}"}

    # 4. Wait for final ACK
    ack = vm.wait_for_message(["MISSION_ACK"], TIMEOUT)
    if ack and ack.type == 0:
        return {"result": "ok", "mission_count": count}
    code = ack.type if ack else "timeout"
    return {"result": "error", "error": f"Final MISSION_ACK: {code}"}


@app.post("/cmd/mission")
async def cmd_mission(payload: dict):
    """Upload a simple mission: JSON {"waypoints": [{"lat":..,"lon":..,"alt":..}, ...]}"""
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        wpts = payload.get("waypoints")
        if not isinstance(wpts, list) or not wpts:
            raise ValueError("payload must include non-empty 'waypoints' list")
        result = await _app_loop.run_in_executor(
            None, _upload_mission_blocking, conn, ts, tc, wpts,
        )
        return result
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


# ---------------------------------------------------------------------------
# Phase 4 — Swarm mission sender
# ---------------------------------------------------------------------------

@app.post("/swarm/mission")
async def swarm_mission(payload: dict):
    """
    Upload (possibly different) missions to multiple vehicles simultaneously.

    Body: {"missions": [{"sysid": 1, "waypoints": [...]}, {"sysid": 2, "waypoints": [...]}, ...]}

    Each vehicle's upload runs concurrently in the thread pool.
    Returns per-vehicle results: {"results": {"1": {...}, "2": {...}}}
    """
    missions = payload.get("missions")
    if not isinstance(missions, list) or not missions:
        return {"result": "error", "error": "Payload must include non-empty 'missions' list"}

    async def _upload_one(sysid: int, wpts: list) -> dict:
        try:
            if sysid not in vm.all_vehicle_sysids():
                return {"result": "error", "error": f"sysid={sysid} not connected"}
            with vm._lock:
                v = vm._vehicles.get(sysid)
                link = vm._links.get(v.link) if v else None
            if link is None:
                return {"result": "error", "error": f"No link for sysid={sysid}"}
            conn = link.conn
            # Use sysid as target_system for this vehicle
            return await _app_loop.run_in_executor(
                None, _upload_mission_blocking, conn, sysid, 1, wpts,
            )
        except Exception as exc:
            return {"result": "error", "error": str(exc)}

    import asyncio as _asyncio
    tasks = [
        _upload_one(int(m.get("sysid", 0)), m.get("waypoints", []))
        for m in missions
        if m.get("sysid") and m.get("waypoints")
    ]
    results_list = await _asyncio.gather(*tasks)

    results: dict[str, Any] = {}
    for m, res in zip(missions, results_list):
        results[str(m.get("sysid", "?"))] = res

    overall = "ok" if all(r.get("result") == "ok" for r in results.values()) else "partial"
    return {"result": overall, "results": results}


# ---------------------------------------------------------------------------
# Phase 1 — Guided goto, set_mode, mission/fence/rally helpers
# ---------------------------------------------------------------------------

@app.post("/cmd/guided_goto")
async def cmd_guided_goto(payload: dict):
    """Send vehicle to a GPS coordinate using SET_POSITION_TARGET_GLOBAL_INT."""
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        lat = float(payload.get("lat", 0))
        lon = float(payload.get("lon", 0))
        alt = float(payload.get("alt", 10.0))
        def _send():
            with _cmd_lock:
                conn.mav.set_position_target_global_int_send(
                    0,
                    int(ts), int(tc),
                    mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                    0b0000111111111000,  # type_mask: position only
                    int(lat * 1e7),
                    int(lon * 1e7),
                    alt,
                    0, 0, 0,    # velocity
                    0, 0, 0,    # acceleration
                    0, 0        # yaw, yaw_rate
                )
        await _app_loop.run_in_executor(None, _send)
        return {"result": "ok", "command": "guided_goto", "lat": lat, "lon": lon, "alt": alt}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@app.post("/cmd/set_mode")
async def cmd_set_mode(payload: dict):
    """Change the vehicle flight mode by name or number."""
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        mode = payload.get("mode", "GUIDED")
        def _send():
            with _cmd_lock:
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
        await _app_loop.run_in_executor(None, _send)
        return {"result": "ok", "command": "set_mode", "mode": mode}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


# — RC override (joystick / gamepad) ----------------------------------------

class RcOverrideBody(BaseModel):
    channels: list[int]   # 8 PWM values (1000-2000); 0 = ignore that channel


@app.post("/cmd/rc_override")
async def cmd_rc_override(body: RcOverrideBody):
    """
    Send RC channel overrides from a gamepad or external controller.

    Body: {"channels": [ch1, ch2, ch3, ch4, ch5, ch6, ch7, ch8]}
    Each value is a PWM integer in [1000, 2000].  Send 0 to ignore a channel.
    """
    def _send():
        conn, ts, tc = _conn_targets()
        if conn is None:
            return {"result": "error", "error": "No active MAVLink connection"}
        # Pad / truncate to exactly 8 channels; clamp each to [0, 2000]
        raw  = list(body.channels) + [0] * 8
        chs  = [max(0, min(2000, int(v))) for v in raw[:8]]
        with _cmd_lock:
            conn.mav.rc_channels_override_send(
                int(ts), int(tc),
                chs[0], chs[1], chs[2], chs[3],
                chs[4], chs[5], chs[6], chs[7],
            )
        return {"result": "ok"}

    try:
        return await _app_loop.run_in_executor(None, _send)
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


# — Mission download --------------------------------------------------------

def _download_mission_blocking(ts: int, tc: int) -> dict:
    """
    Download mission from the active vehicle.
    Uses vm.wait_for_message() so the reader thread routes messages to us
    instead of concurrent recv_match calls on the same socket.
    """
    TIMEOUT = 5.0
    conn, _, _ = _conn_targets()
    if conn is None:
        return {"result": "error", "error": "No active MAVLink connection"}
    with _cmd_lock:
        conn.mav.mission_request_list_send(int(ts), int(tc))
    count_msg = vm.wait_for_message(["MISSION_COUNT"], TIMEOUT)
    if count_msg is None:
        return {"result": "error", "error": "No MISSION_COUNT from vehicle (timeout)"}
    count = count_msg.count
    if count == 0:
        return {"result": "ok", "waypoints": [], "count": 0}
    waypoints = []
    for seq in range(count):
        conn2, _, _ = _conn_targets()
        if conn2 is None:
            return {"result": "error", "error": "Connection lost during download"}
        with _cmd_lock:
            conn2.mav.mission_request_int_send(int(ts), int(tc), seq)
        item = vm.wait_for_message(["MISSION_ITEM_INT", "MISSION_ITEM"], TIMEOUT)
        if item is None:
            return {"result": "error", "error": f"No MISSION_ITEM for seq={seq}"}
        lat = (item.x / 1e7) if hasattr(item, 'x') else 0.0
        lon = (item.y / 1e7) if hasattr(item, 'y') else 0.0
        waypoints.append({
            "seq": item.seq,
            "lat": lat,
            "lon": lon,
            "alt": item.z,
            "command": item.command,
            "frame": item.frame,
            "param1": item.param1,
            "param2": item.param2,
            "param3": item.param3,
            "param4": item.param4,
            "current": item.current,
            "autocontinue": item.autocontinue,
        })
    return {"result": "ok", "waypoints": waypoints, "count": count}


@app.get("/mission/download")
async def mission_download():
    """Download the current mission from the vehicle and return it as JSON."""
    try:
        _, ts, tc = _conn_targets()
        if ts == 0:
            raise RuntimeError("No active MAVLink connection")
        result = await _app_loop.run_in_executor(
            None, _download_mission_blocking, ts, tc
        )
        return result
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


# — Fence upload / download -------------------------------------------------

@app.post("/fence/upload")
async def fence_upload(payload: dict):
    """Upload a geofence (inclusion or exclusion polygon)."""
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        points = payload.get("fence", [])
        fence_type = payload.get("type", "inclusion")
        if not points:
            return {"result": "error", "error": "No fence points provided"}
        fence_cmd = (
            mavutil.mavlink.MAV_CMD_NAV_FENCE_POLYGON_VERTEX_INCLUSION
            if fence_type == "inclusion"
            else mavutil.mavlink.MAV_CMD_NAV_FENCE_POLYGON_VERTEX_EXCLUSION
        )
        count = len(points)
        TIMEOUT = 5.0
        def _send():
            with _cmd_lock:
                conn.mav.command_long_send(
                    int(ts), int(tc),
                    mavutil.mavlink.MAV_CMD_DO_FENCE_ENABLE, 0,
                    0, 0, 0, 0, 0, 0, 0
                )
                conn.mav.mission_clear_all_send(
                    int(ts), int(tc),
                    mavutil.mavlink.MAV_MISSION_TYPE_FENCE
                )
            _time.sleep(0.3)
            with _cmd_lock:
                conn.mav.mission_count_send(
                    int(ts), int(tc), count,
                    mavutil.mavlink.MAV_MISSION_TYPE_FENCE
                )
            for i, pt in enumerate(points):
                req = vm.wait_for_message(
                    ["MISSION_REQUEST_INT", "MISSION_REQUEST"], TIMEOUT)
                if req is None:
                    return {"result": "error", "error": f"No request for fence item {i}"}
                with _cmd_lock:
                    conn.mav.mission_item_int_send(
                        int(ts), int(tc), i,
                        mavutil.mavlink.MAV_FRAME_GLOBAL,
                        fence_cmd, 0, 1,
                        count, 0, 0, 0,
                        int(float(pt["lat"]) * 1e7),
                        int(float(pt["lon"]) * 1e7),
                        0.0,
                        mavutil.mavlink.MAV_MISSION_TYPE_FENCE
                    )
            ack = vm.wait_for_message(["MISSION_ACK"], TIMEOUT)
            if ack and ack.type == 0:
                with _cmd_lock:
                    conn.mav.command_long_send(
                        int(ts), int(tc),
                        mavutil.mavlink.MAV_CMD_DO_FENCE_ENABLE, 0,
                        1, 0, 0, 0, 0, 0, 0
                    )
                return {"result": "ok", "fence_points": count}
            return {"result": "error",
                    "error": f"Fence MISSION_ACK: {ack.type if ack else 'timeout'}"}
        result = await _app_loop.run_in_executor(None, _send)
        return result if isinstance(result, dict) else {"result": "ok", "fence_points": count}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@app.get("/fence/download")
async def fence_download():
    """Download the current geofence from the vehicle."""
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        TIMEOUT = 5.0
        def _recv():
            c, _, _ = _conn_targets()
            if c is None:
                return {"result": "ok", "fence": []}
            with _cmd_lock:
                c.mav.mission_request_list_send(
                    int(ts), int(tc),
                    mavutil.mavlink.MAV_MISSION_TYPE_FENCE
                )
            count_msg = vm.wait_for_message(["MISSION_COUNT"], TIMEOUT)
            if count_msg is None:
                return {"result": "ok", "fence": [], "count": 0}
            count = count_msg.count
            fence = []
            for seq in range(count):
                c2, _, _ = _conn_targets()
                if c2 is None:
                    break
                with _cmd_lock:
                    c2.mav.mission_request_int_send(
                        int(ts), int(tc), seq,
                        mavutil.mavlink.MAV_MISSION_TYPE_FENCE
                    )
                item = vm.wait_for_message(["MISSION_ITEM_INT"], TIMEOUT)
                if item:
                    fence.append({
                        "lat": item.x / 1e7,
                        "lon": item.y / 1e7,
                        "command": item.command,
                        "seq": item.seq,
                    })
            return {"result": "ok", "fence": fence, "count": len(fence)}
        return await _app_loop.run_in_executor(None, _recv)
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


# — Rally upload / download -------------------------------------------------

@app.post("/rally/upload")
async def rally_upload(payload: dict):
    """Upload rally points to the vehicle."""
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        points = payload.get("points", [])
        if not points:
            return {"result": "error", "error": "No rally points provided"}
        TIMEOUT = 5.0
        count = len(points)
        def _send():
            with _cmd_lock:
                conn.mav.mission_clear_all_send(
                    int(ts), int(tc),
                    mavutil.mavlink.MAV_MISSION_TYPE_RALLY
                )
            _time.sleep(0.3)
            with _cmd_lock:
                conn.mav.mission_count_send(
                    int(ts), int(tc), count,
                    mavutil.mavlink.MAV_MISSION_TYPE_RALLY
                )
            for i, pt in enumerate(points):
                req = vm.wait_for_message(
                    ["MISSION_REQUEST_INT", "MISSION_REQUEST"], TIMEOUT)
                if req is None:
                    return {"result": "error", "error": f"No request for rally point {i}"}
                with _cmd_lock:
                    conn.mav.mission_item_int_send(
                        int(ts), int(tc), i,
                        mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                        mavutil.mavlink.MAV_CMD_NAV_RALLY_POINT, 0, 1,
                        0, 0, 0, 0,
                        int(float(pt["lat"]) * 1e7),
                        int(float(pt["lon"]) * 1e7),
                        float(pt.get("alt", 50.0)),
                        mavutil.mavlink.MAV_MISSION_TYPE_RALLY
                    )
            ack = vm.wait_for_message(["MISSION_ACK"], TIMEOUT)
            if ack and ack.type == 0:
                return {"result": "ok", "rally_points": count}
            return {"result": "error",
                    "error": f"Rally MISSION_ACK: {ack.type if ack else 'timeout'}"}
        result = await _app_loop.run_in_executor(None, _send)
        return result if isinstance(result, dict) else {"result": "ok", "rally_points": count}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@app.get("/params")
async def get_params():
    """Fetch all parameters from the active vehicle via PARAM_REQUEST_LIST."""
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            return {"result": "error", "error": "No active MAVLink connection"}

        TIMEOUT = 15.0   # generous — large param sets can take several seconds

        def _fetch():
            c, _ts, _tc = _conn_targets()
            if c is None:
                return {"result": "error", "error": "No active MAVLink connection"}
            # Request all params
            with _cmd_lock:
                c.mav.param_request_list_send(int(_ts), int(_tc))

            params: dict[str, dict] = {}
            expected_count: int | None = None
            deadline = _time.monotonic() + TIMEOUT

            while _time.monotonic() < deadline:
                msg = vm.wait_for_message(["PARAM_VALUE"], timeout=2.0)
                if msg is None:
                    if params:
                        break    # got some params — vehicle may have finished
                    continue
                name  = msg.param_id.rstrip('\x00')
                value = float(msg.param_value)
                ptype = int(msg.param_type)
                if expected_count is None:
                    expected_count = msg.param_count
                params[name] = {
                    "name":  name,
                    "value": value,
                    "type":  ptype,
                    "index": msg.param_index,
                }
                if expected_count and len(params) >= expected_count:
                    break

            result_list = sorted(params.values(), key=lambda p: p["name"])
            return {"result": "ok", "params": result_list, "count": len(result_list)}

        return await _app_loop.run_in_executor(None, _fetch)
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


class SetParamBody(BaseModel):
    name:  str
    value: float


@app.post("/cmd/set_param")
async def cmd_set_param(body: SetParamBody):
    """Set a single vehicle parameter.  JSON: {"name": "PARAM_NAME", "value": 1.0}"""
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            return {"result": "error", "error": "No active MAVLink connection"}

        def _send():
            from pymavlink import mavutil as _mu
            c, _ts, _tc = _conn_targets()
            if c is None:
                return {"result": "error", "error": "No active MAVLink connection"}
            name_bytes = body.name.encode("utf-8")[:16].ljust(16, b'\x00')
            with _cmd_lock:
                c.mav.param_set_send(
                    int(_ts), int(_tc),
                    name_bytes,
                    float(body.value),
                    _mu.mavlink.MAV_PARAM_TYPE_REAL32,
                )
            # Wait for confirmation
            ack = vm.wait_for_message(["PARAM_VALUE"], timeout=3.0)
            if ack:
                ack_name = ack.param_id.rstrip('\x00')
                return {
                    "result": "ok",
                    "name":  ack_name,
                    "value": float(ack.param_value),
                }
            return {"result": "ok", "name": body.name, "value": body.value}

        return await _app_loop.run_in_executor(None, _send)
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


class CalibrateBody(BaseModel):
    type: str   # "accel" | "compass" | "rc" | "esc"


@app.post("/cmd/calibrate")
async def cmd_calibrate(body: CalibrateBody):
    """
    Start a preflight calibration sequence.
    Send MAV_CMD_PREFLIGHT_CALIBRATION and push progress via STATUSTEXT WebSocket.
    type: "accel" | "compass" | "rc" | "esc"
    """
    try:
        cal_type = body.type.lower()
        # param order: gyro, mag, baro, rc, accel, compass/motor_offset, airspeed
        param_map = {
            "gyro":    [1, 0, 0, 0, 0, 0, 0],
            "accel":   [0, 0, 0, 0, 1, 0, 0],
            "compass": [0, 1, 0, 0, 0, 0, 0],
            "rc":      [0, 0, 0, 1, 0, 0, 0],
            "esc":     [0, 0, 0, 0, 0, 0, 0],   # ESC cal triggered via PARAM write (ESCCAL)
            "baro":    [0, 0, 1, 0, 0, 0, 0],
            "airspeed":[0, 0, 0, 0, 0, 0, 1],
        }
        if cal_type not in param_map:
            return {"result": "error",
                    "error": f"Unknown calibration type '{cal_type}'. "
                             f"Valid: {list(param_map.keys())}"}

        params = param_map[cal_type]
        _send_command_long(
            mavutil.mavlink.MAV_CMD_PREFLIGHT_CALIBRATION,
            params
        )
        return {"result": "ok", "calibration": cal_type,
                "note": "Watch STATUSTEXT messages on WebSocket for progress."}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@app.get("/rally/download")
async def rally_download():
    """Download rally points from the vehicle."""
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        TIMEOUT = 5.0
        def _recv():
            c, _, _ = _conn_targets()
            if c is None:
                return {"result": "ok", "points": []}
            with _cmd_lock:
                c.mav.mission_request_list_send(
                    int(ts), int(tc),
                    mavutil.mavlink.MAV_MISSION_TYPE_RALLY
                )
            count_msg = vm.wait_for_message(["MISSION_COUNT"], TIMEOUT)
            if count_msg is None:
                return {"result": "ok", "points": [], "count": 0}
            count = count_msg.count
            pts = []
            for seq in range(count):
                c2, _, _ = _conn_targets()
                if c2 is None:
                    break
                with _cmd_lock:
                    c2.mav.mission_request_int_send(
                        int(ts), int(tc), seq,
                        mavutil.mavlink.MAV_MISSION_TYPE_RALLY
                    )
                item = vm.wait_for_message(["MISSION_ITEM_INT"], TIMEOUT)
                if item:
                    pts.append({
                        "lat": item.x / 1e7,
                        "lon": item.y / 1e7,
                        "alt": item.z,
                        "seq": item.seq,
                    })
            return {"result": "ok", "points": pts, "count": len(pts)}
        return await _app_loop.run_in_executor(None, _recv)
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


# ---------------------------------------------------------------------------
# Video feed endpoints
# ---------------------------------------------------------------------------

# Module-level mutable config so POST /video/config can update it at runtime.
_video_config: dict[str, str] = {
    "url": os.getenv("VIDEO_URL", ""),
}


class VideoConfigBody(BaseModel):
    url: str


@app.get("/video/config", tags=["video"])
async def video_get_config():
    """Return the current MJPEG source URL."""
    return {"url": _video_config["url"]}


@app.post("/video/config", tags=["video"])
async def video_set_config(body: VideoConfigBody):
    """Update the MJPEG source URL in memory."""
    _video_config["url"] = body.url.strip()
    return {"result": "ok", "url": _video_config["url"]}


@app.get("/video/feed", tags=["video"])
async def video_feed():
    """
    Proxy an MJPEG stream from the configured VIDEO_URL.

    Returns a StreamingResponse with media_type
    'multipart/x-mixed-replace; boundary=frame'.
    If the URL is not configured or the upstream connection fails,
    returns a 503 JSON error instead of a broken stream.
    """
    src_url = _video_config["url"]

    if not src_url:
        return JSONResponse(
            status_code=503,
            content={"detail": "No video source configured. POST /video/config first."},
        )

    if _httpx is None:
        return JSONResponse(
            status_code=503,
            content={"detail": "httpx is not installed; cannot proxy video stream."},
        )

    async def _mjpeg_generator():
        try:
            async with _httpx.AsyncClient(timeout=None) as client:
                async with client.stream("GET", src_url) as response:
                    async for chunk in response.aiter_bytes(4096):
                        yield chunk
        except _httpx.RequestError as exc:
            log.warning("[video] upstream stream error: %s", exc)
            # Yield nothing further — browser will see the stream end.
        except Exception as exc:  # pragma: no cover
            log.error("[video] unexpected error: %s", exc)

    return StreamingResponse(
        _mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


# ---------------------------------------------------------------------------
# Flight-log endpoints
# ---------------------------------------------------------------------------

def _safe_log_path(name: str) -> pathlib.Path | None:
    """Return an absolute path inside LOGS_DIR, or None if traversal detected."""
    # Reject names that contain path separators or are clearly malicious
    if any(c in name for c in ("/", "\\", "\0")) or name.startswith("."):
        return None
    candidate = (LOGS_DIR / name).resolve()
    try:
        candidate.relative_to(LOGS_DIR.resolve())
    except ValueError:
        return None
    return candidate


@app.get("/logs")
async def list_logs():
    """List all files in the logs/ directory sorted by modification time (newest first)."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    entries = []
    for f in LOGS_DIR.iterdir():
        if not f.is_file():
            continue
        stat = f.stat()
        size = stat.st_size
        if size < 1024:
            size_human = f"{size} B"
        elif size < 1024 * 1024:
            size_human = f"{size / 1024:.1f} KB"
        elif size < 1024 * 1024 * 1024:
            size_human = f"{size / (1024 * 1024):.2f} MB"
        else:
            size_human = f"{size / (1024 * 1024 * 1024):.2f} GB"
        entries.append({
            "name":        f.name,
            "size_bytes":  size,
            "modified":    stat.st_mtime,
            "size_human":  size_human,
        })
    entries.sort(key=lambda e: e["modified"], reverse=True)
    return {"logs": entries}


@app.get("/logs/{name}")
async def download_log(name: str):
    """Download a log file as an attachment. Rejects path-traversal attempts."""
    path = _safe_log_path(name)
    if path is None:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Log file not found")
    return FileResponse(
        path=str(path),
        filename=name,
        media_type="application/octet-stream",
    )


@app.delete("/logs/{name}")
async def delete_log(name: str):
    """Delete a log file. Rejects path-traversal attempts."""
    path = _safe_log_path(name)
    if path is None:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Log file not found")
    try:
        path.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    log.info("Deleted log file: %s", name)
    return {"result": "ok", "deleted": name}


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws/telemetry")
async def telemetry_ws(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        # Keep the connection alive; the broadcast loop pushes data to clients.
        # We still drain incoming frames so the browser doesn't see errors.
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
