from contextlib import asynccontextmanager
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException, Response
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.db.database_connection import db
from src.repository.user import UserRepository
from src.services.v1 import UserService


@pytest.fixture
def one_request(fake_db_session, monkeypatch):
    """A new session per call through the real get_db, so an error rolls back exactly as in the app."""
    monkeypatch.setattr(db, "AsyncSessionLocal", async_sessionmaker(fake_db_session.bind, expire_on_commit=False))
    return asynccontextmanager(db.get_db)


async def refresh(one_request, token: str) -> str:
    """Sends one refresh token and returns the new one from the cookie."""
    response = Response()
    async with one_request() as session:
        service = UserService(user_repo=UserRepository(session), email_service=MagicMock())
        await service.refresh(response, token)
    return response.headers["set-cookie"].split("=", 1)[1].split(";")[0]


async def test_reused_token_also_closes_the_newer_token(one_request, fake_db_session, create_test_user):
    await fake_db_session.commit()
    async with one_request() as session:
        token_a = await UserRepository(session).issue_refresh_token(create_test_user.user_id)
        other_login = await UserRepository(session).issue_refresh_token(create_test_user.user_id)

    token_b = await refresh(one_request, token_a)

    # A comes back a second time: likely theft
    with pytest.raises(HTTPException) as reused:
        await refresh(one_request, token_a)
    assert reused.value.status_code == 401

    # B is from the same login, so it must be closed too, even in a new request
    with pytest.raises(HTTPException) as newer:
        await refresh(one_request, token_b)
    assert newer.value.status_code == 401

    # Another login of the same user is a different family and keeps working
    assert await refresh(one_request, other_login)
