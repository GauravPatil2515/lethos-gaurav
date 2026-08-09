"""
Connection management API endpoints.

Handles MAVLink connection configuration and scanning.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from config import config
from core.vehicle_manager import VehicleManager
from chatgen import create_connection
from security.auth import (
    require_pilot,
    require_mission_planner,
    require_observer,
    require_permission,
    Permission,
)

# Global references
vm: VehicleManager | None = None
_app_loop = None


def set_globals(vehicle_manager: VehicleManager, app_loop) -> None:
    """Set global references from main.py."""
    global vm, _app_loop
    vm = vehicle_manager
    _app_loop = app_loop


router = APIRouter(prefix="/connection", tags=["connections"])


class ConnectRequest(BaseModel):
    connection: str
    baud: int = 57600


@router.post("/connect")
async def post_connect(req: ConnectRequest, user: dict = Depends(require_permission(Permission.CONNECTION_CONNECT))):
    """
    Open a new connection. Pass connection='auto' to switch to auto-scan.
    """
    global config
    conn_str = req.connection.strip()
    if conn_str.lower() == "auto":
        config.connection.auto_mode = True
        config.connection.fixed_connection = None
        if vm:
            vm.scan_status = "Auto-scan requested…"
        return {"result": "ok", "connection": conn_str, "auto": True}
    else:
        config.connection.auto_mode = False
        config.connection.fixed_connection = conn_str
        if vm:
            vm.scan_status = f"Connecting to {conn_str}…"
        return {"result": "ok", "connection": conn_str, "auto": False}


@router.get("/vehicles")
async def get_vehicles(user: dict = Depends(require_permission(Permission.CONNECTION_SCAN))):
    """Return all tracked vehicles with summary info."""
    if vm is None:
        return {"active": None, "vehicles": {}}
    payload = vm.get_broadcast_payload()
    return {
        "active": payload.get("_active"),
        "vehicles": payload.get("_vehicles", {}),
    }


@router.post("/vehicles/{sysid}/select")
async def select_vehicle(sysid: int, user: dict = Depends(require_permission(Permission.CONNECTION_VEHICLE_SELECT))):
    """Select a vehicle as the active one for commands and telemetry."""
    if vm is None:
        raise HTTPException(status_code=503, detail="Vehicle manager not initialized")
    if sysid not in vm.all_vehicle_sysids():
        raise HTTPException(status_code=404, detail=f"Vehicle sysid={sysid} not found")
    vm.active_sysid = sysid
    return {"result": "ok", "active": sysid}


@router.get("/scan")
async def get_scan_candidates(user: dict = Depends(require_permission(Permission.CONNECTION_SCAN))):
    """Return available serial/USB/UDP/TCP candidates for manual connection."""
    from main import _get_serial_candidates
    if _app_loop is None:
        raise HTTPException(status_code=503, detail="Server not fully initialized")
    serial_devs = await _app_loop.run_in_executor(None, _get_serial_candidates)
    return {
        "udp": config.connection.udp_candidates,
        "tcp": config.connection.tcp_candidates,
        "serial": serial_devs,
    }