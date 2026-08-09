"""
Flight log management API endpoints.
"""

from __future__ import annotations

import pathlib
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from config import config
from security.auth import (
    require_observer,
    require_pilot,
    require_permission,
    Permission,
)

router = APIRouter(prefix="/logs", tags=["logs"])

LOGS_DIR = config.logs.directory
LOGS_DIR.mkdir(parents=True, exist_ok=True)


def _safe_log_path(name: str) -> pathlib.Path | None:
    """Return an absolute path inside LOGS_DIR, or None if traversal detected."""
    if any(c in name for c in ("/", "\\", "\0")) or name.startswith("."):
        return None
    candidate = (LOGS_DIR / name).resolve()
    try:
        candidate.relative_to(LOGS_DIR.resolve())
    except ValueError:
        return None
    return candidate


@router.get("")
async def list_logs(user: dict = Depends(require_permission(Permission.LOGS_LIST))):
    """List all files in the logs/ directory sorted by modification time (newest first)."""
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
            "name": f.name,
            "size_bytes": size,
            "modified": stat.st_mtime,
            "size_human": size_human,
        })
    entries.sort(key=lambda e: e["modified"], reverse=True)
    return {"logs": entries}


@router.get("/{name}")
async def download_log(name: str, user: dict = Depends(require_permission(Permission.LOGS_DOWNLOAD))):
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


@router.delete("/{name}")
async def delete_log(name: str, user: dict = Depends(require_permission(Permission.LOGS_DELETE))):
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
    return {"result": "ok", "deleted": name}


