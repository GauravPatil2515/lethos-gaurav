"""
API Integration tests for GCS Backend.

Tests the FastAPI endpoints using the test client.
"""

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from datetime import datetime, timedelta, timezone

# Set test environment before importing main
import os
os.environ["ENV"] = "test"
os.environ["GCS_JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"
os.environ["VIDEO_URL"] = ""

from main import app
from security.auth import SECRET_KEY, ALGORITHM, Role


def create_test_token(role: Role = Role.ADMIN, user_id: str = "test-user") -> str:
    """Create a test JWT token with specified role."""
    payload = {
        "sub": user_id,
        "role": role.value,
        "exp": datetime.now(timezone.utc) + timedelta(hours=1)
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


@pytest.fixture
def client():
    """Create a test client for the FastAPI app."""
    return TestClient(app)


@pytest.fixture
def pilot_headers():
    """Headers with pilot token for authenticated requests."""
    token = create_test_token(Role.PILOT)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def observer_headers():
    """Headers with observer token for authenticated requests."""
    token = create_test_token(Role.OBSERVER)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers():
    """Headers with admin token for authenticated requests."""
    token = create_test_token(Role.ADMIN)
    return {"Authorization": f"Bearer {token}"}


class TestHealthEndpoints:
    """Test health and readiness endpoints."""

    def test_health_endpoint(self, client):
        """Test /health returns config summary."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert "env" in data
        assert "broadcast_hz" in data
        assert "relay_enabled" in data
        assert "video_enabled" in data
        assert "vps_enabled" in data
        assert "cors_origins" in data
        assert "logs_dir" in data

    def test_ready_endpoint_no_vehicles(self, client):
        """Test /ready returns 503 when no vehicles connected."""
        response = client.get("/ready")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "not_ready"
        assert data["vehicles"] == 0

    def test_state_endpoint(self, client):
        """Test /state returns empty telemetry when no vehicles."""
        response = client.get("/state")
        assert response.status_code == 200
        data = response.json()
        assert "_link" in data
        assert "_vehicles" in data
        assert "_vehicle_states" in data
        assert "_active" in data
        assert "_vehicle_count" in data
        assert data["_vehicle_count"] == 0


class TestCommandEndpoints:
    """Test command endpoints return proper errors when no MAVLink connection."""

    def test_arm_no_connection(self, client, pilot_headers):
        """POST /cmd/arm should fail gracefully without MAVLink."""
        response = client.post("/cmd/arm", headers=pilot_headers)
        assert response.status_code == 200  # Returns error in body, not HTTP error
        data = response.json()
        assert data["result"] == "error"
        assert "No active MAVLink connection" in data["error"]

    def test_disarm_no_connection(self, client, pilot_headers):
        """POST /cmd/disarm should fail gracefully without MAVLink."""
        response = client.post("/cmd/disarm", headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "error"
        assert "No active MAVLink connection" in data["error"]

    def test_takeoff_no_connection(self, client, pilot_headers):
        """POST /cmd/takeoff should fail gracefully without MAVLink."""
        response = client.post("/cmd/takeoff", json={"alt": 10.0}, headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "error"
        assert "No active MAVLink connection" in data["error"]

    def test_land_no_connection(self, client, pilot_headers):
        """POST /cmd/land should fail gracefully without MAVLink."""
        response = client.post("/cmd/land", headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "error"
        assert "No active MAVLink connection" in data["error"]

    def test_rtl_no_connection(self, client, pilot_headers):
        """POST /cmd/rtl should fail gracefully without MAVLink."""
        response = client.post("/cmd/rtl", headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "error"
        assert "No active MAVLink connection" in data["error"]

    def test_loiter_no_connection(self, client, pilot_headers):
        """POST /cmd/loiter should fail gracefully without MAVLink."""
        response = client.post("/cmd/loiter", json={"time": 30, "alt": 50}, headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "error"
        assert "No active MAVLink connection" in data["error"]

    def test_guided_goto_no_connection(self, client, pilot_headers):
        """POST /cmd/guided_goto should fail gracefully without MAVLink."""
        response = client.post("/cmd/guided_goto", json={"lat": 37.7749, "lon": -122.4194, "alt": 100}, headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "error"
        assert "No active MAVLink connection" in data["error"]

    def test_set_mode_no_connection(self, client, pilot_headers):
        """POST /cmd/set_mode should fail gracefully without MAVLink."""
        response = client.post("/cmd/set_mode", json={"mode": "GUIDED"}, headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "error"
        assert "No active MAVLink connection" in data["error"]


class TestConnectionEndpoints:
    """Test connection management endpoints."""

    def test_connect_auto(self, client, pilot_headers):
        """POST /connection/connect with 'auto' should enable auto-scan."""
        response = client.post("/connection/connect", json={"connection": "auto"}, headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "ok"
        assert data["auto"] is True

    def test_connect_manual(self, client, pilot_headers):
        """POST /connection/connect with specific connection string."""
        response = client.post("/connection/connect", json={"connection": "udpin:0.0.0.0:14550"}, headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "ok"
        assert data["auto"] is False

    def test_get_vehicles(self, client, pilot_headers):
        """GET /connection/vehicles should return empty list when no vehicles."""
        response = client.get("/connection/vehicles", headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert "active" in data
        assert "vehicles" in data

    def test_scan_candidates(self, client, pilot_headers):
        """GET /connection/scan should return available candidates."""
        response = client.get("/connection/scan", headers=pilot_headers)
        # Returns 503 if app loop not initialized (expected in test mode)
        assert response.status_code in (200, 503)
        if response.status_code == 200:
            data = response.json()
            assert "udp" in data
            assert "tcp" in data
            assert "serial" in data
            assert isinstance(data["udp"], list)
            assert isinstance(data["tcp"], list)
            assert isinstance(data["serial"], list)


class TestVideoEndpoints:
    """Test video feed endpoints."""

    def test_video_config_get(self, client, observer_headers):
        """GET /video/config should return current config."""
        response = client.get("/video/config", headers=observer_headers)
        assert response.status_code == 200
        data = response.json()
        assert "url" in data

    def test_video_config_post(self, client, pilot_headers):
        """POST /video/config should update URL."""
        response = client.post("/video/config", json={"url": "http://test:8080/stream"}, headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["result"] == "ok"
        assert data["url"] == "http://test:8080/stream"

    def test_video_feed_no_config(self, client, observer_headers, pilot_headers):
        """GET /video/feed should return 503 when no URL configured."""
        # Reset config first
        client.post("/video/config", json={"url": ""}, headers=pilot_headers)
        response = client.get("/video/feed", headers=observer_headers)
        assert response.status_code == 503
        data = response.json()
        assert "No video source configured" in data["detail"]


class TestLogEndpoints:
    """Test flight log endpoints."""

    def test_list_logs(self, client, pilot_headers):
        """GET /logs should return list of log files."""
        response = client.get("/logs", headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert "logs" in data
        assert isinstance(data["logs"], list)

    def test_download_nonexistent_log(self, client, pilot_headers):
        """GET /logs/{name} should return 404 for nonexistent file."""
        response = client.get("/logs/nonexistent.tlog", headers=pilot_headers)
        assert response.status_code == 404

    def test_delete_nonexistent_log(self, client, pilot_headers):
        """DELETE /logs/{name} should return 404 for nonexistent file."""
        response = client.delete("/logs/nonexistent.tlog", headers=pilot_headers)
        assert response.status_code == 404


class TestSecurity:
    """Test security configurations."""

    def test_cors_headers(self, client):
        """Test CORS headers are set correctly."""
        response = client.options("/health", headers={
            "Origin": "http://localhost:8001",
            "Access-Control-Request-Method": "GET"
        })
        # CORS middleware should handle OPTIONS
        assert response.status_code in (200, 204)

    def test_no_wildcard_cors(self, client):
        """Test that CORS doesn't allow wildcard origins in production config."""
        from config import config
        assert "*" not in config.cors.allowed_origins


class TestAuthEndpoints:
    """Test authentication endpoints."""

    def test_login_pilot(self, client):
        """POST /auth/token with pilot credentials should return token."""
        response = client.post("/auth/token", json={"username": "pilot", "password": "pilot123"})
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["role"] == "pilot"

    def test_login_admin(self, client):
        """POST /auth/token with admin credentials should return admin token."""
        response = client.post("/auth/token", json={"username": "admin", "password": "admin123"})
        assert response.status_code == 200
        data = response.json()
        assert data["role"] == "admin"

    def test_login_invalid_credentials(self, client):
        """POST /auth/token with wrong password should return 401."""
        response = client.post("/auth/token", json={"username": "pilot", "password": "wrong"})
        assert response.status_code == 401
        assert "Incorrect username or password" in response.json()["detail"]

    def test_login_nonexistent_user(self, client):
        """POST /auth/token with nonexistent user should return 401."""
        response = client.post("/auth/token", json={"username": "hacker", "password": "hacker123"})
        assert response.status_code == 401

    def test_get_me_authenticated(self, client, pilot_headers):
        """GET /auth/me with valid token should return user info."""
        response = client.get("/auth/me", headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert "username" in data
        assert "role" in data

    def test_get_me_unauthenticated(self, client):
        """GET /auth/me without token should return 401."""
        response = client.get("/auth/me")
        assert response.status_code == 401

    def test_refresh_token(self, client, pilot_headers):
        """POST /auth/refresh with valid token should return new token."""
        response = client.post("/auth/refresh", headers=pilot_headers)
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    def test_create_user_admin_only(self, client, pilot_headers):
        """POST /auth/users as pilot should return 403."""
        response = client.post("/auth/users", json={
            "username": "newuser", "password": "test123", "role": "observer"
        }, headers=pilot_headers)
        assert response.status_code == 403

    def test_create_user_admin(self, client, admin_headers):
        """POST /auth/users as admin should create new user."""
        response = client.post("/auth/users", json={
            "username": "newuser", "password": "test123", "role": "observer"
        }, headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "newuser"
        assert data["role"] == "observer"

    def test_list_users_admin(self, client, admin_headers):
        """GET /auth/users as admin should list all users."""
        response = client.get("/auth/users", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])