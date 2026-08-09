"""
Centralized Configuration Module for Lethos-AI GCS.

Single source of truth for all configuration. Uses environment variables
with sensible defaults. All modules should import from here.
"""

from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass, field
from typing import Any


def _env(key: str, default: str = "") -> str:
    """Get environment variable with default."""
    return os.getenv(key, default)


def _env_int(key: str, default: int) -> int:
    """Get environment variable as int."""
    try:
        return int(os.getenv(key, str(default)))
    except ValueError:
        return default


def _env_float(key: str, default: float) -> float:
    """Get environment variable as float."""
    try:
        return float(os.getenv(key, str(default)))
    except ValueError:
        return default


def _env_bool(key: str, default: bool = False) -> bool:
    """Get environment variable as bool."""
    val = os.getenv(key)
    if val is None:
        return default
    return val.lower() in ("1", "true", "yes", "on")


@dataclass
class ConnectionConfig:
    """MAVLink connection configuration."""
    serial_baud: int = field(default_factory=lambda: _env_int("SERIAL_BAUD", 57600))
    broadcast_hz: float = field(default_factory=lambda: _env_float("BROADCAST_HZ", 20.0))
    
    # Probe/scan tunables
    probe_timeout: float = field(default_factory=lambda: _env_float("PROBE_TIMEOUT", 6.0))
    scan_interval: float = field(default_factory=lambda: _env_float("SCAN_INTERVAL", 8.0))
    stale_timeout: float = field(default_factory=lambda: _env_float("STALE_TIMEOUT", 120.0))
    
    # Runtime state (mutable)
    auto_mode: bool = True
    fixed_connection: str | None = None
    explicit_conn: str | None = field(default_factory=lambda: _env("MAV_CONNECTION") or _env("SERIAL_DEVICE"))
    
    # Candidate interfaces for auto-discovery
    udp_candidates: list[str] = field(default_factory=lambda: [
        "udpin:0.0.0.0:14550",
        "udpin:0.0.0.0:14551", 
        "udpin:0.0.0.0:18570",
    ])
    tcp_candidates: list[str] = field(default_factory=lambda: [
        "tcp:127.0.0.1:5760",
        "tcp:127.0.0.1:5761",
    ])
    serial_bauds: list[int] = field(default_factory=lambda: [57600, 115200, 921600])
    fc_vids: set[int] = field(default_factory=lambda: {0x26AC, 0x0483, 0x3162, 0x10C4, 0x0403, 0x1546, 0x1209})


@dataclass(frozen=True)
class RelayConfig:
    """Relay bridge configuration (optional)."""
    url: str | None = field(default_factory=lambda: _env("RELAY_URL"))
    bridge_token: str | None = field(default_factory=lambda: _env("RELAY_BRIDGE_TOKEN"))
    channel: str = field(default_factory=lambda: _env("RELAY_CHANNEL", "default"))
    device_name: str = field(default_factory=lambda: _env("RELAY_DEVICE_NAME") or os.uname().nodename)


@dataclass(frozen=True)
class CorsConfig:
    """CORS configuration."""
    allowed_origins: list[str] = field(default_factory=lambda: _env("ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000,http://localhost:8001,http://127.0.0.1:8001").split(","))
    allowed_methods: list[str] = field(default_factory=lambda: ["GET", "POST", "DELETE"])
    allowed_headers: list[str] = field(default_factory=lambda: ["Authorization", "Content-Type"])


@dataclass(frozen=True)
class SecurityConfig:
    """Security/JWT configuration."""
    jwt_secret: str | None = field(default_factory=lambda: _env("GCS_JWT_SECRET"))
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    bcrypt_rounds: int = 12
    # MAVLink 2 signing
    mavlink_signing_key: str | None = field(default_factory=lambda: _env("MAVLINK_SIGNING_KEY"))
    mavlink_sign_outgoing: bool = field(default_factory=lambda: _env_bool("MAVLINK_SIGN_OUTGOING", True))
    mavlink_allow_unsigned: bool = field(default_factory=lambda: _env_bool("MAVLINK_ALLOW_UNSIGNED", False))


