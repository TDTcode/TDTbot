"""activity, fashion_contest and content used the deprecated naive utcnow(); aware times are used now."""

import datetime
import types

from TDTbot.cogs import activity, fashion_contest

UTC = datetime.UTC


async def test_members_without_messages_get_the_join_date_only_if_it_is_inside_the_searched_history(host_tz):
    """`oldest` started as a naive utcnow() and was compared with aware times (a TypeError that was swallowed when
    no message was found); it is aware now. Someone who joined after the oldest message we saw and never posted
    gets the join date; someone who joined before it is unknown (the epoch)."""
    now = datetime.datetime.now(UTC)
    days = datetime.timedelta
    newcomer = types.SimpleNamespace(id=1, joined_at=now - days(days=3))
    lurker = types.SimpleNamespace(id=2, joined_at=now - days(days=30))
    poster = types.SimpleNamespace(id=3, joined_at=now - days(days=60))
    posted = now - days(days=10)

    async def history(limit):
        yield types.SimpleNamespace(author=poster, created_at=posted)

    guild = types.SimpleNamespace(members=[newcomer, lurker, poster], channels=[types.SimpleNamespace(history=history)])
    cog = object.__new__(activity.Activity)
    cog._cached_search = None
    cog.bot = types.SimpleNamespace(tdt=lambda: guild)

    data = await cog._hist_search(limit=5, use_ids=True, save=False)

    assert data == {3: posted, 1: newcomer.joined_at, 2: activity._epoch}


class Channel:
    def __init__(self):
        self.fetched = 0

    async def fetch_message(self, mid):
        self.fetched += 1
        return f"message {mid}"


async def test_a_fashion_entry_refetches_its_message_only_after_dt_max(host_tz):
    channel = Channel()
    entry = fashion_contest._Entry(5, 6, types.SimpleNamespace(channel=channel))

    await entry.message()
    await entry.message()  # cached
    assert channel.fetched == 1

    entry._retrieved = datetime.datetime.now(UTC) - datetime.timedelta(seconds=10)
    await entry.message(dt_max=2.0)
    assert channel.fetched == 2
