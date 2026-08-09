"""
UAV MAVLink telemetry parser.

Maintains a single state document that is updated in-place as messages
arrive, so callers always get the latest snapshot.

Unit conversions and enum lookups are delegated to pymavlink helpers
(mavextra, mavutil.mavlink.enums, mavutil.AP_MAV_TYPE_MODE_MAP) rather
than being hand-coded.
"""

from __future__ import annotations

import logging
import math
import os
import time
from typing import Any

from pymavlink import mavextra, mavutil

# Module-level logger
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# MAVLink sentinel constants  (not always present in pymavlink builds)
# ---------------------------------------------------------------------------

UINT16_MAX = getattr(mavutil.mavlink, "UINT16_MAX", 65535)
UINT8_MAX  = getattr(mavutil.mavlink, "UINT8_MAX", 255)

# ---------------------------------------------------------------------------
# HOME position for VPS coordinate conversion
# Defaults to (0, 0) to avoid silently plotting in San Francisco.
# Set HOME_LAT and HOME_LON environment variables to your actual home position.
# ---------------------------------------------------------------------------
_HOME_LAT: float = float(os.environ.get("HOME_LAT", "0.0"))
_HOME_LON: float = float(os.environ.get("HOME_LON", "0.0"))

# ---------------------------------------------------------------------------
# Enum look-up helpers  (strip verbose prefixes for cleaner output)
# ---------------------------------------------------------------------------

_MAV_TYPE_ENUM      = mavutil.mavlink.enums["MAV_TYPE"]
_MAV_AUTOPILOT_ENUM = mavutil.mavlink.enums["MAV_AUTOPILOT"]
_MAV_STATE_ENUM     = mavutil.mavlink.enums["MAV_STATE"]
_GPS_FIX_ENUM       = mavutil.mavlink.enums["GPS_FIX_TYPE"]
_SEVERITY_ENUM      = mavutil.mavlink.enums["MAV_SEVERITY"]


def _enum_name(enum_dict: dict, value: int, prefix: str = "") -> str:
    """Return sanitised enum name, stripping a common prefix if present."""
    entry = enum_dict.get(value)
    if entry is None:
        return f"UNKNOWN({value})"
    name: str = entry.name
    if prefix and name.startswith(prefix):
        name = name[len(prefix):]
    return name


def _gps_fix_name(fix_id: int) -> str:
    return _enum_name(_GPS_FIX_ENUM, fix_id, "GPS_FIX_TYPE_")


def _mav_state_name(state_id: int) -> str:
    return _enum_name(_MAV_STATE_ENUM, state_id, "MAV_STATE_")


def _mav_type_name(type_id: int) -> str:
    return _enum_name(_MAV_TYPE_ENUM, type_id, "MAV_TYPE_")


def _autopilot_name(ap_id: int) -> str:
    return _enum_name(_MAV_AUTOPILOT_ENUM, ap_id, "MAV_AUTOPILOT_")


def _severity_name(sev_id: int) -> str:
    return _enum_name(_SEVERITY_ENUM, sev_id, "MAV_SEVERITY_")


# ---------------------------------------------------------------------------
# UAVParser
# ---------------------------------------------------------------------------

