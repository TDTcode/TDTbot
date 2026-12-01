import types

import pytest
from TDTbot.botcore.storage import UserConfig
from TDTbot.cogs.direct_messages import DirectMessages


class FakeCtx:
    def __init__(self):
        self.sent = []
        self.message = types.SimpleNamespace(reference=None)

    async def send(self, content=None, **kwargs):
        self.sent.append(content)


class Person:
    def __init__(self, uid, name):
        self.id, self.name = uid, name

    def __str__(self):
        return self.name


@pytest.fixture
def cog(tmp_path):
    """A DirectMessages cog without its dbm file, with a user config in a temporary directory."""
    cog = object.__new__(DirectMessages)
    cog.bot = types.SimpleNamespace(user=Person(1, "bot"))
    config = UserConfig(1, directory=tmp_path)
    config["ignore"] = []
    cog._get_config = lambda user=None: config
    cog.tmp_path = tmp_path
    return cog


def saved_ignore_list(cog):
    """What a restarted bot would read back from disk"""
    return UserConfig(1, directory=cog.tmp_path)["ignore"]


async def test_ignore_dm_is_saved(cog):
    ctx = FakeCtx()

    await cog.ignore_dm.callback(cog, ctx, Person(42, "alice"))

    assert ctx.sent == ["Added alice to ignore list"]
    assert saved_ignore_list(cog) == [42]  # appending to the list in memory used to be lost on restart


async def test_ignoring_twice_is_reported_and_not_duplicated(cog):
    ctx = FakeCtx()

    await cog.ignore_dm.callback(cog, ctx, Person(42, "alice"))
    await cog.ignore_dm.callback(cog, ctx, Person(42, "alice"))

    assert ctx.sent[-1] == "alice already in ignore list"
    assert saved_ignore_list(cog) == [42]


async def test_unignore_dm_removes_and_saves(cog):
    ctx = FakeCtx()
    await cog.ignore_dm.callback(cog, ctx, Person(42, "alice"))
    await cog.ignore_dm.callback(cog, ctx, Person(43, "bob"))

    await cog.unignore_dm.callback(cog, ctx, Person(42, "alice"))

    assert ctx.sent[-1] == "Removed alice from ignore list"
    assert saved_ignore_list(cog) == [43]


async def test_unignore_dm_of_a_user_who_is_not_ignored_reports_it(cog):
    """Regression: list.remove raises ValueError, but the code caught KeyError."""
    ctx = FakeCtx()

    await cog.unignore_dm.callback(cog, ctx, Person(99, "carol"))

    assert ctx.sent == ["carol not in ignore list"]


async def test_ignore_list_shows_users_that_are_not_cached(cog):
    async def get_or_fetch_user(uid, guild=None, fallback=False):
        return Person(uid, "dave") if uid == 7 else (uid if fallback else None)

    cog.bot.get_or_fetch_user = get_or_fetch_user
    cog._get_config()["ignore"] = [7, 8]
    ctx = FakeCtx()

    await cog.dm_ignore_list.callback(cog, ctx)

    assert ctx.sent == ["```dave\n8```"]


def test_bot_reacted_looks_at_who_reacted():
    """Regression: the check was `self.bot.user in ()`, which is always false, so the bot answered twice."""
    mine = types.SimpleNamespace(emoji="✅", me=True)
    theirs = types.SimpleNamespace(emoji="✅", me=False)
    other = types.SimpleNamespace(emoji="🔥", me=True)

    assert DirectMessages._bot_reacted(types.SimpleNamespace(reactions=[mine]), "✅")
    assert not DirectMessages._bot_reacted(types.SimpleNamespace(reactions=[theirs]), "✅")
    assert not DirectMessages._bot_reacted(types.SimpleNamespace(reactions=[other]), "✅")
    assert not DirectMessages._bot_reacted(types.SimpleNamespace(reactions=[]), "✅")
