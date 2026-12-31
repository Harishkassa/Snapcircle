"""HTTP-level tests: who may download an event photo, and its small copy."""
import io
from uuid import uuid4

import httpx
import pytest_asyncio
from PIL import Image

from src.init import get_event_service
from src.main import app
from src.services.v1 import event_service as event_service_module
from src.services.v1 import get_current_user

PHOTO = b"\xff\xd8\xff fake jpeg bytes"


@pytest_asyncio.fixture
async def photo(fake_event_repo, create_test_event, fake_db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(event_service_module, "ALBUM_DIR", str(tmp_path))
    (tmp_path / "one.jpg").write_bytes(PHOTO)
    event = create_test_event
    row = await fake_event_repo.insert_event_photo(event.event_id, event.organizer_id, "static/albums/one.jpg", "jpg")
    await fake_db_session.commit()
    return row


@pytest_asyncio.fixture
async def get(fake_event_service):
    """get(user, event_id, photo_id) -> response, called as that user."""
    app.dependency_overrides[get_event_service] = lambda: fake_event_service

    async def _get(user, event_id, photo_id, **params):
        if user is not None:
            app.dependency_overrides[get_current_user] = lambda: user
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.get(f"/api/v1/events/{event_id}/photos/{photo_id}", params=params)

    yield _get
    app.dependency_overrides.clear()


async def test_organizer_can_download_any_photo(get, photo, create_test_event, create_test_user):
    response = await get(create_test_user, create_test_event.event_id, photo.event_photo_id)

    assert response.status_code == 200
    assert response.content == PHOTO
    assert response.headers["content-type"] == "image/jpeg"


async def test_member_can_download_only_photos_they_are_in(
    get, photo, create_test_event, create_test_user_2, fake_event_service, fake_event_repo, fake_db_session
):
    event, member = create_test_event, create_test_user_2
    await fake_event_service.join_event(user_id=member.user_id, code=event.code)
    await fake_db_session.commit()

    assert (await get(member, event.event_id, photo.event_photo_id)).status_code == 403

    await fake_event_repo.insert_detected_face(photo.event_photo_id, [0.1, 0.2] + [0.0] * 510, member.user_id)
    await fake_db_session.commit()

    assert (await get(member, event.event_id, photo.event_photo_id)).status_code == 200


async def test_non_member_cannot_download_even_if_matched(
    get, photo, create_test_event, create_test_user_2, fake_event_repo, fake_db_session
):
    await fake_event_repo.insert_detected_face(photo.event_photo_id, [0.1, 0.2] + [0.0] * 510, create_test_user_2.user_id)
    await fake_db_session.commit()

    assert (await get(create_test_user_2, create_test_event.event_id, photo.event_photo_id)).status_code == 403


async def test_missing_photo_or_event_is_404(get, photo, create_test_event, create_test_user):
    assert (await get(create_test_user, create_test_event.event_id, uuid4())).status_code == 404
    assert (await get(create_test_user, uuid4(), photo.event_photo_id)).status_code == 404


async def test_stored_path_cannot_leave_the_album_folder(
    get, photo, create_test_event, create_test_user, fake_db_session, tmp_path
):
    (tmp_path.parent / "secret.txt").write_text("secret")
    photo.photo_url = "../secret.txt"
    await fake_db_session.commit()

    assert (await get(create_test_user, create_test_event.event_id, photo.event_photo_id)).status_code == 404


async def test_download_needs_login(get, photo, create_test_event):
    assert (await get(None, create_test_event.event_id, photo.event_photo_id)).status_code == 401


async def test_thumbnail_is_a_small_upright_copy_of_the_whole_photo(
    get, photo, create_test_event, create_test_user, tmp_path
):
    exif = Image.Exif()
    exif[0x0112] = 6   # phone held upright: stored sideways, shown turned
    Image.new("RGB", (1600, 1200), "red").save(tmp_path / "one.jpg", exif=exif)
    original = (tmp_path / "one.jpg").read_bytes()

    first = await get(create_test_user, create_test_event.event_id, photo.event_photo_id, size="thumb")
    again = await get(create_test_user, create_test_event.event_id, photo.event_photo_id, size="thumb")

    assert first.status_code == 200
    assert Image.open(io.BytesIO(first.content)).size == (300, 400)
    assert again.content == first.content
    assert [p.name for p in (tmp_path / "thumbnails").iterdir()] == ["one.jpg"]
    assert (await get(create_test_user, create_test_event.event_id, photo.event_photo_id)).content == original


async def test_unreadable_photo_sends_the_original_as_thumbnail(get, photo, create_test_event, create_test_user):
    response = await get(create_test_user, create_test_event.event_id, photo.event_photo_id, size="thumb")

    assert response.status_code == 200
    assert response.content == PHOTO


async def test_thumbnail_follows_the_same_access_rules(
    get, photo, create_test_event, create_test_user, create_test_user_2
):
    event_id, photo_id = create_test_event.event_id, photo.event_photo_id

    assert (await get(None, event_id, photo_id, size="thumb")).status_code == 401
    assert (await get(create_test_user_2, event_id, photo_id, size="thumb")).status_code == 403
    assert (await get(create_test_user, event_id, photo_id, size="huge")).status_code == 422
