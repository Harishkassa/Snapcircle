"""A face found in an uploaded photo is matched to the closest registered member of that event."""
import pytest_asyncio

from src.models import ProfilePhoto
from src.utils import MATCH_THRESHOLD

REST = [0.0] * 508   # an embedding has 512 numbers
ME = [1.0, 0.0, 0.0, 0.0] + REST
ME_IN_PHOTO = [0.9, 0.3, 0.0, 0.0] + REST


@pytest_asyncio.fixture
async def user_with_face(create_test_user_2, fake_db_session):
    fake_db_session.add(ProfilePhoto(photo_url="static/me.jpg", photo_type="jpg", embedding=ME, user_id=create_test_user_2.user_id))
    await fake_db_session.commit()
    return create_test_user_2


async def test_a_face_is_matched_to_the_closest_member(fake_event_service, fake_event_repo, create_test_event, user_with_face):
    await fake_event_service.join_event(user_id=user_with_face.user_id, code=create_test_event.code)

    assert await fake_event_repo.find_matching_member(create_test_event.event_id, ME_IN_PHOTO, MATCH_THRESHOLD) == user_with_face.user_id


async def test_a_stranger_is_matched_to_nobody(fake_event_service, fake_event_repo, create_test_event, user_with_face):
    await fake_event_service.join_event(user_id=user_with_face.user_id, code=create_test_event.code)

    stranger = [0.0, 0.0, 0.0, 1.0] + REST
    assert await fake_event_repo.find_matching_member(create_test_event.event_id, stranger, MATCH_THRESHOLD) is None


async def test_the_threshold_is_a_similarity_not_a_distance(fake_event_service, fake_event_repo, create_test_event, user_with_face):
    await fake_event_service.join_event(user_id=user_with_face.user_id, code=create_test_event.code)

    # cosine similarity to ME is exactly 0.6, so the distance is 0.4
    face = [0.6, 0.0, 0.0, 0.8] + REST
    assert await fake_event_repo.find_matching_member(create_test_event.event_id, face, 0.59) == user_with_face.user_id
    assert await fake_event_repo.find_matching_member(create_test_event.event_id, face, 0.61) is None


async def test_people_outside_the_event_are_not_matched(fake_event_repo, create_test_event, user_with_face):
    assert await fake_event_repo.find_matching_member(create_test_event.event_id, ME_IN_PHOTO, MATCH_THRESHOLD) is None
