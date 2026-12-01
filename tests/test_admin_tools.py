import asyncio
import types

import discord
import pytest
from TDTbot.cogs import admin_tools
from TDTbot.cogs.admin_tools import AdminTools


class FakeMessage:
    def __init__(self, channel, mid, content="", author=None, reference=None):
        self.channel, self.id, self.content = channel, mid, content
        self.author, self.reference = author, reference
        self.deleted = False
        self.reactions = []

    async def delete(self):
        self.deleted = True


class FakeChannel:
    def __init__(self, cid=10):
        self.id = cid
        self.messages = {}
        self.next_id = 100

    def add(self, content="", author=None):
        message = FakeMessage(self, self.next_id, content, author)
        self.messages[message.id] = message
        self.next_id += 1
        return message

    async def send(self, content, reference=None, mention_author=None):
        return self.add(content, author="the bot")

    async def fetch_message(self, mid):
        if mid not in self.messages or self.messages[mid].deleted:
            raise discord.NotFound(types.SimpleNamespace(status=404, reason="x"), "gone")
        return self.messages[mid]


class FakeCtx:
    def __init__(self, channel, reference=None):
        self.channel = channel
        self.message = types.SimpleNamespace(reference=reference)
        self.interaction = None  # a text command
        self.sent = []

    async def send(self, content=None, **kwargs):
        self.sent.append(content)


@pytest.fixture
def cog(monkeypatch):
    """AdminTools without its dbm file (a dict stands in for it) and without waiting"""
    cog = object.__new__(AdminTools)
    cog.bot = types.SimpleNamespace(user="the bot", command_prefix=["TDT$", "tdt$"])
    cog.stickies = {}
    cog._sticky_lock = asyncio.Lock()
    slept = []

    async def sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(admin_tools.asyncio, "sleep", sleep)
    cog.slept = slept
    return cog


async def make_sticky(cog, channel, text="read the rules"):
    await cog.sticky.callback(cog, FakeCtx(channel), text, channel)
    return list(channel.messages.values())[-1]


async def test_a_sticky_is_posted_and_remembered(cog):
    channel = FakeChannel()

    sticky = await make_sticky(cog, channel)

    assert sticky.content == "read the rules"
    assert cog.stickies == {channel.id: [sticky.id]}


async def test_a_new_message_moves_the_sticky_to_the_bottom(cog):
    channel = FakeChannel()
    sticky = await make_sticky(cog, channel)
    user_message = channel.add("hello", author="someone")

    await cog.on_message(user_message)

    (new_id,) = cog.stickies[channel.id]
    assert new_id != sticky.id
    assert channel.messages[new_id].content == "read the rules"
    assert sticky.deleted  # the old copy goes, or the channel fills up with copies
    assert cog.slept == []  # a normal message does not wait


async def test_the_sticky_itself_does_not_trigger_a_repost(cog):
    """Regression: the old copy's id was removed from the list instead of the new one's."""
    channel = FakeChannel()
    await make_sticky(cog, channel)
    cog.slept.clear()
    await cog.on_message(channel.add("hello", author="someone"))
    (current,) = cog.stickies[channel.id]

    await cog.on_message(channel.messages[current])  # the event for the reposted copy

    assert cog.stickies[channel.id] == [current]
    assert len(channel.messages) == 3  # original (deleted), the user's message, the reposted copy


async def test_bot_replies_and_commands_wait_before_the_repost(cog):
    channel = FakeChannel()
    await make_sticky(cog, channel)

    await cog.on_message(channel.add("an answer", author="the bot"))
    await cog.on_message(channel.add("TDT$something", author="someone"))

    assert cog.slept == [1, 1]  # asyncio.sleep: the old time.sleep blocked the whole bot


async def test_channels_without_stickies_are_left_alone(cog):
    other = FakeChannel(cid=11)

    await cog.on_message(other.add("hello", author="the bot"))

    assert cog.slept == [] and other.messages.keys() == {100}


async def test_a_deleted_sticky_is_forgotten(cog):
    channel = FakeChannel()
    sticky = await make_sticky(cog, channel)
    sticky.deleted = True

    await cog.on_message(channel.add("hello", author="someone"))

    assert channel.id not in cog.stickies


async def test_unsticky_by_reply_stops_the_reposting(cog):
    """Regression: unsticky called a method that does not exist."""
    channel = FakeChannel()
    sticky = await make_sticky(cog, channel)
    ctx = FakeCtx(channel, reference=types.SimpleNamespace(message_id=sticky.id, channel_id=channel.id))

    await cog.unsticky.callback(cog, ctx)

    assert cog.stickies == {}


async def test_unsticky_with_a_message_argument(cog):
    channel = FakeChannel()
    first = await make_sticky(cog, channel, "one")
    second = await make_sticky(cog, channel, "two")

    await cog.unsticky.callback(cog, FakeCtx(channel), first)

    assert cog.stickies == {channel.id: [second.id]}


async def test_unsticky_without_a_target_explains_itself(cog):
    ctx = FakeCtx(FakeChannel())

    await cog.unsticky.callback(cog, ctx)

    assert ctx.sent and "Reply" in ctx.sent[0]
