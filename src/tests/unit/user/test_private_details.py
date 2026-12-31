"""Nothing private leaks: other users' contact details, or internal error text."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.init import get_user_service
from src.main import app
from src.services.v1 import auth_service, get_current_user


@pytest.fixture
def people():
    def person(name, mobile):
        return SimpleNamespace(user_id=uuid4(), username=name, email_id=f"{name}@example.com", mobile_number=mobile,
                               role_name="User", profile_photo_id=None,
                               profile_photo=SimpleNamespace(uploaded_at=datetime(2026, 12, 31, 9, 41)))
    me, other = person("first_user", "9999999991"), person("other_user", "9999999992")
    found = {p.user_id: p for p in (me, other)}
    service = MagicMock(get_user=AsyncMock(side_effect=lambda user_id: found[user_id]))
    app.dependency_overrides.update({get_current_user: lambda: me, get_user_service: lambda: service})
    yield me, other
    app.dependency_overrides.clear()


def test_another_user_shows_only_id_and_username(test_client, people):
    _, other = people
    response = test_client.get(f"/api/v1/users/{other.user_id}")

    assert response.status_code == 200
    assert response.json() == {"user_id": str(other.user_id), "username": "other_user"}


def test_own_details_still_include_the_email(test_client, people):
    me, _ = people
    response = test_client.get(f"/api/v1/users/{me.user_id}")

    assert response.status_code == 200
    assert response.json()["email_id"] == "first_user@example.com"


def test_own_details_show_when_the_face_was_scanned(test_client, people):
    me, _ = people
    response = test_client.get(f"/api/v1/users/{me.user_id}")

    assert response.json()["last_scan"] == "2026-12-31T09:41:00Z"


def test_own_details_work_without_a_face_scan(test_client, people):
    me, _ = people
    me.profile_photo = None
    response = test_client.get(f"/api/v1/users/{me.user_id}")

    assert response.status_code == 200
    assert response.json()["last_scan"] is None


def test_unexpected_error_does_not_reach_the_client(test_client, monkeypatch):
    monkeypatch.setattr(auth_service.redisconnection, "is_token_blacklisted", AsyncMock(side_effect=RuntimeError("secret-host:5432")))
    response = test_client.get("/api/v1/events/joined", headers={"Authorization": "Bearer token"})

    assert response.status_code == 503
    assert "secret-host" not in response.text
