import asyncio
import datetime
import pytz
import discord  # type: ignore # noqa: F401
from discord.ext import commands  # type: ignore
import logging
from .. import param
# from ..helpers import *
from ..async_helpers import admin_check, wait_until
from ..botcore.cog import slash_admin_only

logger = logging.getLogger('discord.' + __name__)

_mesome = param.users.mesome


def next_run(freq, offset, tz, now=None):
    """The next run (UTC, timezone-aware) of a task: `offset` after the start of the next day, week (Monday)
    or month, by the wall clock in `tz`. `now` defaults to the current time."""
    now = datetime.datetime.now(tz) if now is None else now.astimezone(tz)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    if freq == 'monthly':
        start = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
    elif freq == 'weekly':
        start = today + datetime.timedelta(days=7 - today.weekday())
    elif freq == 'daily':
        start = today + datetime.timedelta(days=1)
    else:
        raise ValueError('Invalid frequency')
    return tz.localize(start + offset).astimezone(pytz.utc)


class ChronTask:
    def __init__(self, cog, freq, offset, func, *args, context=True, **kwargs):
        self.cog = cog
        self.freq = freq.lower()
        if isinstance(offset, dict):
            offset = datetime.timedelta(**offset)
        self.offset = offset
        if isinstance(func, str):
            if '.' in func:
                cog, func = func.split('.')
                func = getattr(self.cog.bot.get_cog(cog), func)
            else:
                func = self.cog.bot.get_command(func)
        self.func = func
        self.args = list(args)
        self.kwargs = kwargs
        self.context = context
        self.tz = pytz.timezone(param.rc('timezone'))
        self._task = None

    def enroll(self):
        self._task = asyncio.create_task(self.proc())  # keep the reference, or the task can be collected

    def cancel(self):
        if self._task is not None:
            self._task.cancel()
            self._task = None

    async def proc(self):
        await wait_until(next_run(self.freq, self.offset, self.tz))
        try:
            args = self.args[:]
            if self.context and not (args and isinstance(args[0], commands.Context)):
                args.insert(0, await self.cog.manifest_context())
            await self.func(*args, **self.kwargs)
        except Exception:
            # one failed run must not end the schedule
            logger.exception('Chron task {} failed'.format(self.func))
        await asyncio.sleep(2)
        self.enroll()


class Chron(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._init = False
        self._channel = param.rc('chron_channel')
        self.tasks = [
            ChronTask(self, 'monthly', dict(hours=9), self.list_supporters),
            ChronTask(self, 'weekly', dict(hours=9, days=6), 'aar'),
        ]

    @property
    def channel(self):
        """Return channel and fetch it if needed"""
        if hasattr(self._channel, 'id'):
            return self._channel
        channel = self.bot.find_channel(self._channel)
        if channel:
            self._channel = channel
            return channel

    async def cog_check(self, ctx):
        """Don't allow everyone to access this cog"""
        return await admin_check(ctx)

    @commands.Cog.listener()
    async def on_ready(self):
        await asyncio.sleep(5)
        await self._async_init()

    async def _async_init(self):
        if self._init:
            return
        for task in self.tasks:
            task.enroll()
        self._init = True

    async def cog_unload(self):
        # otherwise a reload would leave the old tasks running next to the new ones (every post twice)
        for task in self.tasks:
            task.cancel()

    @commands.hybrid_command()
    @slash_admin_only
    async def monthly_task(self, ctx):
        pass

    async def list_supporters(self, ctx=None):
        """List all supporters"""
        mesome = await self.bot.get_or_fetch_user(_mesome)
        msg = await self.channel.send('{} Listing all supporters...'.format(mesome.mention))
        ctx = await self.bot.get_context(msg)
        await ctx.invoke(self.bot.get_command('list_supporters'))

    async def manifest_context(self, n=100):
        msg = None
        async for message in self.channel.history(limit=n):
            if message.author.id == self.bot.user.id:
                continue
            msg = message
            if await self.bot.is_owner(message.author):
                break
        if not msg:
            raise ValueError('No message found')
        return await self.bot.get_context(msg)


async def setup(bot):
    cog = Chron(bot)
    await bot.add_cog(cog)
