"""HTTP-level tests: what the event list and the event page need (details, group photo, progress)."""
import io
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from PIL import Image

from src.init import get_event_service
from src.main import app
from src.services.v1 import event_service as event_service_module
from src.services.v1 import get_current_user


# autouse: runs before create_test_event, so its group photo is saved in the temporary folder
@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setattr(event_service_module, "GROUP_PHOTO_DIR", str(tmp_path / "group"))
    monkeypatch.setattr(event_service_module, "ALBUM_DIR", str(tmp_path / "albums"))
    return tmp_path


@pytest_asyncio.fixture
async def get(fake_event_service):
    """get(user, path) -> response, called as that user."""
    app.dependency_overrides[get_event_service] = lambda: fake_event_service

    async def _get(user, path, **params):
        if user is not None:
            app.dependency_overrides[get_current_user] = lambda: user
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.get(f"/api/v1/events/{path}", params=params)

    yield _get
    app.dependency_overrides.clear()


async def test_joined_events_have_what_a_card_shows(get, create_test_event, create_test_user, fake_db_session):
    await fake_db_session.commit()
    response = await get(create_test_user, "joined")

    assert response.status_code == 200
    [event] = response.json()
    assert event["event_id"] == str(create_test_event.event_id)
    assert event["location"] == "Delhi"
    assert event["date"].startswith("2025-12-12")


async def test_event_counts_the_photos_the_worker_finished(
    get, create_test_event, create_test_user, fake_event_repo, fake_db_session
):
    event_id, user = create_test_event.event_id, create_test_user
    await fake_db_session.commit()
    assert (await get(user, event_id)).json()["total_media"] == 0

    await fake_event_repo.insert_event_photo(event_id, user.user_id, "static/albums/one.jpg", "jpg")
    await fake_db_session.commit()
    await fake_db_session.refresh(create_test_event)   # a real request reads it with a new session

    assert (await get(user, event_id)).json()["total_media"] == 1


async def test_only_members_can_see_the_group_photo(
    get, create_test_event, create_test_user, create_test_user_2, fake_event_service, fake_db_session
):
    event, member = create_test_event, create_test_user_2
    path = f"{event.event_id}/group-photo"
    code = event.code
    await fake_db_session.commit()

    assert (await get(None, path)).status_code == 401
    assert (await get(member, path)).status_code == 403

    await fake_event_service.join_event(user_id=member.user_id, code=code)
    await fake_db_session.commit()

    response = await get(member, path)
    assert response.status_code == 200
    assert response.content == b"fake image bytes"


async def test_group_photo_has_a_small_copy(get, create_test_event, create_test_user, folders, fake_db_session):
    Image.new("RGB", (1600, 1200), "red").save(folders / "group" / f"{create_test_event.code}.jpg")
    await fake_db_session.commit()

    response = await get(create_test_user, f"{create_test_event.event_id}/group-photo", size="thumb")

    assert response.status_code == 200
    assert Image.open(io.BytesIO(response.content)).size == (400, 300)


async def test_missing_group_photo_is_404(get, create_test_event, create_test_user, folders, fake_db_session):
    (folders / "group" / f"{create_test_event.code}.jpg").unlink()
    await fake_db_session.commit()

    assert (await get(create_test_user, f"{create_test_event.event_id}/group-photo")).status_code == 404
    assert (await get(create_test_user, f"{uuid4()}/group-photo")).status_code == 404
