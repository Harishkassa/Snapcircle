"""Status codes that tell the client what really went wrong."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.security import HTTPAuthorizationCredentials

from src.db import redisconnection
from src.exception import JWTCreationfailedException, OTPRateLimitException, UserNotAuthenticated, UserNotFoundException
from src.services.v1 import auth_service


async def test_second_otp_during_cooldown_is_429(fake_redis):
    await redisconnection.save_otp_with_rate_limit(email_id="a@example.com", new_otp="123456")

    with pytest.raises(OTPRateLimitException) as error:
        await redisconnection.save_otp_with_rate_limit(email_id="a@example.com", new_otp="654321")

    assert error.value.status_code == 429


def test_failing_to_create_a_token_is_a_server_error():
    assert JWTCreationfailedException().status_code == 500


async def test_token_of_a_deleted_user_is_401(monkeypatch):
    monkeypatch.setattr(auth_service.redisconnection, "is_token_blacklisted", AsyncMock(return_value=False))
    monkeypatch.setattr(auth_service.JWTManager, "verify_token", staticmethod(lambda token: {"id": "gone"}))
    monkeypatch.setattr(auth_service, "UserRepository", lambda db: MagicMock(get_by_id=AsyncMock(side_effect=UserNotFoundException())))

    with pytest.raises(UserNotAuthenticated) as error:
        await auth_service.get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials="t"), db=MagicMock())

    assert error.value.status_code == 401
