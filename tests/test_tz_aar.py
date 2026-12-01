import datetime
import types

import pytest
from TDTbot.cogs import aar

UTC = datetime.UTC


@pytest.mark.parametrize(
    ("utc_time", "sunday"),
    [
        (datetime.datetime(2026, 12, 6, 3, 0, tzinfo=UTC), False),  # Saturday 19:00 Pacific
        (datetime.datetime(2026, 12, 6, 12, 0, tzinfo=UTC), True),  # Sunday 04:00 Pacific
        (datetime.datetime(2026, 12, 7, 5, 0, tzinfo=UTC), True),  # Monday 05:00 UTC is still Sunday 21:00 Pacific
        (datetime.datetime(2026, 12, 7, 9, 0, tzinfo=UTC), False),  # Monday 01:00 Pacific
        (datetime.datetime(2026, 12, 7, 5, 0), True),  # a naive time means UTC
    ],
)
def test_sunday_is_the_servers_sunday_whatever_the_host_timezone(host_tz, utc_time, sunday):
    """Regression: `dt.today().weekday()` was the host's date, and pytz.utc.localize() raised on aware times."""
    assert aar._is_sunday(utc_time) is sunday


class Channel:
    id = 5

    def __init__(self):
        self.sent = []

    async def send(self, text):
        self.sent.append(text)


def message(created_at, channel_id=5, content="Mesome wants the AAR"):
    owner = object()
    return types.SimpleNamespace(
        channel=types.SimpleNamespace(id=channel_id),
        author=owner,
        guild=types.SimpleNamespace(owner=owner),
        content=content,
        created_at=created_at,
    )


async def test_an_aar_request_on_sunday_posts_once_a_day(host_tz):
    cog = object.__new__(aar.AAR)
    cog.channel_id = 5
    cog._last_post = None
    posted = []

    async def post(channel=None):
        posted.append(1)
        cog._last_post = datetime.datetime.now(UTC)

    cog._aar = post
    sunday = datetime.datetime(2026, 12, 6, 12, 0, tzinfo=UTC)

    await cog.on_message(message(sunday))
    await cog.on_message(message(sunday))  # within a day of the last post

    assert posted == [1]


async def test_an_aar_request_on_another_day_is_ignored(host_tz):
    cog = object.__new__(aar.AAR)
    cog.channel_id = 5
    cog._last_post = None
    cog._aar = lambda channel=None: pytest.fail("posted on a Tuesday")

    await cog.on_message(message(datetime.datetime(2026, 12, 8, 12, 0, tzinfo=UTC)))
