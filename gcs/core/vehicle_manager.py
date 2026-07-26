"""
Vehicle Manager for managing MAVLink links and vehicles.
"""

from __future__ import annotations

import logging
import os
import pathlib
import threading
import time as _time
import queue as _queue
from typing import Any

try:
    from serial.tools import list_ports as _serial_list_ports
except ImportError:
    _serial_list_ports = None

from chatgen import UAVParser, create_connection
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
        self.log = logging.getLogger(__name__)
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
                self.log.info("Vehicle discovered: sysid=%d on %s", sysid, link_str)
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
            self.log.debug("ADSB_VEHICLE parse error: %s", exc)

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

    def get_conn_for_sysid(self, sysid: int) -> mavutil.mavfile | None:
        """Return MAVLink connection for the given sysid, or None if not found."""
        with self._lock:
            v = self._vehicles.get(sysid)
            if v is None:
                return None
            link = self._links.get(v.link)
            return link.conn if link else None

    # --- link lifecycle ---------------------------------------------------

    def register_link(self, conn_str: str, conn, baud: int) -> threading.Event:
        link = _Link(conn_str, conn, baud)
        with self._lock:
            self._links[conn_str] = link
        self.log.info("Link opened: %s", conn_str)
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
            self.log.info("Link closed: %s", conn_str)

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
                self.log.info("Vehicle sysid=%d timed out (%.0fs)", sid, max_age)
                del self._vehicles[sid]
            if self._active not in self._vehicles:
                self._active = next(iter(self._vehicles), None)
        # Prune stale ADS-B contacts (60 s timeout)
        with self._adsb_lock:
            stale_adsb = [icao for icao, c in self._adsb_vehicles.items()
                          if now - c.get('_seen', 0) > 60.0]
            for icao in stale_adsb:
                del self._adsb_vehicles[icao]