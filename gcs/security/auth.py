"""
JWT Authentication System with RBAC.
"""

from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any

from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

# Direct bcrypt import — passlib 1.7.4 is incompatible with bcrypt 5.0+
import bcrypt as _bcrypt

# Load secret from environment; generate a random one for dev, fail in production
SECRET_KEY = os.environ.get("GCS_JWT_SECRET")
if not SECRET_KEY:
    if os.environ.get("ENV", "dev") == "production":
        raise RuntimeError("GCS_JWT_SECRET environment variable is required in production")
    SECRET_KEY = secrets.token_hex(32)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/token")


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return _bcrypt.hashpw(password.encode("utf-8"), _bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its bcrypt hash."""
    try:
        return _bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


class Role(str, Enum):
    """User roles for RBAC."""
    ADMIN = "admin"
    PILOT = "pilot"
    MISSION_PLANNER = "mission_planner"
    OBSERVER = "observer"


class Permission(str, Enum):
    """Permissions for RBAC."""
    # Vehicle commands
    VEHICLE_ARM = "vehicle:arm"
    VEHICLE_DISARM = "vehicle:disarm"
    VEHICLE_TAKEOFF = "vehicle:takeoff"
    VEHICLE_LAND = "vehicle:land"
    VEHICLE_RTL = "vehicle:rtl"
    VEHICLE_LOITER = "vehicle:loiter"
    VEHICLE_GUIDED_GOTO = "vehicle:guided_goto"
    VEHICLE_SET_MODE = "vehicle:set_mode"
    VEHICLE_RC_OVERRIDE = "vehicle:rc_override"
    VEHICLE_CALIBRATE = "vehicle:calibrate"
    VEHICLE_MISSION_UPLOAD = "vehicle:mission_upload"
    VEHICLE_MISSION_DOWNLOAD = "vehicle:mission_download"
    VEHICLE_FENCE_UPLOAD = "vehicle:fence_upload"
    VEHICLE_PARAM_SET = "vehicle:param_set"
    VEHICLE_PARAM_GET = "vehicle:param_get"
    
    # Connection management
    CONNECTION_CONNECT = "connection:connect"
    CONNECTION_SCAN = "connection:scan"
    CONNECTION_VEHICLE_SELECT = "connection:vehicle_select"
    
    # Video
    VIDEO_CONFIG_GET = "video:config_get"
    VIDEO_CONFIG_SET = "video:config_set"
    VIDEO_FEED = "video:feed"
    
    # Logs
    LOGS_LIST = "logs:list"
    LOGS_DOWNLOAD = "logs:download"
    LOGS_DELETE = "logs:delete"
    LOGS_ANALYZE = "logs:analyze"
    
    # System
    SYSTEM_HEALTH = "system:health"
    SYSTEM_STATE = "system:state"
    SYSTEM_TELEMETRY_WS = "system:telemetry_ws"
    SYSTEM_ADMIN = "system:admin"


# Role -> Permissions mapping
ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.ADMIN: {p for p in Permission},
    Role.PILOT: {
        Permission.VEHICLE_ARM, Permission.VEHICLE_DISARM, Permission.VEHICLE_TAKEOFF,
        Permission.VEHICLE_LAND, Permission.VEHICLE_RTL, Permission.VEHICLE_LOITER,
        Permission.VEHICLE_GUIDED_GOTO, Permission.VEHICLE_SET_MODE,
        Permission.VEHICLE_RC_OVERRIDE, Permission.VEHICLE_CALIBRATE,
        Permission.VEHICLE_MISSION_UPLOAD, Permission.VEHICLE_MISSION_DOWNLOAD,
        Permission.VEHICLE_FENCE_UPLOAD, Permission.VEHICLE_PARAM_SET,
        Permission.VEHICLE_PARAM_GET,
        Permission.CONNECTION_CONNECT, Permission.CONNECTION_SCAN,
        Permission.CONNECTION_VEHICLE_SELECT,
        Permission.VIDEO_CONFIG_GET, Permission.VIDEO_CONFIG_SET, Permission.VIDEO_FEED,
        Permission.LOGS_LIST, Permission.LOGS_DOWNLOAD, Permission.LOGS_DELETE, Permission.LOGS_ANALYZE,
        Permission.SYSTEM_HEALTH, Permission.SYSTEM_STATE, Permission.SYSTEM_TELEMETRY_WS,
    },
    Role.MISSION_PLANNER: {
        Permission.VEHICLE_MISSION_UPLOAD, Permission.VEHICLE_MISSION_DOWNLOAD,
        Permission.VEHICLE_FENCE_UPLOAD, Permission.VEHICLE_PARAM_GET,
        Permission.CONNECTION_SCAN, Permission.CONNECTION_VEHICLE_SELECT,
        Permission.VIDEO_FEED,
        Permission.LOGS_LIST, Permission.LOGS_DOWNLOAD, Permission.LOGS_ANALYZE,
        Permission.SYSTEM_HEALTH, Permission.SYSTEM_STATE, Permission.SYSTEM_TELEMETRY_WS,
    },
    Role.OBSERVER: {
        Permission.VIDEO_FEED,
        Permission.VIDEO_CONFIG_GET,
        Permission.CONNECTION_SCAN,
        Permission.LOGS_LIST, Permission.LOGS_DOWNLOAD,
        Permission.SYSTEM_HEALTH, Permission.SYSTEM_STATE, Permission.SYSTEM_TELEMETRY_WS,
    },
}


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


# Dependency to get the current user from the token
async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = verify_token(token)
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
        return payload
    except JWTError:
        raise credentials_exception


def get_user_role(user: dict) -> Role:
    """Extract role from user payload."""
    role_str = user.get("role", "observer")
    try:
        return Role(role_str)
    except ValueError:
        return Role.OBSERVER


def has_permission(user: dict, permission: Permission) -> bool:
    """Check if user has a specific permission."""
    role = get_user_role(user)
    return permission in ROLE_PERMISSIONS.get(role, set())


def require_permission(permission: Permission):
    """FastAPI dependency that requires a specific permission."""
    async def permission_checker(user: dict = Depends(get_current_user)) -> dict:
        if not has_permission(user, permission):
            role = get_user_role(user)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role.value}' lacks required permission: {permission.value}",
            )
        return user
    return permission_checker


def require_role(*roles: Role):
    """FastAPI dependency that requires one of the specified roles."""
    async def role_checker(user: dict = Depends(get_current_user)) -> dict:
        user_role = get_user_role(user)
        if user_role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user_role.value}' not authorized (required: {[r.value for r in roles]})",
            )
        return user
    return role_checker


# Convenience dependencies for common permission groups
require_pilot = require_role(Role.ADMIN, Role.PILOT)
require_mission_planner = require_role(Role.ADMIN, Role.PILOT, Role.MISSION_PLANNER)
require_observer = require_role(Role.ADMIN, Role.PILOT, Role.MISSION_PLANNER, Role.OBSERVER)