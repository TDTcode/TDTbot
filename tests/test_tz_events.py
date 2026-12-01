import datetime
import types

import pytz
from TDTbot.cogs import events

UTC = datetime.UTC
PACIFIC = pytz.timezone("US/Pacific")


def make_event(when, from_hist=False):
    bot = types.SimpleNamespace(user="the bot", find_channel=lambda channel: "log channel")
    cog = types.SimpleNamespace(bot=bot, channel="events")
    message = types.SimpleNamespace(
        author="someone",
        id=1,
        channel="events",
        content=f"Who: everyone\nWhat: Raid night\nWhen: {when}\nBring snacks\nand friends",
    )
    return events._Event(message, cog, from_hist=from_hist)


def timestamp(delta):
    when = datetime.datetime.now(UTC) + delta
    return f"<t:{int(when.timestamp())}:F>"


def test_minutes_until_ignores_the_days_part_of_a_timedelta():
    """Regression: `.seconds // 60` of a negative or multi-day delta is nonsense."""
    now = datetime.datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    assert events._minutes_until(now + datetime.timedelta(minutes=90), now) == 90
    assert events._minutes_until(now + datetime.timedelta(days=2, minutes=5), now) == 2 * 1440 + 5
    assert events._minutes_until(now - datetime.timedelta(hours=3), now) == 0  # the event has started
    assert events._minutes_until(now.replace(tzinfo=None) + datetime.timedelta(minutes=30), now) == 30  # naive = UTC


def test_an_event_in_the_future_is_neither_past_nor_over(host_tz):
    event = make_event(timestamp(datetime.timedelta(hours=2)))

    assert event["datetime"] > datetime.datetime.now(UTC)
    assert not event.past()
    assert event.future_or_active()


def test_an_event_that_started_a_few_hours_ago_is_past_but_still_active(host_tz):
    event = make_event(timestamp(-datetime.timedelta(hours=2)))

    assert event.past()
    assert event.future_or_active(hours=6)
    assert not event.future_or_active(hours=1)


def test_the_unix_timestamp_of_an_event_is_exact(host_tz):
    event = make_event(timestamp(datetime.timedelta(hours=5)))

    assert event.unix_timestamp("F") == f"<t:{int(event['datetime'].timestamp())}:F>"
    assert abs(event["datetime"].timestamp() - (datetime.datetime.now(UTC).timestamp() + 5 * 3600)) < 5


def test_a_weekday_and_time_mean_the_server_timezone_whatever_the_host(host_tz):
    """'Friday 9pm' is 9pm Pacific on the next Friday, the same instant on every host."""
    event = make_event("Friday 9pm")

    local = event["datetime"].astimezone(PACIFIC)
    assert (local.weekday(), local.hour, local.minute) == (4, 21, 0)
    now = datetime.datetime.now(PACIFIC)
    assert now.date() <= local.date() <= now.date() + datetime.timedelta(days=7)


def test_the_abbreviation_hint_uses_the_time_of_the_event_not_the_hosts_now(host_tz):
    """'PST' is wrong for a summer event (it is PDT then); the old check used the host's clock as Pacific
    time, and could raise on a daylight-saving transition."""
    event = make_event("Friday 9pm PST")

    abbreviation = event["datetime"].astimezone(PACIFIC).tzname()
    assert bool(event._comments) == (abbreviation != "PST")
    if event._comments:
        assert abbreviation in event._comments[0]


class Channel:
    def __init__(self):
        self.after = None

    async def history(self, limit, after):
        self.after = after
        return
        yield  # pragma: no cover  (makes this an async generator)


async def test_the_history_window_is_aware_so_discord_does_not_read_it_as_local_time(host_tz):
    """discord.py reads a naive `after` as the host's local time."""
    event = make_event(timestamp(datetime.timedelta(hours=2)))
    event.log_channel = Channel()
    event.from_hist = False

    async def send(text):
        return text

    event.log_channel.send = send
    event.cog.bot.loop = None
    await event.record_log()

    assert event.log_channel.after.tzinfo is not None
    assert event.log_channel.after == event["datetime"] - datetime.timedelta(days=6, hours=23)
