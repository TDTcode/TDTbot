import types

import pytest
from TDTbot.cogs.debugging import Debugging


class FakeCtx:
    def __init__(self):
        self.sent = []

    async def send(self, content=None, **kwargs):
        self.sent.append(content)


def make_bot(extensions):
    reloaded = []

    async def reload_extension(name, **kwargs):
        # discord.py 2: nothing happens unless this coroutine is awaited
        reloaded.append(name)

    bot = types.SimpleNamespace(extensions=dict.fromkeys(extensions), reload_extension=reload_extension)
    return bot, reloaded


@pytest.mark.asyncio
async def test_reload_cogs_actually_reloads_every_extension():
    """Regression: reload_extension() was called but never awaited, so nothing was reloaded."""
    bot, reloaded = make_bot(['TDTbot.cogs.lore', 'TDTbot.cogs.roasts'])
    cog = Debugging(bot)
    ctx = FakeCtx()

    await cog.reload_cogs.callback(cog, ctx)

    assert reloaded == ['TDTbot.cogs.lore', 'TDTbot.cogs.roasts']
    assert ctx.sent == ['Reloading lore, roasts']


@pytest.mark.asyncio
async def test_reload_extension_command_takes_a_context_and_awaits():
    """Regression: the command had no `ctx` parameter and never awaited the reload."""
    bot, reloaded = make_bot([])
    cog = Debugging(bot)
    ctx = FakeCtx()

    await cog.reload_extension.callback(cog, ctx, 'TDTbot.cogs.lore')

    assert reloaded == ['TDTbot.cogs.lore']
    assert ctx.sent == ['Reloaded TDTbot.cogs.lore']