@router.get("/{name}/analyze")
async def analyze_log(name: str, user: dict = Depends(require_permission(Permission.LOGS_ANALYZE))):
    """Analyze a TLOG file and return flight statistics and anomaly flags."""
    from pymavlink import mavutil
    import math
    
    path = _safe_log_path(name)
    if path is None:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Log file not found")
    
    try:
        mlog = mavutil.mavlink_connection(str(path))
        
        # Initialize statistics
        stats = {
            "file_name": name,
            "file_size_bytes": path.stat().st_size,
            "flight_duration_sec": 0,
            "max_altitude_m": 0,
            "min_altitude_m": float('inf'),
            "total_distance_m": 0,
            "max_speed_mps": 0,
            "avg_speed_mps": 0,
            "battery_start_v": None,
            "battery_end_v": None,
            "battery_min_v": float('inf'),
            "battery_max_v": 0,
            "gps_fix_quality": {"no_gps": 0, "2d": 0, "3d": 0, "rtk": 0},
            "mode_changes": [],
            "arm_disarm_events": [],
            "anomalies": [],
            "message_counts": {},
        }
        
        first_timestamp = None
        last_timestamp = None
        prev_lat = None
        prev_lon = None
        prev_alt = None
        speed_samples = []
        
        while True:
            msg = mlog.recv_match(blocking=False)
            if msg is None:
                break
            
            msg_type = msg.get_type()
            stats["message_counts"][msg_type] = stats["message_counts"].get(msg_type, 0) + 1
            
            # Track timestamp for flight duration
            if hasattr(msg, '_timestamp') and msg._timestamp:
                if first_timestamp is None:
                    first_timestamp = msg._timestamp
                last_timestamp = msg._timestamp
            
            # GPS_RAW_INT for position, altitude, fix quality
            if msg_type == "GPS_RAW_INT":
                if msg.fix_type == 0:
                    stats["gps_fix_quality"]["no_gps"] += 1
                elif msg.fix_type == 2:
                    stats["gps_fix_quality"]["2d"] += 1
                elif msg.fix_type == 3:
                    stats["gps_fix_quality"]["3d"] += 1
                elif msg.fix_type >= 4:
                    stats["gps_fix_quality"]["rtk"] += 1
                
                lat = msg.lat / 1e7
                lon = msg.lon / 1e7
                alt = msg.alt / 1000.0  # mm to m
                
                if alt > stats["max_altitude_m"]:
                    stats["max_altitude_m"] = alt
                if alt < stats["min_altitude_m"]:
                    stats["min_altitude_m"] = alt
                
                # Calculate distance from previous position
                if prev_lat is not None and prev_lon is not None:
                    # Haversine distance
                    R = 6371000
                    dlat = math.radians(lat - prev_lat)
                    dlon = math.radians(lon - prev_lon)
                    a = math.sin(dlat/2)**2 + math.cos(math.radians(prev_lat)) * math.cos(math.radians(lat)) * math.sin(dlon/2)**2
                    dist = 2 * R * math.asin(math.sqrt(a))
                    stats["total_distance_m"] += dist
                
                prev_lat, prev_lon, prev_alt = lat, lon, alt
            
            # GLOBAL_POSITION_INT for relative altitude and speed
            elif msg_type == "GLOBAL_POSITION_INT":
                rel_alt = msg.relative_alt / 1000.0
                if rel_alt > stats["max_altitude_m"]:
                    stats["max_altitude_m"] = rel_alt
                if rel_alt < stats["min_altitude_m"]:
                    stats["min_altitude_m"] = rel_alt
                
                # Ground speed from vx, vy
                vx = msg.vx / 100.0
                vy = msg.vy / 100.0
                speed = math.hypot(vx, vy)
                speed_samples.append(speed)
                if speed > stats["max_speed_mps"]:
                    stats["max_speed_mps"] = speed
            
            # SYS_STATUS for battery
            elif msg_type == "SYS_STATUS":
                if msg.voltage_battery > 0:
                    voltage = msg.voltage_battery / 1000.0
                    if stats["battery_start_v"] is None:
                        stats["battery_start_v"] = voltage
                    stats["battery_end_v"] = voltage
                    if voltage < stats["battery_min_v"]:
                        stats["battery_min_v"] = voltage
                    if voltage > stats["battery_max_v"]:
                        stats["battery_max_v"] = voltage
            
            # HEARTBEAT for mode changes and arm/disarm
            elif msg_type == "HEARTBEAT":
                # Flight mode
                from chatgen import UAVParser
                parser = UAVParser()
                mode = parser._decode_mode(msg.custom_mode, msg.type)
                if mode and (not stats["mode_changes"] or stats["mode_changes"][-1]["mode"] != mode):
                    stats["mode_changes"].append({
                        "mode": mode,
                        "timestamp": msg._timestamp if hasattr(msg, '_timestamp') else 0
                    })
                
                # Arm/disarm detection
                from pymavlink import mavextra
                armed = bool(mavextra.armed(msg))
                if armed != stats.get("_last_armed", None):
                    event = "ARM" if armed else "DISARM"
                    stats["arm_disarm_events"].append({
                        "event": event,
                        "timestamp": msg._timestamp if hasattr(msg, '_timestamp') else 0
                    })
                    stats["_last_armed"] = armed
        
        # Calculate flight duration
        if first_timestamp and last_timestamp:
            stats["flight_duration_sec"] = last_timestamp - first_timestamp
        
        # Calculate average speed
        if speed_samples:
            stats["avg_speed_mps"] = sum(speed_samples) / len(speed_samples)
        
        # Clean up infinity values
        if stats["min_altitude_m"] == float('inf'):
            stats["min_altitude_m"] = 0
        if stats["battery_min_v"] == float('inf'):
            stats["battery_min_v"] = 0
        
        # Anomaly detection
        anomalies = []
        
        # GPS loss anomaly
        total_gps = sum(stats["gps_fix_quality"].values())
        if total_gps > 0:
            no_gps_pct = stats["gps_fix_quality"]["no_gps"] / total_gps * 100
            if no_gps_pct > 10:
                anomalies.append({
                    "type": "GPS_DEGRADATION",
                    "severity": "HIGH" if no_gps_pct > 50 else "MEDIUM",
                    "description": f"GPS fix lost for {no_gps_pct:.1f}% of messages"
                })
        
        # Battery voltage drop
        if stats["battery_start_v"] and stats["battery_end_v"]:
            drop = stats["battery_start_v"] - stats["battery_end_v"]
            if drop > 2.0:  # >2V drop
                anomalies.append({
                    "type": "BATTERY_DRAIN",
                    "severity": "HIGH" if drop > 4.0 else "MEDIUM",
                    "description": f"Battery voltage dropped {drop:.1f}V during flight"
                })
        
        # Low battery warning
        if stats["battery_min_v"] and stats["battery_min_v"] < 10.5:  # 3S LiPo
            anomalies.append({
                "type": "LOW_BATTERY",
                "severity": "HIGH",
                "description": f"Minimum battery voltage {stats['battery_min_v']:.1f}V"
            })
        
        # Sudden altitude changes (potential crash/loss)
        # Check for rapid altitude drops in position data
        # (simplified - would need full position history for robust detection)
        
        # Short flight anomaly
        if stats["flight_duration_sec"] < 30:
            anomalies.append({
                "type": "SHORT_FLIGHT",
                "severity": "INFO",
                "description": f"Flight duration only {stats['flight_duration_sec']:.0f}s"
            })
        
        stats["anomalies"] = anomalies
        
        # Remove internal tracking field
        stats.pop("_last_armed", None)
        
        return {"result": "ok", "analysis": stats}
        
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(exc)}")