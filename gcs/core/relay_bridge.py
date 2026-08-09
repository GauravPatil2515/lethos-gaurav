"""
Relay Bridge Module
===================

Handles the upstream WebSocket bridge to a remote relay server.
This connects the local GCS to a remote relay for BVLOS operations.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Optional

from config import config
from core.vehicle_manager import VehicleManager
from core.connection_manager import ConnectionManager

log = logging.getLogger(__name__)

try:
    import websockets
    _websockets_available = True
except ImportError:
    websockets = None
    _websockets_available = False

# Configuration from centralized config
RELAY_URL: Optional[str] = config.relay.url
RELAY_BRIDGE_TOKEN: Optional[str] = config.relay.bridge_token
RELAY_CHANNEL: str = config.relay.channel
RELAY_DEVICE_NAME: str = config.relay.device_name
BROADCAST_HZ: float = config.connection.broadcast_hz


class RelayBridge:
    """Manages the upstream WebSocket connection to a relay server."""
    
    def __init__(
        self,
        vehicle_manager: VehicleManager,
        ws_manager: ConnectionManager,
    ):
        self.vm = vehicle_manager
        self.ws_manager = ws_manager
        self._task: Optional[asyncio.Task] = None
        self._running = False
        
    async def start(self) -> None:
        """Start the relay bridge loop."""
        if not RELAY_URL or not RELAY_BRIDGE_TOKEN:
            log.info("Relay bridge disabled — RELAY_URL or RELAY_BRIDGE_TOKEN not set")
            return
            
        if not _websockets_available:
            log.error("Relay bridge: 'websockets' package not installed — bridge disabled")
            return
            
        self._running = True
        self._task = asyncio.create_task(self._bridge_loop())
        log.info(
            "Relay bridge enabled  relay=%s  channel=%s  device=%s",
            RELAY_URL, RELAY_CHANNEL, RELAY_DEVICE_NAME
        )
    
    async def stop(self) -> None:
        """Stop the relay bridge loop."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        log.info("Relay bridge stopped")
    
    async def _execute_relay_command(self, endpoint: str, body: dict) -> dict:
        """Execute a MAVLink command received from remote relay operator."""
        from api import commands
        from pymavlink import mavutil
        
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
                await commands._send_command_long(
                    mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, [0, 0, 0, 0, 0, 0, alt]
                )
                return {"result": "ok", "command": "takeoff", "alt": alt}
            elif endpoint == "/cmd/land":
                alt = float(body.get("alt", 0.0))
                await commands._send_command_long(
                    mavutil.mavlink.MAV_CMD_NAV_LAND, [0, 0, 0, 0, 0, 0, alt]
                )
                return {"result": "ok", "command": "land", "alt": alt}
            elif endpoint == "/cmd/loiter":
                t = float(body.get("time", 10.0))
                alt = float(body.get("alt", 0.0))
                await commands._send_command_long(
                    mavutil.mavlink.MAV_CMD_NAV_LOITER_TIME, [t, 0, 0, 0, 0, 0, alt]
                )
                return {"result": "ok", "command": "loiter", "time": t, "alt": alt}
            elif endpoint == "/cmd/mission":
                return {"result": "error", "error": "Mission upload via relay not supported yet"}
            elif endpoint == "/cmd/guided_goto":
                conn, ts, tc = commands._conn_targets()
                if conn is None:
                    raise RuntimeError("No active MAVLink connection")
                lat = float(body.get("lat", 0))
                lon = float(body.get("lon", 0))
                alt = float(body.get("alt", 10.0))
                async with commands._cmd_lock:
                    conn.mav.set_position_target_global_int_send(
                        0, int(ts), int(tc),
                        mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                        0b0000111111111000,
                        int(lat * 1e7), int(lon * 1e7), alt,
                        0, 0, 0, 0, 0, 0, 0, 0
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
    
    async def _bridge_loop(self) -> None:
        """Main bridge loop with exponential backoff reconnection."""
        url = f"{RELAY_URL.rstrip('/')}/ws/bridge"
        headers = {"Authorization": f"Bearer {RELAY_BRIDGE_TOKEN}"}
        
        backoff = 1.0
        MAX_BACKOFF = 60.0
        assigned_bridge_id = ""
        
        while self._running:
            try:
                async with websockets.connect(
                    url,
                    additional_headers=headers,
                    ping_interval=20,
                    ping_timeout=15,
                    max_size=4 * 1024 * 1024,
                ) as ws:
                    log.info("Relay bridge connected  channel=%s  device=%s", RELAY_CHANNEL, RELAY_DEVICE_NAME)
                    backoff = 1.0
                    
                    # Send hello
                    await ws.send(json.dumps({
                        "type": "hello",
                        "device_name": RELAY_DEVICE_NAME,
                    }))
                    
                    # Telemetry sender task
                    async def sender():
                        interval = 1.0 / BROADCAST_HZ
                        while self._running:
                            payload = self.vm.get_broadcast_payload()
                            await ws.send(json.dumps({"type": "telemetry", "payload": payload}))
                            await asyncio.sleep(interval)
                    
                    sender_task = asyncio.create_task(sender())
                    
                    # Command receiver
                    try:
                        async for raw in ws:
                            try:
                                msg = json.loads(raw)
                            except (json.JSONDecodeError, TypeError):
                                continue
                            
                            mtype = msg.get("type")
                            
                            if mtype == "welcome":
                                assigned_bridge_id = msg.get("bridge_id", "")
                                log.info(
                                    "Relay welcome  bridge_id=%s  device=%s",
                                    assigned_bridge_id[:8], msg.get("device_name")
                                )
                            
                            elif mtype == "command":
                                endpoint = msg.get("endpoint") or ""
                                body = msg.get("body") or {}
                                mid = msg.get("mid") or ""
                                log.info("Relay cmd: %s  mid=%s", endpoint, mid[:8] if mid else "?")
                                result = await self._execute_relay_command(endpoint, body)
                                await ws.send(json.dumps({
                                    "type": "command_ack",
                                    "mid": mid,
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
            
            if not self._running:
                break
                
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF)


async def create_relay_bridge(
    vehicle_manager: VehicleManager,
    ws_manager: ConnectionManager,
) -> RelayBridge:
    """Factory function to create and start relay bridge."""
    bridge = RelayBridge(vehicle_manager, ws_manager)
    await bridge.start()
    return bridge