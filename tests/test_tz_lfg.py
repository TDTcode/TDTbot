import datetime
import types

import pytest
from TDTbot.cogs import lfg

UTC = datetime.UTC


@pytest.fixture
def pings(tmp_path):
    return lfg._ActivityFile(types.SimpleNamespace(), fn=str(tmp_path / "lfg.dbm"))


def message(uid, mid, created_at):
    return types.SimpleNamespace(author=types.SimpleNamespace(id=uid), id=mid, created_at=created_at)


def test_a_row_shows_the_time_in_the_server_timezone_whatever_the_host(host_tz, pings):
    """Regression: the timestamp was read as the host's local time and then called UTC."""
    row = [123, datetime.datetime(2026, 7, 4, 19, 30, tzinfo=UTC).timestamp()]  # 12:30 Pacific (PDT)

    text = pings._fmt_row(row)

    assert "2026-07-04 12:30:00-07:00" in text
    assert text.endswith("message ID: 123")


def test_pings_are_kept_and_saved(host_tz, pings):
    now = datetime.datetime.now(UTC)

    pings.update_pings(message(7, 1, now), [])
    pings.update_pings(message(7, 2, now), [])  # appending to the stored list was never saved

    assert [row[0] for row in pings[7]] == [1, 2]


def test_pings_older_than_90_days_are_dropped_whatever_the_host(host_tz, pings):
    """Regression: a naive UTC time's .timestamp() is read as local time (hours off), and the old rows were
    removed with `list.pop(<row>)`, which raises."""
    now = datetime.datetime.now(UTC)
    pings[7] = [
        [1, (now - datetime.timedelta(days=91)).timestamp()],
        [2, (now - datetime.timedelta(days=89, hours=23)).timestamp()],
    ]

    pings.update_pings(message(7, 3, now), [])

    assert [row[0] for row in pings[7]] == [2, 3]


def test_the_cutoff_is_exact_to_the_hour_in_a_zone_with_a_big_offset(host_tz, pings):
    now = datetime.datetime.now(UTC)
    just_inside = now - datetime.timedelta(days=90) + datetime.timedelta(minutes=30)
    just_outside = now - datetime.timedelta(days=90) - datetime.timedelta(minutes=30)
    pings[7] = [[1, just_outside.timestamp()], [2, just_inside.timestamp()]]

    pings._clear_old(7)

    assert [row[0] for row in pings[7]] == [2]
