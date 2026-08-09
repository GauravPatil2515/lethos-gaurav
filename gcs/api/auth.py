"""
Authentication API endpoints for token generation and user management.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import Optional

from security.auth import (
    create_access_token,
    verify_token,
    get_current_user,
    require_role,
    Role,
    pwd_context,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


class TokenRequest(BaseModel):
    """Request model for token generation."""
    username: str
    password: str
    role: Optional[str] = "pilot"  # Default role for development


class TokenResponse(BaseModel):
    """Response model for token generation."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    role: str


class UserCreate(BaseModel):
    """Request model for creating a user (admin only)."""
    username: str
    password: str
    role: str = "pilot"


class UserResponse(BaseModel):
    """Response model for user info."""
    username: str
    role: str


# In-memory user store (replace with database in production)
# Format: {username: {"password_hash": "...", "role": "..."}}
_users_db = {}


def _init_default_users():
    """Initialize default users for development."""
    import bcrypt
    default_users = {
        "admin": {"password": "admin123", "role": "admin"},
        "pilot": {"password": "pilot123", "role": "pilot"},
        "planner": {"password": "plan123", "role": "mission_planner"},
        "observer": {"password": "obs123", "role": "observer"},
    }
    for username, info in default_users.items():
        if username not in _users_db:
            _users_db[username] = {
                "password_hash": bcrypt.hashpw(info["password"].encode(), bcrypt.gensalt()).decode(),
                "role": info["role"]
            }


# Initialize on import
_init_default_users()


def _verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a hash."""
    import bcrypt
    try:
        return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())
    except Exception:
        return False


def _get_user(username: str) -> dict | None:
    """Get user by username."""
    return _users_db.get(username)


def _create_user(username: str, password: str, role: str) -> dict:
    """Create a new user."""
    import bcrypt
    if username in _users_db:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User '{username}' already exists"
        )
    try:
        Role(role)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role: {role}. Valid roles: {[r.value for r in Role]}"
        )
    _users_db[username] = {
        "password_hash": bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
        "role": role
    }
    return {"username": username, "role": role}


@router.post("/token", response_model=TokenResponse)
async def login(request: TokenRequest):
    """
    Generate an access token for the given credentials.
    
    Default development users:
    - admin / admin123 (role: admin)
    - pilot / pilot123 (role: pilot)
    - planner / plan123 (role: mission_planner)
    - observer / obs123 (role: observer)
    """
    user = _get_user(request.username)
    if not user or not _verify_password(request.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    role = user["role"]
    expires_in = 30 * 60  # 30 minutes
    token = create_access_token(
        data={"sub": request.username, "role": role},
    )
    
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        role=role
    )


@router.post("/users", response_model=UserResponse)
async def create_user(user_data: UserCreate, current_user: dict = Depends(require_role(Role.ADMIN))):
    """
    Create a new user (admin only).
    """
    user = _create_user(user_data.username, user_data.password, user_data.role)
    return UserResponse(**user)


@router.get("/users", response_model=list[UserResponse])
async def list_users(current_user: dict = Depends(require_role(Role.ADMIN))):
    """
    List all users (admin only).
    """
    return [UserResponse(username=u, role=v["role"]) for u, v in _users_db.items()]


@router.get("/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    """
    Get current user info from token.
    """
    return {
        "username": current_user.get("sub"),
        "role": current_user.get("role"),
        "exp": current_user.get("exp")
    }


@router.post("/refresh")
async def refresh_token(current_user: dict = Depends(get_current_user)):
    """
    Refresh the current token (generate a new one with extended expiry).
    """
    role = current_user.get("role", "observer")
    token = create_access_token(data={"sub": current_user.get("sub"), "role": role})
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=30 * 60,
        role=role
    )