class UAVParser:
    """Maintains a rolling snapshot of all key UAV telemetry fields."""

    def __init__(self) -> None:
        self._vehicle_type: int = 0          # populated from HEARTBEAT
        self.state: dict[str, Any] = self._empty_state()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def update(self, msg) -> bool:
        """
        Process one MAVLink message and update internal state.
        Returns True if the message caused a state change, False otherwise.
        """
        msg_type = msg.get_type()
        handler = self._HANDLERS.get(msg_type)
        if handler is None:
            return False
        handler(self, msg)
        self.state["timestamp"] = time.time()
        return True

    def get_state(self) -> dict[str, Any]:
        return dict(self.state)

    # ------------------------------------------------------------------
    # Message handlers
    # ------------------------------------------------------------------

    def _handle_heartbeat(self, msg) -> None:
        self._vehicle_type = msg.type
        # mavextra.armed() returns 1/0; handles GCS type edge-case too
        armed = bool(mavextra.armed(msg))
        mode  = self._decode_mode(msg.custom_mode, msg.type)
        self.state["heartbeat"].update({
            "vehicle_type":      msg.type,
            "vehicle_type_name": _mav_type_name(msg.type),
            "autopilot":         _autopilot_name(msg.autopilot),
            "armed":             armed,
            "mode":              mode,
            "system_status":     _mav_state_name(msg.system_status),
            "mavlink_version":   msg.mavlink_version,
        })

    def _handle_sys_status(self, msg) -> None:
        # MAVLink spec: voltage_battery in mV, current_battery in cA, load in d%
        voltage = msg.voltage_battery / 1000.0    # mV  → V
        current = msg.current_battery / 100.0     # cA  → A  (-1 = unknown)
        cpu_load = msg.load / 10.0                # d%  → %
        self.state["battery"].update({
            "voltage_v":    round(voltage, 3),
            "current_a":    round(current, 2) if msg.current_battery >= 0 else None,
            "remaining_pct": msg.battery_remaining if msg.battery_remaining >= 0 else None,
            "cpu_load_pct": round(cpu_load, 1),
            "errors_comm":   msg.errors_comm,
            "errors_count1": msg.errors_count1,
            "errors_count2": msg.errors_count2,
        })

    def _handle_battery_status(self, msg) -> None:
        # voltages array: individual cell mV values; 65535 = not populated
        voltages = [v / 1000.0 for v in msg.voltages if v != 65535]
        # current_battery: cA (-1 = unknown); current_consumed: mAh (-1 = unknown)
        time_remaining = getattr(msg, 'time_remaining', 0)
        temperature = getattr(msg, 'temperature', 32767)
        self.state["battery"].update({
            "cell_voltages_v": voltages,
            "current_a":       msg.current_battery / 100.0 if msg.current_battery != -1 else None,
            "consumed_mah":    msg.current_consumed if msg.current_consumed >= 0 else None,
            "remaining_pct":   msg.battery_remaining if msg.battery_remaining >= 0 else None,
            "time_remaining_s": time_remaining if time_remaining > 0 else None,
            # temperature: cdegC (INT16_MAX = invalid)
            "temperature_c":   round(temperature / 100.0, 2) if temperature != 32767 else None,
        })

    def _handle_gps_raw_int(self, msg) -> None:
        # Positions: degE7 → deg; altitude: mm → m
        # eph/epv: cm (65535 = unknown); vel: cm/s (65535 = unknown)
        # cog: cdeg (36000 = unknown); satellites: (255 = unknown)
        self.state["gps"].update({
            "fix_type":       _gps_fix_name(msg.fix_type),
            "fix_type_id":    msg.fix_type,
            "lat_deg":        msg.lat  / 1e7,
            "lon_deg":        msg.lon  / 1e7,
            "alt_msl_m":      msg.alt  / 1000.0,
            "hdop":           msg.eph  / 100.0 if msg.eph  != UINT16_MAX else None,
            "vdop":           msg.epv  / 100.0 if msg.epv  != UINT16_MAX else None,
            "ground_speed_mps": msg.vel / 100.0 if msg.vel != UINT16_MAX else None,
            "course_deg":     mavextra.wrap_360(msg.cog  / 100.0) if msg.cog  != 36000  else None,
            "satellites_visible": msg.satellites_visible if msg.satellites_visible != UINT8_MAX else None,
        })

    def _handle_global_position_int(self, msg) -> None:
        # Positions: degE7 → deg; altitudes: mm → m
        # velocities: cm/s → m/s via mavextra.gps_velocity (returns a Vector3 * 0.01)
        vel = mavextra.gps_velocity(msg)  # Vector3(vx, vy, vz) in m/s
        speed_h = round(math.hypot(vel.x, vel.y), 3)
        # hdg: cdeg (65535 = unknown)
        heading = mavextra.wrap_360(msg.hdg / 100.0) if msg.hdg != UINT16_MAX else None
        self.state["position"].update({
            "lat_deg":    msg.lat          / 1e7,
            "lon_deg":    msg.lon          / 1e7,
            "alt_msl_m":  msg.alt          / 1000.0,
            "alt_rel_m":  msg.relative_alt / 1000.0,
            "vx_mps":     round(vel.x, 3),
            "vy_mps":     round(vel.y, 3),
            "vz_mps":     round(vel.z, 3),
            "speed_mps":  speed_h,
            "heading_deg": heading,
        })

    def _handle_attitude(self, msg) -> None:
        # All attitude fields are in radians; mavextra.degrees = math.degrees
        self.state["attitude"].update({
            "roll_deg":         round(mavextra.degrees(msg.roll),       3),
            "pitch_deg":        round(mavextra.degrees(msg.pitch),      3),
            "yaw_deg":          round(mavextra.degrees(msg.yaw),        3),
            "rollspeed_dps":    round(mavextra.degrees(msg.rollspeed),  3),
            "pitchspeed_dps":   round(mavextra.degrees(msg.pitchspeed), 3),
            "yawspeed_dps":     round(mavextra.degrees(msg.yawspeed),   3),
        })

    def _handle_vfr_hud(self, msg) -> None:
        self.state["vfr_hud"].update({
            "airspeed_mps":    round(msg.airspeed,    3),
            "groundspeed_mps": round(msg.groundspeed, 3),
            # wrap_360 normalises heading to [0, 360)
            "heading_deg":     int(mavextra.wrap_360(msg.heading)),
            "throttle_pct":    msg.throttle,
            "alt_m":           round(msg.alt,   3),
            "climb_mps":       round(msg.climb, 3),
        })

    def _handle_nav_controller(self, msg) -> None:
        self.state["navigation"].update({
            "nav_roll_deg":       round(msg.nav_roll,    3),
            "nav_pitch_deg":      round(msg.nav_pitch,   3),
            "nav_bearing_deg":    int(mavextra.wrap_360(msg.nav_bearing)),
            "target_bearing_deg": int(mavextra.wrap_360(msg.target_bearing)),
            "wp_dist_m":          msg.wp_dist,
            "alt_error_m":        round(msg.alt_error,   3),
            "aspd_error_mps":     round(msg.aspd_error,  3),
            "xtrack_error_m":     round(msg.xtrack_error, 3),
        })

    def _handle_mission_current(self, msg) -> None:
        self.state["mission"]["current_seq"] = msg.seq

    def _handle_mission_item_reached(self, msg) -> None:
        self.state["mission"]["last_reached_seq"] = msg.seq

    def _handle_rc_channels(self, msg) -> None:
        channels = {
            f"ch{i}": getattr(msg, f"chan{i}_raw", None)
            for i in range(1, 19)
        }
        # rssi: 255 = unknown
        self.state["rc_channels"].update({
            "rssi":     msg.rssi if msg.rssi != UINT8_MAX else None,
            "chancount": msg.chancount,
            "channels": channels,
        })

    def _handle_servo_output(self, msg) -> None:
        outputs = {
            f"servo{i}": getattr(msg, f"servo{i}_raw", None)
            for i in range(1, 17)
        }
        self.state["servo_outputs"]["outputs"] = outputs

    def _handle_home_position(self, msg) -> None:
        # latitude/longitude: degE7 → deg; altitude: mm → m
        self.state["home"].update({
            "lat_deg": msg.latitude  / 1e7,
            "lon_deg": msg.longitude / 1e7,
            "alt_m":   msg.altitude  / 1000.0,
        })

    def _handle_vibration(self, msg) -> None:
        self.state["vibration"].update({
            "vibe_x":    round(msg.vibration_x, 4),
            "vibe_y":    round(msg.vibration_y, 4),
            "vibe_z":    round(msg.vibration_z, 4),
            "clipping_0": msg.clipping_0,
            "clipping_1": msg.clipping_1,
            "clipping_2": msg.clipping_2,
        })

    def _handle_ekf_status(self, msg) -> None:
        ekf_pos_abs = bool(msg.flags & (1 << 4))
        self.state["ekf"].update({
            "flags":                 msg.flags,
            "velocity_variance":     round(msg.velocity_variance,    4),
            "pos_horiz_variance":    round(msg.pos_horiz_variance,   4),
            "pos_vert_variance":     round(msg.pos_vert_variance,    4),
            "compass_variance":      round(msg.compass_variance,     4),
            "terrain_alt_variance":  round(msg.terrain_alt_variance, 4),
        })
        self.state["vps"].update({
            "ekf_fusing": ekf_pos_abs,
        })

    def _handle_statustext(self, msg) -> None:
        entry = {
            "severity":    _severity_name(msg.severity),
            "severity_id": msg.severity,
            "text":        msg.text.rstrip("\x00"),
            "ts":          time.time(),
        }
        buf: list = self.state["statustext"]["log"]
        buf.append(entry)
        if len(buf) > 50:           # rolling 50-message window
            buf.pop(0)
        self.state["statustext"]["latest"] = entry

    def _handle_terrain_report(self, msg) -> None:
        # lat/lon: degE7 → deg
        self.state["terrain"].update({
            "lat_deg":          msg.lat / 1e7,
            "lon_deg":          msg.lon / 1e7,
            "terrain_height_m": round(msg.terrain_height,  3),
            "current_height_m": round(msg.current_height,  3),
            "pending":          msg.pending,
            "loaded":           msg.loaded,
        })

    def _handle_wind(self, msg) -> None:
        self.state["wind"].update({
            "direction_deg": round(mavextra.wrap_360(msg.direction), 2),
            "speed_mps":     round(msg.speed,   3),
            "speed_z_mps":   round(msg.speed_z, 3),
        })

    def _handle_rangefinder(self, msg) -> None:
        self.state["rangefinder"].update({
            "distance_m": round(msg.distance, 4),
            "voltage_v":  round(msg.voltage,  4),
        })

    def _handle_local_position(self, msg) -> None:
        self.state["local_position"].update({
            "x_m":    round(msg.x,  4),
            "y_m":    round(msg.y,  4),
            "z_m":    round(msg.z,  4),
            "vx_mps": round(msg.vx, 4),
            "vy_mps": round(msg.vy, 4),
            "vz_mps": round(msg.vz, 4),
        })

    def _handle_vision_position_estimate(self, msg) -> None:
        dn = msg.x
        de = msg.y
        r_earth = 6378137.0
        
        d_lat = math.degrees(dn / r_earth)
        d_lon = math.degrees(de / (r_earth * math.cos(math.radians(_HOME_LAT))))
        
        self.state["vps"].update({
            "lat_deg":   _HOME_LAT + d_lat,
            "lon_deg":   _HOME_LON + d_lon,
            "alt_m":     -msg.z if math.isfinite(msg.z) else 0.0,
            "x_m":       round(msg.x, 4),
            "y_m":       round(msg.y, 4),
            "z_m":       round(msg.z, 4),
            "roll_rad":  round(msg.roll, 4),
            "pitch_rad": round(msg.pitch, 4),
            "yaw_rad":   round(msg.yaw,  4),
            "usec":      int(msg.usec),
            "last_seen_s": round(time.time(), 3),
        })

    # ------------------------------------------------------------------
    # Handler dispatch table
    # ------------------------------------------------------------------

    _HANDLERS = {
        "HEARTBEAT":             _handle_heartbeat,
        "SYS_STATUS":            _handle_sys_status,
        "BATTERY_STATUS":        _handle_battery_status,
        "GPS_RAW_INT":           _handle_gps_raw_int,
        "GLOBAL_POSITION_INT":   _handle_global_position_int,
        "ATTITUDE":              _handle_attitude,
        "VFR_HUD":               _handle_vfr_hud,
        "NAV_CONTROLLER_OUTPUT": _handle_nav_controller,
        "MISSION_CURRENT":       _handle_mission_current,
        "MISSION_ITEM_REACHED":  _handle_mission_item_reached,
        "RC_CHANNELS":           _handle_rc_channels,
        "SERVO_OUTPUT_RAW":      _handle_servo_output,
        "HOME_POSITION":         _handle_home_position,
        "VIBRATION":             _handle_vibration,
        "EKF_STATUS_REPORT":     _handle_ekf_status,
        "STATUSTEXT":            _handle_statustext,
        "TERRAIN_REPORT":        _handle_terrain_report,
        "WIND":                  _handle_wind,
        "RANGEFINDER":           _handle_rangefinder,
        "LOCAL_POSITION_NED":    _handle_local_position,
        "VISION_POSITION_ESTIMATE": _handle_vision_position_estimate,
    }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _decode_mode(self, custom_mode: int, vehicle_type: int) -> str:
        """
        Resolve flight mode name using mavutil.AP_MAV_TYPE_MODE_MAP,
        which is the authoritative ArduPilot mode table in pymavlink.
        Falls back to the generic "mode_mapping_bynumber" lookup, then
        to a plain numeric string when the type is unknown.
        """
        mapping = mavutil.mode_mapping_bynumber(vehicle_type)
        if mapping is not None:
            return mapping.get(custom_mode, f"MODE_{custom_mode}")
        return f"MODE_{custom_mode}"

    @staticmethod
    def _empty_state() -> dict[str, Any]:
        return {
            "timestamp":      None,
            "heartbeat":      {},
            "battery":        {},
            "gps":            {},
            "position":       {},
            "attitude":       {},
            "vfr_hud":        {},
            "navigation":     {},
            "mission":        {"current_seq": None, "last_reached_seq": None},
            "rc_channels":    {},
            "servo_outputs":  {},
            "home":           {},
            "vibration":      {},
            "ekf":            {},
            "statustext":     {"latest": None, "log": []},
            "terrain":        {},
            "wind":           {},
            "rangefinder":    {},
            "local_position": {},
            "vps":            {},
        }


