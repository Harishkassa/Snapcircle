"""A success answer must mean that the data is already saved, not that it will be saved soon."""
import httpx
from fastapi.routing import APIRoute, iter_route_contexts
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.core import JWTManager
from src.db import db
from src.main import app
from src.models import EventParticipant


async def test_join_is_saved_before_the_answer_is_sent(
    fake_db_session, fake_redis, memory_limiter, monkeypatch, create_test_event, create_test_user_2
):
    event, member = create_test_event, create_test_user_2
    await fake_db_session.commit()
    new_session = async_sessionmaker(fake_db_session.bind, expire_on_commit=False)
    monkeypatch.setattr(db, "AsyncSessionLocal", new_session)
    saved = []

    async def watched_app(scope, receive, send):
        async def look_then_send(message):
            # Another connection sees only what is really saved at the moment the answer leaves
            if message["type"] == "http.response.start":
                async with new_session() as other:
                    row = await other.scalar(select(EventParticipant).where(
                        EventParticipant.event_id == event.event_id, EventParticipant.user_id == member.user_id))
                    saved.append(row is not None)
            await send(message)

        await app(scope, receive, look_then_send)

    token = JWTManager.create_access_token({"id": str(member.user_id)})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=watched_app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/events/join", json={"event_code": event.code}, headers={"Authorization": f"Bearer {token}"}
        )

    assert response.status_code == 200, response.text
    assert saved == [True]


def test_every_route_saves_before_it_answers():
    """Finds a new route or dependency that uses get_db without scope="function"."""
    def database_scopes(dependant):
        for child in dependant.dependencies:
            if child.call == db.get_db:
                yield child.scope
            yield from database_scopes(child)

    scopes = {
        f"{sorted(route.methods)} {route.path}": set(database_scopes(route.original_route.dependant))
        for route in iter_route_contexts(app.routes) if isinstance(route.original_route, APIRoute)
    }
    assert any(scopes.values()), "no route with a database session was found"
    assert {path: found for path, found in scopes.items() if found - {"function"}} == {}
