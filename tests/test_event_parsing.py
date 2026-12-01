"""Event posts in the events channel are parsed into events. The first two cases are real posts (Nov 29, 2026) with
the log lines the bot answered with; the parser must keep reading such posts the same way.

A post gives `Who:`, `What:` and `When:`; a weekday and time mean the next such day (today counts) in the server
timezone (US/Pacific) unless the post names a timezone. The parser looks at the clock for that, so the tests set it
to the moment each post was written."""

import datetime
import types

import pytest
import pytz
from TDTbot.cogs import events

UTC = datetime.UTC
EASTERN = pytz.timezone("US/Eastern")
PACIFIC = pytz.timezone("US/Pacific")
ROLE = "<@&878812130453905420>"  # @tdt peeps

JACKBOX = "\n".join(
    [
        "# Jackbox party pack . . . 12?!?",
        "What: The newest party pack wrapped up in a box for you to enjoy",
        f"Who: {ROLE}",
        "When: Friday @ 7 pm EST",
        "React with <:tdt_bruh:857429157508284453> if you are ready to WIN!!!",
    ]
)
AMONG_US = "\n".join(
    [
        "# among us night  #",
        "What: among us at night",
        f"Who: {ROLE}",
        "When: monday 7:00 CST",
        "React with 🔪 to draw and laugh hopefully",
    ]
)
JACKBOX_POSTED = EASTERN.localize(datetime.datetime(2026, 11, 29, 19, 23))  # Sunday evening
AMONG_US_POSTED = EASTERN.localize(datetime.datetime(2026, 11, 29, 21, 20))