# ---------------------------------------------------------------------------
# Connection factory
# ---------------------------------------------------------------------------

def create_connection(device: str = "udpin:0.0.0.0:14550", baud: int = 57600,
                      heartbeat_timeout: float = 10.0) -> mavutil.mavfile:
    from config import config
    
    allow_no_heartbeat = os.getenv("ALLOW_NO_HEARTBEAT", "0") == "1"
    conn = mavutil.mavlink_connection(device, baud=baud)
    
    # Enable MAVLink 2 signing if key is configured
    signing_key = config.security.mavlink_signing_key
    if signing_key:
        try:
            conn.setup_signing(
                secret_key=signing_key.encode() if isinstance(signing_key, str) else signing_key,
                sign_outgoing=config.security.mavlink_sign_outgoing,
                allow_unsigned_callback=lambda: config.security.mavlink_allow_unsigned,
            )
            log.info("MAVLink 2 signing enabled for %s", device)
        except Exception as exc:
            log.warning("Failed to enable MAVLink signing: %s", exc)
    
    hb = conn.wait_heartbeat(timeout=heartbeat_timeout)
    if hb is None:
        if allow_no_heartbeat:
            print(
                f"[create_connection] no heartbeat on {device} within {heartbeat_timeout}s; "
                "ALLOW_NO_HEARTBEAT=1 enabled, continuing",
                file=sys.stderr,
            )
            return conn
        try:
            conn.close()
        except Exception:
            pass
        raise TimeoutError(f"No heartbeat from {device} within {heartbeat_timeout}s")
    return conn


