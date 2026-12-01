"""The start-up of some cogs assumed the TDT guild: its name, its roles and its manual page. In another guild
(a test server) they raised from on_ready; they now cope, or say what is missing."""

import datetime
import logging
import types
from unittest import mock

from TDTbot.cogs import activity, auto_mod, welcome


class Role:
    def __init__(self, name, mention):
        self.name, self.mention = name, mention


def guild_with_roles(*roles):
    return types.SimpleNamespace(roles=list(roles), id=1)


def test_auto_mod_mentions_only_the_roles_that_exist():
    cog = auto_mod.AutoMod(types.SimpleNamespace(tdt=lambda: guild_with_roles(Role("Admin", "<@&1>"))))

    assert cog.mentions == "<@&1>"  # there is no "devoted" role: that used to raise AttributeError


def test_auto_mod_mentions_both_roles_when_both_exist():
    guild = guild_with_roles(Role("Admin", "<@&1>"), Role("Devoted", "<@&2>"))
    cog = auto_mod.AutoMod(types.SimpleNamespace(tdt=lambda: guild))

    assert cog.mentions == "<@&1> <@&2>"


async def test_clean_manual_page_without_a_manual_page_channel_logs_instead_of_raising(caplog):
    cog = object.__new__(welcome.Welcome)
    cog._manual_channel = None
    cog.bot = types.SimpleNamespace(find_channel=lambda channel: None)

    with caplog.at_level(logging.WARNING):
        await cog.clean_manual_page.callback(cog, types.SimpleNamespace(defer=mock.AsyncMock()))

    assert "manual page channel was not found" in caplog.text


async def test_activity_searches_the_home_guild_not_a_guild_called_the_dream_team():
    async def history(limit):
        yield types.SimpleNamespace(
            author=member, created_at=datetime.datetime(2026, 5, 1, tzinfo=datetime.UTC)
        )

    member = types.SimpleNamespace(id=7, joined_at=datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC))
    channel = types.SimpleNamespace(history=history)
    guild = types.SimpleNamespace(name="StellarServer", members=[member], channels=[channel])
    cog = object.__new__(activity.Activity)
    cog._cached_search = None
    cog.bot = types.SimpleNamespace(guilds=[guild], tdt=lambda: guild)

    data = await cog._hist_search(limit=10, use_ids=True, save=False)

    assert data == {7: datetime.datetime(2026, 5, 1, tzinfo=datetime.UTC)}
