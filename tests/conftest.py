import time

import pytest

HOST_TIMEZONES = ["UTC", "America/New_York", "Asia/Kolkata", "Pacific/Auckland", "America/St_Johns"]


@pytest.fixture(params=HOST_TIMEZONES)
def host_tz(request, monkeypatch):
    """Run the test with the host (server) set to a timezone: half-hour offsets, both hemispheres' daylight saving.

    Convention in the bots: a naive datetime means naive UTC and the host's local time is never consulted,
    so every test using this fixture must give the same result in each of these zones."""
    if not hasattr(time, "tzset"):
        pytest.skip("needs time.tzset (not available on Windows)")
    monkeypatch.setenv("TZ", request.param)
    time.tzset()
    yield request.param
    monkeypatch.undo()
    time.tzset()
