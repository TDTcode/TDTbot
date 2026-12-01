import asyncio
import datetime
import time
import types

import pytest
import pytz
from discord.ext import commands
from TDTbot.cogs import chron

PACIFIC = pytz.timezone("US/Pacific")
UTC = pytz.utc


def at(year, month, day, hour=0, minute=0, tz=UTC):
    return tz.localize(datetime.datetime(year, month, day, hour, minute))


def test_monthly_in_december_goes_to_january():
    """Regression: dt.replace(month=dt.month + 1) raised ValueError in December."""
    now = at(2026, 12, 15, 12, tz=PACIFIC)
    nxt = chron.next_run("monthly", datetime.timedelta(hours=9), PACIFIC, now=now)
    assert nxt == at(2027, 1, 1, 9, tz=PACIFIC)


def test_monthly_is_the_first_of_next_month_whatever_the_month_length():
    offset = datetime.timedelta(hours=9)
    for now, expected in [
        (at(2026, 1, 31, 23, 59, PACIFIC), at(2026, 2, 1, 9, tz=PACIFIC)),
        (at(2026, 2, 28, 10, tz=PACIFIC), at(2026, 3, 1, 9, tz=PACIFIC)),
        (at(2026, 11, 30, 10, tz=PACIFIC), at(2026, 12, 1, 9, tz=PACIFIC)),
    ]:
        assert chron.next_run("monthly", offset, PACIFIC, now=now) == expected


def test_weekly_runs_on_a_monday_plus_offset():
    # 2026-11-30 is a Monday, so the next start of a week is 2026-12-07
    offset = datetime.timedelta(hours=9, days=6)
    nxt = chron.next_run("weekly", offset, PACIFIC, now=at(2026, 11, 30, 12, tz=PACIFIC))
    assert nxt == at(2026, 12, 13, 9, tz=PACIFIC)
    assert nxt.astimezone(PACIFIC).weekday() == 6  # the following Sunday


def test_daily_runs_tomorrow_plus_offset():
    nxt = chron.next_run("daily", datetime.timedelta(hours=1), PACIFIC, now=at(2026, 3, 7, 23, tz=PACIFIC))
    assert nxt == at(2026, 3, 8, 1, tz=PACIFIC)


def test_the_wall_clock_in_the_timezone_is_kept_across_daylight_saving():
    # US/Pacific springs forward on 2026-03-08: 09:00 local is 17:00 UTC before it and 16:00 UTC after it
    offset = datetime.timedelta(hours=9)
    before = chron.next_run("daily", offset, PACIFIC, now=at(2026, 3, 6, 12, tz=PACIFIC))
    after = chron.next_run("daily", offset, PACIFIC, now=at(2026, 3, 8, 12, tz=PACIFIC))
    assert before.hour == 17 and after.hour == 16


def test_an_unknown_frequency_is_an_error():
    with pytest.raises(ValueError):
        chron.next_run("hourly", datetime.timedelta(), PACIFIC)


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="needs time.tzset")
@pytest.mark.parametrize("host", ["UTC", "Asia/Kolkata", "Pacific/Auckland", "America/St_Johns"])
def test_the_next_run_does_not_depend_on_the_host_timezone(host, monkeypatch):
    """The old code took the host's local clock and called it Pacific time."""
    monkeypatch.setenv("TZ", host)
    time.tzset()
    try:
        now = at(2026, 6, 10, 18, tz=UTC)
        nxt = chron.next_run("daily", datetime.timedelta(hours=9), PACIFIC, now=now)
    finally:
        monkeypatch.undo()
        time.tzset()
    # 18:00 UTC is 11:00 Pacific on the 10th; the next 09:00 Pacific is on the 11th = 16:00 UTC
    assert nxt == at(2026, 6, 11, 16, tz=UTC)


class FakeCog:
    def __init__(self):
        self.bot = types.SimpleNamespace(get_command=lambda name: None)
        self.contexts = 0

    async def manifest_context(self):
        self.contexts += 1
        return types.SimpleNamespace(marker="context")


def make_task(func, *args, **kwargs):
    task = chron.ChronTask(FakeCog(), "weekly", {"hours": 9}, func, *args, **kwargs)
    task.reenrolled = 0
    task.enroll = lambda: setattr(task, "reenrolled", task.reenrolled + 1)
    return task


@pytest.fixture
def no_waiting(monkeypatch):
    waited = []

    async def wait_until(dt):
        waited.append(dt)

    async def sleep(seconds):
        pass

    monkeypatch.setattr(chron, "wait_until", wait_until)
    monkeypatch.setattr(chron.asyncio, "sleep", sleep)
    return waited


async def test_a_task_waits_then_calls_the_function_with_a_context_and_enrolls_again(no_waiting):
    """Regression: the arguments were passed as one list, and a coroutine that was not awaited was called."""
    calls = []

    async def func(ctx, extra, key=None):
        calls.append((ctx.marker, extra, key))

    task = make_task(func, context=True)
    task.args = ["extra"]
    task.kwargs = {"key": "value"}

    await task.proc()

    assert calls == [("context", "extra", "value")]
    assert len(no_waiting) == 1 and no_waiting[0].tzinfo is not None
    assert task.reenrolled == 1


async def test_a_context_that_is_already_given_is_not_replaced(no_waiting):
    given = type("Ctx", (commands.Context,), {"__init__": lambda self: None, "marker": "given"})()
    seen = []

    async def func(ctx):
        seen.append(ctx.marker)

    task = make_task(func, given)

    await task.proc()

    assert seen == ["given"] and task.cog.contexts == 0


async def test_a_task_without_context_gets_none(no_waiting):
    seen = []

    async def func(*args):
        seen.append(args)

    await make_task(func, context=False).proc()

    assert seen == [()]


async def test_a_failing_run_does_not_end_the_schedule(no_waiting, caplog):
    async def func(ctx):
        raise RuntimeError("boom")

    task = make_task(func)

    await task.proc()

    assert task.reenrolled == 1
    assert "failed" in caplog.text


async def test_cancel_stops_a_waiting_task():
    task = chron.ChronTask(FakeCog(), "daily", {}, lambda *a: None, context=False)
    task._task = asyncio.ensure_future(asyncio.sleep(60))

    task.cancel()
    await asyncio.sleep(0)

    assert task._task is None


async def test_unloading_the_cog_cancels_its_tasks():
    cog = object.__new__(chron.Chron)
    cancelled = []
    cog.tasks = [types.SimpleNamespace(cancel=lambda: cancelled.append(1)) for _ in range(2)]

    await cog.cog_unload()

    assert cancelled == [1, 1]


async def test_list_supporters_posts_and_runs_the_command():
    posted, invoked = [], []

    class Channel:
        id = 1

        async def send(self, text):
            posted.append(text)
            return "message"

    class Ctx:
        async def invoke(self, command):
            invoked.append(command)

    async def get_or_fetch_user(uid):
        return types.SimpleNamespace(mention="<@1>")

    async def get_context(message):
        assert message == "message"
        return Ctx()

    cog = object.__new__(chron.Chron)
    cog._channel = Channel()
    cog.bot = types.SimpleNamespace(
        get_or_fetch_user=get_or_fetch_user, get_context=get_context, get_command=lambda name: "the command"
    )

    await cog.list_supporters(None)

    assert posted == ["<@1> Listing all supporters..."] and invoked == ["the command"]
