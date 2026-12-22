"""Rate limits per IP on the HTTP routes and on the face-capture WebSocket. No database needed."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.api.v1.endpoints.user import face_capture
from src.init import get_event_service, get_user_service
from src.main import app
from src.services.v1 import get_current_user
from src.utils import WebSocketLimiter
from src.utils.file_validator import photos_file_validator

API = "/api/v1"
SOCKET = f"{API}/face_capture/ws/face-capture"
RESEND = f"{API}/users/auth/resend-otp/email"
EMAIL = {"json": {"email_id": "someone@example.com"}}


@pytest.fixture(autouse=True)
def fake_services(memory_limiter):
    user = SimpleNamespace(user_id=uuid4(), username="tester_01", role_name="User")
    users, events = MagicMock(), MagicMock()
    users.resend_otp_email = users.resend_otp_mobile = users.update_user_profile_photo = AsyncMock()
    users.refresh = AsyncMock(return_value=("token", user))
    events.join_event = AsyncMock()
    events.upload_multi_event_photos = AsyncMock(return_value={"message": "ok"})
    app.dependency_overrides.update({
        get_current_user: lambda: user, get_user_service: lambda: users,
        get_event_service: lambda: events, photos_file_validator: lambda: [],
    })
    yield
    app.dependency_overrides.clear()


@pytest.mark.parametrize("method, path, allowed, body", [
    ("POST", RESEND, 5, EMAIL),
    ("POST", f"{API}/users/auth/resend-otp/mobile", 5, EMAIL),
    ("PUT", f"{API}/users/profile-photo", 5, {"json": {"temp_face_id": str(uuid4())}}),
    ("POST", f"{API}/events/join", 10, {"json": {"event_code": "abcd-efgh-ijkl"}}),
    ("POST", f"{API}/events/{uuid4()}/photos", 10, {}),
    ("POST", f"{API}/users/auth/refresh", 20, {}),
])
def test_route_is_limited_per_minute(test_client, method, path, allowed, body):
    codes = [test_client.request(method, path, **body).status_code for _ in range(allowed + 1)]

    assert codes == [200] * allowed + [429]


def test_fake_forwarded_header_does_not_give_a_new_limit(test_client):
    codes = [test_client.post(RESEND, headers={"X-Forwarded-For": f"1.2.3.{i}"}, **EMAIL).status_code for i in range(6)]

    assert codes == [200] * 5 + [429]


def test_each_ip_has_its_own_limit():
    first, second = (TestClient(app, client=(ip, 5000)) for ip in ("10.0.0.1", "10.0.0.2"))
    for _ in range(6):
        blocked = first.post(RESEND, **EMAIL)

    assert blocked.status_code == 429
    assert second.post(RESEND, **EMAIL).status_code == 200


# ---------- WebSocket ----------

@pytest.fixture
def socket(monkeypatch, test_client):
    """socket(...) changes the limits; then connect with test_client."""
    def _set(rate="100/minute", max_open=10, **limits):
        values = {"MAX_FRAME_CHARS": 1000, "IDLE_SECONDS": 5, "MAX_SESSION_SECONDS": 5, **limits}
        monkeypatch.setattr(face_capture, "SOCKET_LIMITS", SimpleNamespace(**values))
        monkeypatch.setattr(face_capture, "socket_limiter", WebSocketLimiter("test", rate, max_open))
        return face_capture.socket_limiter
    return _set


def assert_refused(ws, text, code):
    assert text in ws.receive_json()["message"]
    with pytest.raises(WebSocketDisconnect) as closed:
        ws.receive_json()
    assert closed.value.code == code


def test_socket_limits_open_connections_and_frees_them(test_client, socket):
    slots = socket(max_open=1)
    with test_client.websocket_connect(SOCKET) as first:
        first.send_text("not json")
        assert first.receive_json()["message"] == "Invalid JSON"
        with test_client.websocket_connect(SOCKET) as second:
            assert_refused(second, "Too many", 1008)

    assert not slots.open
    with test_client.websocket_connect(SOCKET) as again:
        again.send_json(["not", "an", "object"])
        assert "Missing 'frame'" in again.receive_json()["message"]


def test_socket_limits_new_connections_even_with_fake_header(test_client, socket):
    slots = socket(rate="2/minute")
    for i in range(2):
        with test_client.websocket_connect(SOCKET, headers={"X-Forwarded-For": f"1.2.3.{i}"}) as ws:
            ws.send_text("x")
            ws.receive_json()
    with test_client.websocket_connect(SOCKET, headers={"X-Forwarded-For": "9.9.9.9"}) as ws:
        assert_refused(ws, "Too many", 1008)

    assert not slots.open


def test_socket_refuses_a_huge_frame(test_client, socket):
    socket()
    with test_client.websocket_connect(SOCKET) as ws:
        ws.send_text("x" * 1001)
        assert_refused(ws, "too large", 1009)


@pytest.mark.parametrize("limit", ["IDLE_SECONDS", "MAX_SESSION_SECONDS"])
def test_socket_closes_when_time_is_up(test_client, socket, limit):
    socket(**{limit: 0.2})
    with test_client.websocket_connect(SOCKET) as ws:
        assert_refused(ws, "timed out", 1008)