@dataclass(frozen=True)
class VideoConfig:
    """Video feed configuration."""
    url: str = field(default_factory=lambda: _env("VIDEO_URL", ""))
    enabled: bool = field(default_factory=lambda: bool(_env("VIDEO_URL", "")))


@dataclass(frozen=True)
class VpsConfig:
    """VPS (Visual Positioning System) configuration."""
    home_lat: float = field(default_factory=lambda: _env_float("HOME_LAT", 0.0))
    home_lon: float = field(default_factory=lambda: _env_float("HOME_LON", 0.0))
    enabled: bool = field(default_factory=lambda: _env_bool("VPS_ENABLED", False))


@dataclass(frozen=True)
class MqttConfig:
    """MQTT configuration for publishing vehicle state."""
    broker: str = field(default_factory=lambda: _env("MQTT_BROKER", "localhost"))
    port: int = field(default_factory=lambda: _env_int("MQTT_PORT", 1883))
    username: str | None = field(default_factory=lambda: _env("MQTT_USERNAME") or None)
    password: str | None = field(default_factory=lambda: _env("MQTT_PASSWORD") or None)
    topic_prefix: str = field(default_factory=lambda: _env("MQTT_TOPIC_PREFIX", "vehicles"))
    publish_armed: bool = field(default_factory=lambda: _env_bool("MQTT_PUBLISH_ARMED", True))
    keepalive: int = field(default_factory=lambda: _env_int("MQTT_KEEPALIVE", 60))


@dataclass(frozen=True)
class LogsConfig:
    """Flight logs configuration."""
    directory: pathlib.Path = field(default_factory=lambda: pathlib.Path(_env("LOGS_DIR", "logs")))
    max_size_mb: int = field(default_factory=lambda: _env_int("LOGS_MAX_SIZE_MB", 500))
    max_files: int = field(default_factory=lambda: _env_int("LOGS_MAX_FILES", 100))


@dataclass(frozen=True)
class ServerConfig:
    """HTTP server configuration."""
    host: str = field(default_factory=lambda: _env("HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: _env_int("PORT", 8000))
    reload: bool = field(default_factory=lambda: _env_bool("RELOAD", False))


@dataclass(frozen=True)
class AppConfig:
    """Complete application configuration."""
    connection: ConnectionConfig = field(default_factory=ConnectionConfig)
    relay: RelayConfig = field(default_factory=RelayConfig)
    cors: CorsConfig = field(default_factory=CorsConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
    vps: VpsConfig = field(default_factory=VpsConfig)
    logs: LogsConfig = field(default_factory=LogsConfig)
    mqtt: MqttConfig = field(default_factory=MqttConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    
    # Environment
    env: str = field(default_factory=lambda: _env("ENV", "development"))
    debug: bool = field(default_factory=lambda: _env_bool("DEBUG", False))


# Global config instance (initialized on import)
config = AppConfig()


def validate_config() -> list[str]:
    """Validate configuration and return list of warnings."""
    warnings = []
    
    if config.security.jwt_secret is None:
        if config.env == "production":
            warnings.append("GCS_JWT_SECRET not set - required in production")
        else:
            warnings.append("GCS_JWT_SECRET not set - using random key (dev only)")
    
    if not config.video.enabled:
        warnings.append("VIDEO_URL not set - /video/feed will return 503")
    
    if config.vps.home_lat == 0.0 and config.vps.home_lon == 0.0:
        warnings.append("HOME_LAT/HOME_LON not set - VPS position will default to (0,0)")
    
    # Ensure logs directory exists
    config.logs.directory.mkdir(parents=True, exist_ok=True)
    
    return warnings


def get_config_summary() -> dict[str, Any]:
    """Return config summary for /health or debugging (excludes secrets)."""
    return {
        "env": config.env,
        "debug": config.debug,
        "broadcast_hz": config.connection.broadcast_hz,
        "relay_enabled": config.relay.url is not None,
        "video_enabled": config.video.enabled,
        "vps_enabled": config.vps.enabled,
        "cors_origins": config.cors.allowed_origins,
        "logs_dir": str(config.logs.directory),
        "mqtt_enabled": bool(config.mqtt.broker and config.mqtt.broker.strip()),
    }