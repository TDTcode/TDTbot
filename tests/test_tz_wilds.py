import datetime

import pytz
from TDTbot.cogs import wilds

UTC = datetime.UTC
PACIFIC = pytz.timezone("US/Pacific")
DAY = datetime.timedelta(days=1)
SECOND = datetime.timedelta(seconds=1)


def pacific(*args):
    return PACIFIC.localize(datetime.datetime(*args))


def test_the_next_daily_time_is_just_after_local_midnight():
    assert wilds.next_time(DAY, tz=PACIFIC, now=pacific(2026, 7, 4, 15, 0)) == pacific(2026, 7, 5, 0, 0, 1)
    assert wilds.next_time(DAY, tz=PACIFIC, now=pacific(2026, 7, 4, 0, 0, 0)) == pacific(2026, 7, 5, 0, 0, 1)


def test_the_next_daily_time_follows_daylight_saving_changes():
    """Regression: the epoch was built with tzinfo=<pytz zone> (the LMT offset) and the arithmetic was done on
    aware times, so the result was off by 53 minutes, and by an hour in summer."""
    spring = wilds.next_time(DAY, tz=PACIFIC, now=pacific(2026, 3, 7, 12, 0))
    assert spring == pacific(2026, 3, 8, 0, 0, 1) and spring.astimezone(UTC).hour == 8  # PST
    next_day = wilds.next_time(DAY, tz=PACIFIC, now=pacific(2026, 3, 8, 12, 0))  # a 23 hour day
    assert next_day == pacific(2026, 3, 9, 0, 0, 1) and next_day.astimezone(UTC).hour == 7  # PDT
    fall = wilds.next_time(DAY, tz=PACIFIC, now=pacific(2026, 11, 1, 12, 0))  # a 25 hour day
    assert fall == pacific(2026, 11, 2, 0, 0, 1) and fall.astimezone(UTC).hour == 8  # PST


def test_the_result_is_aware_utc():
    result = wilds.next_time(DAY, tz=PACIFIC, now=pacific(2026, 7, 4, 15, 0))
    assert result.tzinfo is not None and result.utcoffset() == datetime.timedelta(0)


def test_the_next_time_from_the_clock_does_not_depend_on_the_host(host_tz):
    """Regression: the host's local clock was used as if it were the server timezone."""
    before = datetime.datetime.now(UTC)
    result = wilds.next_time(DAY, tz=PACIFIC)
    after = datetime.datetime.now(UTC)

    assert before < result <= after + DAY + SECOND
    local = result.astimezone(PACIFIC)
    assert (local.hour, local.minute, local.second) == (0, 0, 1)


def test_utc_is_the_default_zone():
    now = datetime.datetime(2026, 7, 4, 15, 30, tzinfo=UTC)
    assert wilds.next_time(DAY, now=now) == datetime.datetime(2026, 7, 5, 0, 0, 1, tzinfo=UTC)


def test_time_mod_is_the_wall_clock_distance_from_the_epoch():
    assert wilds.time_mod(pacific(2026, 7, 4, 15, 0), DAY) == datetime.timedelta(hours=15)
    epoch = datetime.datetime(2000, 1, 1, 7, tzinfo=UTC)  # 23:00 on December 31st 1999, Pacific (PST)
    assert wilds.time_mod(pacific(2026, 7, 4, 15, 0), DAY, epoch=epoch, tz=PACIFIC) == datetime.timedelta(hours=16)
