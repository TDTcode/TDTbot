import datetime

import pytest
import pytz
from TDTbot.cogs import trick_or_treat as tot

UTC = datetime.UTC
PACIFIC = pytz.timezone("US/Pacific")


def test_the_game_runs_from_midnight_october_1st_to_midnight_november_1st_pacific_time():
    """Regression: datetime(..., tzinfo=<pytz zone>) uses the zone's LMT offset (-7:53), 53 minutes off."""
    assert tot._start_time == PACIFIC.localize(datetime.datetime(tot.iyear, 10, 1))
    assert tot._stop_time == PACIFIC.localize(datetime.datetime(tot.iyear, 11, 1))
    assert tot._start_time.utcoffset() == datetime.timedelta(hours=-7)  # PDT
    assert tot._start_time.astimezone(UTC) == datetime.datetime(tot.iyear, 10, 1, 7, 0, tzinfo=UTC)


def test_before_start_compares_aware_times(host_tz, monkeypatch):
    """Regression: it compared the naive local time with the aware start time, which raises TypeError."""
    now = datetime.datetime.now(UTC)
    monkeypatch.setattr(tot, "_start_time", now + datetime.timedelta(days=3))
    assert tot.TrickOrTreat._before_start() is True
    monkeypatch.setattr(tot, "_start_time", now - datetime.timedelta(days=3))
    assert tot.TrickOrTreat._before_start() is False


@pytest.mark.skipif(tot.moon is None, reason="ephem is not installed")
def test_the_moon_phase_does_not_depend_on_the_host_timezone(host_tz):
    """ephem reads a datetime as UTC; a naive local time put the phase off by the host's UTC offset."""
    new_moon = tot.ephem.next_new_moon("2026/11/1").datetime().replace(tzinfo=UTC)
    moment = new_moon + datetime.timedelta(hours=1)  # (at the instant itself the phase wraps from 1 to 0)

    phase = tot.get_phase(moment)

    assert phase == pytest.approx(tot.get_phase(moment.astimezone(PACIFIC)), abs=1e-9)
    assert phase == pytest.approx(tot.get_phase(moment.replace(tzinfo=None)), abs=1e-9)  # naive means UTC
    assert min(phase, 1 - phase) < 0.01  # a new moon is phase 0 (or 1)
