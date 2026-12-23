"""HTTP-level tests: one event tells its members who the co-organizers are."""
import httpx
import pytest_asyncio

from src.init import get_event_service
from src.main import app
from src.services.v1 import get_current_user


@pytest_asyncio.fixture
async def get_event(fake_event_service):
    """get_event(user, event_id) -> response, called as that user."""
    app.dependency_overrides[get_event_service] = lambda: fake_event_service

    async def _get(user, event_id):
        app.dependency_overrides[get_current_user] = lambda: user
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.get(f"/api/v1/events/{event_id}")

    yield _get
    app.dependency_overrides.clear()


async def test_event_lists_its_co_organizers(
    get_event, create_test_event, create_test_user, create_test_user_2, fake_event_service, fake_db_session
):
    event, member = create_test_event, create_test_user_2
    await fake_event_service.join_event(user_id=member.user_id, code=event.code)
    await fake_db_session.commit()

    before = await get_event(member, event.event_id)
    assert before.status_code == 200
    assert before.json()["organizer_id"] == str(create_test_user.user_id)
    assert before.json()["co_organizer_ids"] == []

    await fake_event_service.add_co_organizer(event_id=event.event_id, user_id=member.user_id)
    await fake_db_session.commit()

    assert (await get_event(member, event.event_id)).json()["co_organizer_ids"] == [str(member.user_id)]


async def test_non_member_cannot_see_the_event(get_event, create_test_event, create_test_user_2):
    assert (await get_event(create_test_user_2, create_test_event.event_id)).status_code == 403
