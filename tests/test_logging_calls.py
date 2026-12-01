"""Regression: two logging calls passed arguments without a format string, so formatting the record raised
TypeError ("not all arguments converted") whenever that log level was enabled."""

import logging
import types

from TDTbot.cogs import main as main_cog
from TDTbot.param import roles


def formatted(caplog):
    """Format every captured record the way a handler does (raises if a call has the wrong arguments)."""
    return [record.getMessage() for record in caplog.records]


async def test_parings_perms_logs_with_matching_arguments(caplog):
    caplog.set_level(logging.DEBUG)
    author = types.SimpleNamespace(top_role=types.SimpleNamespace(id=roles.admin))

    assert await main_cog._parings_perms(author=author) is True

    assert any("parings_perms_check" in message for message in formatted(caplog))


async def test_parings_perms_denies_other_roles(caplog):
    caplog.set_level(logging.DEBUG)
    author = types.SimpleNamespace(top_role=types.SimpleNamespace(id=roles.recruit))

    assert await main_cog._parings_perms(author=author) is False
    formatted(caplog)
