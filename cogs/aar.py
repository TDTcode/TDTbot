import datetime
import discord  # type: ignore # noqa: F401
from discord.ext import commands  # type: ignore
import logging
import pytz
from ..async_helpers import git_log
from ..helpers import localize
from .. import param

logger = logging.getLogger('discord.' + __name__)
_tz = pytz.timezone(param.rc('timezone'))
_day = datetime.timedelta(days=1)


def _is_sunday(created_at):
    """Is this time (aware, or naive meaning UTC) a Sunday in the server timezone?"""
    return localize(created_at).astimezone(_tz).weekday() == 6


class AAR(commands.Cog):
    """Cog designed to handel Stellar's AAR, cause he's lazy"""
    channel_id = param.channels.bounty_board

    def __init__(self, bot):
        self.bot = bot
        self._last_post = None
        self._channel = None

    @property
    def channel(self):
        if self._channel is None:
            self._channel = self.bot.find_channel(self.channel_id)
        return self._channel

    async def _aar(self, channel=None):
        channel = self.channel if channel is None else channel
        await channel.send("Stellar's AAR:")
        await git_log(channel, self.bot.git)
        self._last_post = datetime.datetime.now(datetime.UTC)

    @commands.hybrid_command()
    async def aar(self, ctx):
        """Post Stellar's AAR"""
        await ctx.defer()  # slash commands must answer within 3 s
        await self._aar(ctx.channel)

    @commands.Cog.listener()
    async def on_message(self, message):
        """Parse messages for Mesome asking for AARs"""
        # if not devoted_chat channel
        if message.channel.id != self.channel_id:
            return
        # if not Mesome, return
        try:
            if message.author != message.guild.owner:
                return
        except AttributeError:
            return
        if 'aar' not in message.content.lower():
            return
        # if we posted an AAR in the last day, return
        if self._last_post is not None:
            if datetime.datetime.now(datetime.UTC) - self._last_post < _day:
                return
        # if it is not sunday (in the server timezone) return
        if not _is_sunday(message.created_at):
            return
        # Now it is time to print Stellar's AAR
        await self._aar()


async def setup(bot):
    cog = AAR(bot)
    await bot.add_cog(cog)
