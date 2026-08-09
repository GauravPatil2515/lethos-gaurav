"""
Command API endpoints for MAVLink vehicle control.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from pymavlink import mavutil

from core.vehicle_manager import VehicleManager
from config import config
from security.auth import (
    require_pilot,
    require_mission_planner,
    require_observer,
    require_permission,
    Permission,
)

router = APIRouter(prefix="/cmd", tags=["commands"])

# Global references (set by main.py during startup)
vm: VehicleManager | None = None
_cmd_lock = None
_app_loop = None


def set_dependencies(vehicle_manager: VehicleManager, cmd_lock, app_loop):
    """Set global dependencies from main.py."""
    global vm, _cmd_lock, _app_loop
    vm = vehicle_manager
    _cmd_lock = cmd_lock
    _app_loop = app_loop


class TakeoffBody(BaseModel):
    alt: float = 10.0


class LandBody(BaseModel):
    alt: float = 0.0


class LoiterBody(BaseModel):
    time: float = 10.0
    alt: float = 0.0


class RcOverrideBody(BaseModel):
    channels: list[int]


class GuidedGotoBody(BaseModel):
    lat: float
    lon: float
    alt: float = 10.0


class SetModeBody(BaseModel):
    mode: str | int = "GUIDED"


class MissionBody(BaseModel):
    waypoints: list[dict]


class SetParamBody(BaseModel):
    name: str
    value: float


class CalibrateBody(BaseModel):
    type: str


def _conn_targets(sysid: int = 0):
    """Return (connection, target_system, target_component) for commands."""
    if vm is None:
        return None, 0, 0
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


def _wait_for_ack(msg_types: list[str], timeout: float = 5.0):
    """Wait for a MAVLink message of the given types."""
    if vm is None:
        return None
    return vm.wait_for_message(msg_types, timeout)


@router.post("/arm")
async def cmd_arm(user: dict = Depends(require_permission(Permission.VEHICLE_ARM))):
    try:
        _send_command_long(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, [1])
        return {"result": "ok", "command": "arm"}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.post("/disarm")
async def cmd_disarm(user: dict = Depends(require_permission(Permission.VEHICLE_DISARM))):
    try:
        _send_command_long(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, [0])
        return {"result": "ok", "command": "disarm"}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.post("/takeoff")
async def cmd_takeoff(payload: TakeoffBody = TakeoffBody(), user: dict = Depends(require_permission(Permission.VEHICLE_TAKEOFF))):
    try:
        _send_command_long(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, [0, 0, 0, 0, 0, 0, payload.alt])
        return {"result": "ok", "command": "takeoff", "alt": payload.alt}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.post("/land")
async def cmd_land(payload: LandBody = LandBody(), user: dict = Depends(require_permission(Permission.VEHICLE_LAND))):
    try:
        _send_command_long(mavutil.mavlink.MAV_CMD_NAV_LAND, [0, 0, 0, 0, 0, 0, payload.alt])
        return {"result": "ok", "command": "land", "alt": payload.alt}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.post("/rtl")
async def cmd_rtl(user: dict = Depends(require_permission(Permission.VEHICLE_RTL))):
    try:
        _send_command_long(mavutil.mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH, [])
        return {"result": "ok", "command": "rtl"}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.post("/loiter")
async def cmd_loiter(payload: LoiterBody = LoiterBody(), user: dict = Depends(require_permission(Permission.VEHICLE_LOITER))):
    try:
        _send_command_long(mavutil.mavlink.MAV_CMD_NAV_LOITER_TIME, [payload.time, 0, 0, 0, 0, 0, payload.alt])
        return {"result": "ok", "command": "loiter", "time": payload.time, "alt": payload.alt}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.post("/guided_goto")
async def cmd_guided_goto(payload: GuidedGotoBody, user: dict = Depends(require_permission(Permission.VEHICLE_GUIDED_GOTO))):
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        def _send():
            with _cmd_lock:
                conn.mav.set_position_target_global_int_send(
                    0,
                    int(ts), int(tc),
                    mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                    0b0000111111111000,
                    int(payload.lat * 1e7),
                    int(payload.lon * 1e7),
                    payload.alt,
                    0, 0, 0, 0, 0, 0, 0, 0
                )
        await _app_loop.run_in_executor(None, _send)
        return {"result": "ok", "command": "guided_goto", "lat": payload.lat, "lon": payload.lon, "alt": payload.alt}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.post("/set_mode")
async def cmd_set_mode(payload: SetModeBody, user: dict = Depends(require_permission(Permission.VEHICLE_SET_MODE))):
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        mode = payload.mode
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


@router.post("/rc_override")
async def cmd_rc_override(body: RcOverrideBody, user: dict = Depends(require_permission(Permission.VEHICLE_RC_OVERRIDE))):
    def _send():
        conn, ts, tc = _conn_targets()
        if conn is None:
            return {"result": "error", "error": "No active MAVLink connection"}
        raw = list(body.channels) + [0] * 8
        chs = [max(0, min(2000, int(v))) for v in raw[:8]]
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


# Mission endpoints
@router.post("/mission")
async def cmd_mission(payload: MissionBody, user: dict = Depends(require_permission(Permission.VEHICLE_MISSION_UPLOAD))):
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")
        wpts = payload.waypoints
        if not isinstance(wpts, list) or not wpts:
            raise ValueError("payload must include non-empty 'waypoints' list")
        result = await _app_loop.run_in_executor(
            None, _upload_mission_blocking, conn, ts, tc, wpts,
        )
        return result
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


def _upload_mission_blocking(conn, ts: int, tc: int, waypoints: list[dict]) -> dict:
    count = len(waypoints)
    frame = mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT
    wp_cmd = mavutil.mavlink.MAV_CMD_NAV_WAYPOINT
    TIMEOUT = 5.0

    # 1. Clear
    with _cmd_lock:
        conn.mav.mission_clear_all_send(int(ts), int(tc))
    _wait_for_ack(["MISSION_ACK"], 2.0)

    # 2. Send count
    with _cmd_lock:
        conn.mav.mission_count_send(int(ts), int(tc), count)

    # 3. Respond to each MISSION_REQUEST_INT
    sent = set()
    deadline = _time.monotonic() + TIMEOUT * count + TIMEOUT
    while len(sent) < count:
        if _time.monotonic() > deadline:
            return {"result": "error", "error": f"Timed out waiting for MISSION_REQUEST (sent {len(sent)}/{count})"}
        msg = _wait_for_ack(["MISSION_REQUEST_INT", "MISSION_REQUEST", "MISSION_ACK"], TIMEOUT)
        if msg is None:
            return {"result": "error", "error": f"No response from autopilot (sent {len(sent)}/{count})"}

        mtype = msg.get_type()
        if mtype in ("MISSION_REQUEST_INT", "MISSION_REQUEST"):
            seq = msg.seq
            if seq < 0 or seq >= count:
                return {"result": "error", "error": f"Unexpected WP seq {seq}"}
            wp = waypoints[seq]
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
    ack = _wait_for_ack(["MISSION_ACK"], TIMEOUT)
    if ack and ack.type == 0:
        return {"result": "ok", "mission_count": count}
    code = ack.type if ack else "timeout"
    return {"result": "error", "error": f"Final MISSION_ACK: {code}"}


@router.get("/mission/download")
async def mission_download(user: dict = Depends(require_permission(Permission.VEHICLE_MISSION_DOWNLOAD))):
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


def _download_mission_blocking(ts: int, tc: int) -> dict:
    TIMEOUT = 5.0
    conn, _, _ = _conn_targets()
    if conn is None:
        return {"result": "error", "error": "No active MAVLink connection"}
    with _cmd_lock:
        conn.mav.mission_request_list_send(int(ts), int(tc))
    count_msg = _wait_for_ack(["MISSION_COUNT"], TIMEOUT)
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
        item = _wait_for_ack(["MISSION_ITEM_INT", "MISSION_ITEM"], TIMEOUT)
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


# Parameter endpoints
@router.get("/params")
async def get_params(user: dict = Depends(require_permission(Permission.VEHICLE_PARAM_GET))):
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            raise RuntimeError("No active MAVLink connection")

        TIMEOUT = 15.0

        def _fetch():
            c, _ts, _tc = _conn_targets()
            if c is None:
                return {"result": "error", "error": "No active MAVLink connection"}
            with _cmd_lock:
                c.mav.param_request_list_send(int(_ts), int(_tc))

            params: dict[str, dict] = {}
            expected_count: int | None = None
            deadline = _time.monotonic() + TIMEOUT

            while _time.monotonic() < deadline:
                msg = _wait_for_ack(["PARAM_VALUE"], timeout=2.0)
                if msg is None:
                    if params:
                        break
                    continue
                name = msg.param_id.rstrip('\x00')
                value = float(msg.param_value)
                ptype = int(msg.param_type)
                if expected_count is None:
                    expected_count = msg.param_count
                params[name] = {
                    "name": name,
                    "value": value,
                    "type": ptype,
                    "index": msg.param_index,
                }
                if expected_count and len(params) >= expected_count:
                    break

            result_list = sorted(params.values(), key=lambda p: p["name"])
            return {"result": "ok", "params": result_list, "count": len(result_list)}

        return await _app_loop.run_in_executor(None, _fetch)
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.post("/set_param")
async def cmd_set_param(body: SetParamBody, user: dict = Depends(require_permission(Permission.VEHICLE_PARAM_SET))):
    try:
        conn, ts, tc = _conn_targets()
        if conn is None:
            return {"result": "error", "error": "No active MAVLink connection"}

        def _send():
            c, _ts, _tc = _conn_targets()
            if c is None:
                return {"result": "error", "error": "No active MAVLink connection"}
            name_bytes = body.name.encode("utf-8")[:16].ljust(16, b'\x00')
            with _cmd_lock:
                c.mav.param_set_send(
                    int(_ts), int(_tc),
                    name_bytes,
                    float(body.value),
                    mavutil.mavlink.MAV_PARAM_TYPE_REAL32,
                )
            ack = _wait_for_ack(["PARAM_VALUE"], timeout=3.0)
            if ack:
                ack_name = ack.param_id.rstrip('\x00')
                return {
                    "result": "ok",
                    "name": ack_name,
                    "value": float(ack.param_value),
                }
            return {"result": "ok", "name": body.name, "value": body.value}

        return await _app_loop.run_in_executor(None, _send)
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


# Calibration endpoint
@router.post("/calibrate")
async def cmd_calibrate(body: CalibrateBody, user: dict = Depends(require_permission(Permission.VEHICLE_CALIBRATE))):
    try:
        cal_type = body.type.lower()
        param_map = {
            "gyro":    [1, 0, 0, 0, 0, 0, 0],
            "accel":   [0, 0, 0, 0, 1, 0, 0],
            "compass": [0, 1, 0, 0, 0, 0, 0],
            "rc":      [0, 0, 0, 1, 0, 0, 0],
            "esc":     [0, 0, 0, 0, 0, 0, 0],
            "baro":    [0, 0, 1, 0, 0, 0, 0],
            "airspeed":[0, 0, 0, 0, 0, 0, 1],
        }
        if cal_type not in param_map:
            return {"result": "error", "error": f"Unknown calibration type '{cal_type}'. Valid: {list(param_map.keys())}"}

        _send_command_long(mavutil.mavlink.MAV_CMD_PREFLIGHT_CALIBRATION, param_map[cal_type])
        return {"result": "ok", "calibration": cal_type, "note": "Watch STATUSTEXT messages on WebSocket for progress."}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


# Fence endpoints
@router.post("/fence/upload")
async def fence_upload(payload: dict, user: dict = Depends(require_permission(Permission.VEHICLE_FENCE_UPLOAD))):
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
            ack = _wait_for_ack(["MISSION_ACK"], TIMEOUT)
            if ack is None or ack.type != 0:
                return {"result": "error", "error": f"Fence clear MISSION_ACK: {ack.type if ack else 'timeout'}"}
            with _cmd_lock:
                conn.mav.mission_count_send(
                    int(ts), int(tc), count,
                    mavutil.mavlink.MAV_MISSION_TYPE_FENCE
                )
            for i, pt in enumerate(points):
                req = _wait_for_ack(["MISSION_REQUEST_INT", "MISSION_REQUEST"], TIMEOUT)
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
            ack = _wait_for_ack(["MISSION_ACK"], TIMEOUT)
            if ack and ack.type == 0:
                with _cmd_lock:
                    conn.mav.command_long_send(
                        int(ts), int(tc),
                        mavutil.mavlink.MAV_CMD_DO_FENCE_ENABLE, 0,
                        1, 0, 0, 0, 0, 0, 0
                    )
                return {"result": "ok", "fence_points": count}
            return {"result": "error", "error": f"Fence MISSION_ACK: {ack.type if ack else 'timeout'}"}
        result = await _app_loop.run_in_executor(None, _send)
        return result if isinstance(result, dict) else {"result": "ok", "fence_points": count}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.get("/fence/download")
async def fence_download(user: dict = Depends(require_permission(Permission.VEHICLE_MISSION_DOWNLOAD))):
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
            count_msg = _wait_for_ack(["MISSION_COUNT"], TIMEOUT)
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
                item = _wait_for_ack(["MISSION_ITEM_INT"], TIMEOUT)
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


# Rally endpoints
@router.post("/rally/upload")
async def rally_upload(payload: dict, user: dict = Depends(require_permission(Permission.VEHICLE_MISSION_UPLOAD))):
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
            ack = _wait_for_ack(["MISSION_ACK"], TIMEOUT)
            if ack is None or ack.type != 0:
                return {"result": "error", "error": f"Rally clear MISSION_ACK: {ack.type if ack else 'timeout'}"}
            with _cmd_lock:
                conn.mav.mission_count_send(
                    int(ts), int(tc), count,
                    mavutil.mavlink.MAV_MISSION_TYPE_RALLY
                )
            for i, pt in enumerate(points):
                req = _wait_for_ack(["MISSION_REQUEST_INT", "MISSION_REQUEST"], TIMEOUT)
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
            ack = _wait_for_ack(["MISSION_ACK"], TIMEOUT)
            if ack and ack.type == 0:
                return {"result": "ok", "rally_points": count}
            return {"result": "error", "error": f"Rally MISSION_ACK: {ack.type if ack else 'timeout'}"}
        result = await _app_loop.run_in_executor(None, _send)
        return result if isinstance(result, dict) else {"result": "ok", "rally_points": count}
    except Exception as exc:
        return {"result": "error", "error": str(exc)}


@router.get("/rally/download")
async def rally_download(user: dict = Depends(require_permission(Permission.VEHICLE_MISSION_DOWNLOAD))):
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
            count_msg = _wait_for_ack(["MISSION_COUNT"], TIMEOUT)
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
                item = _wait_for_ack(["MISSION_ITEM_INT"], TIMEOUT)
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