def parse(monkeypatch, content, posted):
    """Parse a post as the bot would have at the moment `posted`."""

    class Frozen(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return posted.astimezone(tz) if tz else posted.astimezone(UTC).replace(tzinfo=None)

    shim = types.SimpleNamespace(**{k: getattr(datetime, k) for k in dir(datetime) if not k.startswith("_")})
    shim.datetime = Frozen
    monkeypatch.setattr(events, "datetime", shim)
    bot = types.SimpleNamespace(user="the bot", find_channel=lambda channel: "log channel")
    cog = types.SimpleNamespace(bot=bot, channel="events")
    message = types.SimpleNamespace(author="someone", id=1, channel="events", content=content)
    return events._Event(message, cog)


def shown(event, zone):
    """The event time as Discord shows the log line's <t:...:F> to a reader in `zone`"""
    return event["datetime"].astimezone(zone).strftime("%A, %B %-d, %Y at %-I:%M %p")


def test_the_jackbox_post(monkeypatch, host_tz):
    event = parse(monkeypatch, JACKBOX, JACKBOX_POSTED)

    assert event["name"] == "# Jackbox party pack . . . 12?!?"  # a post with a title line is named by it
    assert event["what"] == "The newest party pack wrapped up in a box for you to enjoy"
    assert event["who"] == ROLE
    assert event["when"] == "Friday @ 7 pm EST"
    assert event["enroll"] == "React with <:tdt_bruh:857429157508284453> if you are ready to WIN!!!"
    assert event["datetime"] == datetime.datetime(2026, 12, 5, 0, 0, tzinfo=UTC)  # Friday Dec 4, 7pm Eastern
    assert shown(event, EASTERN) == "Friday, December 4, 2026 at 7:00 PM"  # what the log line showed
    assert event.log_message == f'Event "# Jackbox party pack . . . 12?!?" registered for <t:{1796428800}:F>'
    assert event._comments == [] and event._error is None


def test_the_among_us_post(monkeypatch, host_tz):
    event = parse(monkeypatch, AMONG_US, AMONG_US_POSTED)

    assert event["name"] == "# among us night  #"
    assert event["what"] == "among us at night"
    assert event["who"] == ROLE
    assert event["when"] == "monday 7:00 CST"  # the colon inside the time is kept
    assert event["enroll"] == "React with 🔪 to draw and laugh hopefully"
    assert event["datetime"] == datetime.datetime(2026, 12, 1, 1, 0, tzinfo=UTC)  # Monday Nov 30, 7pm Central
    assert shown(event, EASTERN) == "Monday, November 30, 2026 at 8:00 PM"  # what the log line showed
    assert event.log_message == f'Event "# among us night  #" registered for <t:{1796086800}:F>'
    assert event._comments == [] and event._error is None


@pytest.mark.parametrize(
    ("when", "expected_utc"),
    [
        ("Friday @ 7 pm EST", datetime.datetime(2026, 12, 5, 0, 0)),
        ("friday 7pm est", datetime.datetime(2026, 12, 5, 0, 0)),
        ("Friday 7:00 PM EST", datetime.datetime(2026, 12, 5, 0, 0)),
        ("Friday 19:00 EST", datetime.datetime(2026, 12, 5, 0, 0)),
        ("Friday 7 EST", datetime.datetime(2026, 12, 5, 0, 0)),  # a bare 7 is the evening
        ("Friday 9 am EST", datetime.datetime(2026, 12, 4, 14, 0)),
        ("Friday morning 9 EST", datetime.datetime(2026, 12, 4, 14, 0)),
        ("Tuesday 10:30 am PST", datetime.datetime(2026, 12, 1, 18, 30)),
        ("Saturday 9 pm", datetime.datetime(2026, 12, 6, 5, 0)),  # no zone: the server's (Pacific)
        ("Sunday 8pm", datetime.datetime(2026, 11, 30, 4, 0)),  # posted on a Sunday: today counts
        ("Monday 7:00 CST", datetime.datetime(2026, 12, 1, 1, 0)),
    ],
)
def test_weekday_and_time_formats(monkeypatch, host_tz, when, expected_utc):
    content = f"Who: {ROLE}\nWhat: something\nWhen: {when}\nmore text"

    event = parse(monkeypatch, content, JACKBOX_POSTED)

    assert event["datetime"] == expected_utc.replace(tzinfo=UTC), when


def test_a_unix_timestamp_when_is_used_as_it_is(monkeypatch, host_tz):
    content = f"Who: {ROLE}\nWhat: something\nWhen: <t:1796428800:F>\nmore text"

    event = parse(monkeypatch, content, JACKBOX_POSTED)

    assert event["datetime"] == datetime.datetime(2026, 12, 5, 0, 0, tzinfo=UTC)


def test_a_post_without_a_title_is_named_by_what(monkeypatch):
    content = f"Who: {ROLE}\nWhat: Raid night\nWhen: Friday 9pm\nbring snacks"  # only four lines

    event = parse(monkeypatch, content, JACKBOX_POSTED)

    assert event["name"] == "Raid night"


@pytest.mark.parametrize("missing", ["Who", "What", "When"])
def test_a_post_missing_a_key_is_not_registered(monkeypatch, missing):
    lines = [line for line in JACKBOX.splitlines() if not line.startswith(missing + ":")]
    lines.append("one more line, so it still has enough lines")

    event = parse(monkeypatch, "\n".join(lines), JACKBOX_POSTED)

    assert not event


GENERIC_ERROR = "Event not registered. Unable to parse event.\nSorry, I'm not much smarter than Electro."


def test_a_post_whose_when_has_no_day_is_not_registered_and_the_poster_is_told_what_to_fix(monkeypatch):
    """The specific reason used to be overwritten by the generic message; it follows it in parentheses now."""
    content = f"Who: {ROLE}\nWhat: something\nWhen: sometime\nmore text"

    event = parse(monkeypatch, content, JACKBOX_POSTED)

    assert not event
    assert event._error == (
        GENERIC_ERROR + ' (I could not find a day of the week in the When line. Write it like "Friday 7pm EST".)'
    )


def test_a_post_whose_when_has_a_day_but_no_time_is_not_registered_and_the_poster_is_told_what_to_fix(monkeypatch):
    content = f"Who: {ROLE}\nWhat: something\nWhen: Friday\nmore text"

    event = parse(monkeypatch, content, JACKBOX_POSTED)

    assert not event
    assert event._error == (
        GENERIC_ERROR + ' (I could not find a time in the When line. Write it like "Friday 7pm EST".)'
    )


def test_the_reason_is_not_posted_for_events_read_from_the_history(monkeypatch):
    """Old posts that cannot be read are skipped silently, as before."""
    content = f"Who: {ROLE}\nWhat: something\nWhen: sometime\nmore text"
    posted = parse(monkeypatch, content, JACKBOX_POSTED)
    bot = types.SimpleNamespace(user="the bot", find_channel=lambda channel: "log channel")
    cog = types.SimpleNamespace(bot=bot, channel="events")
    message = types.SimpleNamespace(author="someone", id=1, channel="events", content=content)

    from_history = events._Event(message, cog, from_hist=True)

    assert posted._error and not from_history and from_history._error is None


async def test_the_error_is_sent_to_the_channel_with_the_reason(monkeypatch):
    content = f"Who: {ROLE}\nWhat: something\nWhen: sometime\nmore text"
    event = parse(monkeypatch, content, JACKBOX_POSTED)
    sent = []

    class Channel:
        async def send(self, text):
            sent.append(text)
            return text

    event.cog.bot.find_channel = lambda channel: channel
    await event.send_error(Channel())

    assert sent == [event._error] and sent[0].endswith("Write it like \"Friday 7pm EST\".)")


def test_the_bots_own_posts_are_ignored(monkeypatch):
    bot = types.SimpleNamespace(user="the bot", find_channel=lambda channel: "log channel")
    cog = types.SimpleNamespace(bot=bot, channel="events")
    message = types.SimpleNamespace(author="the bot", id=1, channel="events", content=JACKBOX)

    assert not events._Event(message, cog)