# ---------------------------------------------------------------------------
# Background reader  (runs in a ThreadPoolExecutor thread)
# ---------------------------------------------------------------------------

def mavlink_reader(conn: mavutil.mavfile, on_message, stop_event=None,
                   silence_timeout: float = 60.0, tlog_file=None) -> None:
    """
    Blocking reader loop — reads MAVLink frames and invokes *on_message(msg)*
    for each valid message.

    * *on_message*:       callback receiving one pymavlink message object.
    * *stop_event*:       optional ``threading.Event``; when set, the reader
                          exits promptly.
    * *silence_timeout*:  seconds of total silence before the reader gives up
                          and returns (default 60 s — conservative so a brief
                          serial hiccup does not kill an active link).
    * *tlog_file*:        optional file handle to write raw MAVLink bytes for
                          flight log recording (tlog format).

    Returns when the link goes silent for *silence_timeout* seconds, a fatal
    OS-level error occurs, or *stop_event* is set.
    """
    consecutive_timeouts = 0
    max_timeouts = int(silence_timeout)          # 1-second poll slots
    while not (stop_event and stop_event.is_set()):
        try:
            msg = conn.recv_match(blocking=True, timeout=1.0)
            if msg is None:
                consecutive_timeouts += 1
                if consecutive_timeouts > max_timeouts:
                    log.warning("[mavlink_reader] %.0fs silence — returning", silence_timeout)
                    return
                continue
            consecutive_timeouts = 0
            if msg.get_type() == "BAD_DATA":
                continue

            # Write raw MAVLink bytes to tlog file if provided
            if tlog_file is not None:
                try:
                    buf = msg.get_msgbuf()
                    if buf:
                        tlog_file.write(buf)
                        tlog_file.flush()
                except Exception:
                    # Don't let tlog errors break the reader
                    pass

            try:
                on_message(msg)
            except Exception as exc:
                log.error("[mavlink_reader] callback error: %s", exc)
        except Exception as exc:
            log.error("[mavlink_reader] %s", exc)
            return   # fatal — tell connector to reconnect

