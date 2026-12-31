"""A member who joins after the upload is matched to the faces already saved for that event."""
import pytest_asyncio
from sqlalchemy import select

from src.models import DetectedFace, Event, ProfilePhoto

REST = [0.0] * 509   # an embedding has 512 numbers
ME = [1.0, 0.0, 0.0] + REST
ME_IN_PHOTO = [0.9, 0.3, 0.0] + REST
SOMEONE_ELSE = [0.0, 1.0, 0.0] + REST


@pytest_asyncio.fixture
async def add_face(fake_event_repo, fake_db_session):
    """add_face(event, embedding, matched_user_id) -> saves one photo with this face in it."""
    async def _add(event, embedding, matched_user_id=None):
        photo = await fake_event_repo.insert_event_photo(event.event_id, event.organizer_id, "static/albums/one.jpg", "jpg")
        await fake_event_repo.insert_detected_face(photo.event_photo_id, embedding, matched_user_id)
        await fake_db_session.commit()
        return photo
    return _add


@pytest_asyncio.fixture
async def member(create_test_user_2, fake_db_session):
    fake_db_session.add(ProfilePhoto(photo_url="static/me.jpg", photo_type="jpg", embedding=ME, user_id=create_test_user_2.user_id))
    await fake_db_session.commit()
    return create_test_user_2


async def test_late_joiner_gets_only_the_earlier_photos_they_are_in(
    fake_event_service, fake_event_repo, create_test_event, member, add_face
):
    mine = await add_face(create_test_event, ME_IN_PHOTO)
    other = await add_face(create_test_event, SOMEONE_ELSE)

    await fake_event_service.join_event(user_id=member.user_id, code=create_test_event.code)

    assert await fake_event_repo.is_user_in_photo(mine.event_photo_id, member.user_id) is True
    assert await fake_event_repo.is_user_in_photo(other.event_photo_id, member.user_id) is False


async def test_a_face_that_belongs_to_another_member_is_left_alone(
    fake_event_service, fake_event_repo, fake_db_session, create_test_event, member, add_face
):
    organizer_id = create_test_event.organizer_id
    photo = await add_face(create_test_event, ME_IN_PHOTO, organizer_id)

    await fake_event_service.join_event(user_id=member.user_id, code=create_test_event.code)

    matched = (await fake_db_session.scalars(
        select(DetectedFace.matched_user_id).where(DetectedFace.event_photo_id == photo.event_photo_id))).all()
    assert matched == [organizer_id]


async def test_photos_of_other_events_are_not_matched(
    fake_event_service, fake_event_repo, fake_db_session, create_test_event, member, add_face
):
    other_event = Event(event_name="Other", description="Another event", location="Surat", date=create_test_event.date,
                        code="zzzz-zzzz-zzzz", organizer_id=create_test_event.organizer_id)
    fake_db_session.add(other_event)
    await fake_db_session.commit()
    photo = await add_face(other_event, ME_IN_PHOTO)

    await fake_event_service.join_event(user_id=member.user_id, code=create_test_event.code)

    assert await fake_event_repo.is_user_in_photo(photo.event_photo_id, member.user_id) is False


async def test_member_without_a_face_can_still_join(fake_event_service, fake_event_read_repo, create_test_event, create_test_user_2, add_face):
    await add_face(create_test_event, SOMEONE_ELSE)

    await fake_event_service.join_event(user_id=create_test_user_2.user_id, code=create_test_event.code)

    members = await fake_event_read_repo.get_all_participants(event_id=create_test_event.event_id, skip=0, limit=10)
    assert create_test_user_2.user_id in [m.user_id for m in members]
