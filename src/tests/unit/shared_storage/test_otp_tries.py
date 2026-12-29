import asyncio

import pytest

from src.core import settings
from src.db import redisconnection
from src.exception import InvalidOTPException, OTPExpiredException
from src.tests.conftest import fake_redis

EMAIL = "someone@example.com"
OTP = "124587"
WRONG = "000000"


async def wrong_tries(count):
    for _ in range(count):
        with pytest.raises(InvalidOTPException):
            await redisconnection.otp_verification_by_email(EMAIL, WRONG)


async def test_right_otp_works_on_the_last_try(fake_redis):
    await redisconnection.store_otp(EMAIL, OTP)
    await wrong_tries(settings.OTP_MAX_TRIES - 1)

    assert await redisconnection.otp_verification_by_email(EMAIL, OTP) is True


async def test_otp_is_deleted_after_too_many_wrong_tries(fake_redis):
    await redisconnection.store_otp(EMAIL, OTP)
    await wrong_tries(settings.OTP_MAX_TRIES)

    with pytest.raises(OTPExpiredException):   # even the right OTP is refused now
        await redisconnection.otp_verification_by_email(EMAIL, OTP)


async def test_new_otp_starts_with_all_its_tries(fake_redis):
    await redisconnection.store_otp(EMAIL, OTP)
    await wrong_tries(settings.OTP_MAX_TRIES - 1)
    await redisconnection.store_otp(EMAIL, "654321")
    await wrong_tries(settings.OTP_MAX_TRIES - 1)

    assert await redisconnection.otp_verification_by_email(EMAIL, "654321") is True


async def test_wrong_tries_do_not_touch_another_account(fake_redis):
    await redisconnection.store_otp(EMAIL, OTP)
    await redisconnection.store_otp("other@example.com", OTP)
    await wrong_tries(settings.OTP_MAX_TRIES)

    assert await redisconnection.otp_verification_by_email("other@example.com", OTP) is True


async def test_guesses_at_the_same_moment_share_one_limit(fake_redis):
    await redisconnection.store_otp(EMAIL, OTP)

    results = await asyncio.gather(
        *(redisconnection.otp_verification_by_email(EMAIL, WRONG) for _ in range(20)), return_exceptions=True
    )

    checked = [r for r in results if isinstance(r, InvalidOTPException)]
    assert len(checked) <= settings.OTP_MAX_TRIES
    assert len(checked) + sum(isinstance(r, OTPExpiredException) for r in results) == 20


@pytest.mark.parametrize("first, second", [("mobile", "email"), ("email", "mobile")])
async def test_only_the_newest_otp_works_after_switching_channel(fake_redis, first, second):
    await redisconnection.store_otp(EMAIL, OTP, first)
    await redisconnection.store_otp(EMAIL, "654321", second)

    with pytest.raises(InvalidOTPException):
        await redisconnection.otp_verification_by_email(EMAIL, OTP)
    assert await redisconnection.otp_verification_by_email(EMAIL, "654321") is True
