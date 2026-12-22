"""Connections are closed at the right moment: at app shutdown and after each worker task."""
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.db.redis_connection import RedisConnection
from src.services.v1 import multiple_face_embed_service as worker


async def test_redis_disconnect_closes_client_and_pool():
    connection = RedisConnection()
    client = connection.redis_client = MagicMock(aclose=AsyncMock())

    await connection.disconnect()

    client.aclose.assert_awaited_once_with(close_connection_pool=True)
    assert connection.redis_client is None


async def test_redis_disconnect_without_connect_is_safe():
    await RedisConnection().disconnect()


@pytest.mark.parametrize("fails", [False, True])
async def test_worker_closes_database_pool_after_every_photo(monkeypatch, fails):
    engine = MagicMock(dispose=AsyncMock())
    monkeypatch.setattr(worker, "db_module", MagicMock(engine=engine))
    monkeypatch.setattr(worker, "_run_single", AsyncMock(side_effect=RuntimeError("boom") if fails else None, return_value="done"))

    if fails:
        with pytest.raises(RuntimeError):
            await worker._run_single_and_close_pool("u", "p", "e")
    else:
        assert await worker._run_single_and_close_pool("u", "p", "e") == "done"

    engine.dispose.assert_awaited_once()
