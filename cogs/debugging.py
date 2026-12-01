import logging

import discord  # type: ignore
from discord.ext import commands  # type: ignore

from ..async_helpers import split_send
from ..botcore.cog import slash_admin_only
from ..botcore.cogs.debugging import Debugging as _CoreDebugging

logger = logging.getLogger('discord.' + __name__)


class Debugging(_CoreDebugging, command_attrs={"hidden": True}):
    """The shared debugging commands, plus member_hist"""

    @commands.hybrid_command()
    @slash_admin_only
    async def member_hist(self, ctx, member: discord.Member = None):
        """<member (optional)> shows member history (past 10 entries)"""
        await ctx.defer()  # slash commands must answer within 3 s
        if member is None:
            member = ctx.author
        hist = [h async for h in member.history(limit=10)]
        if not hist:
            user = self.bot.get_user(member.id)
            hist = [h async for h in user.history(limit=10)]
        msg = '\n'.join(["Item {0:d}\n{1.content}".format(i + 1, m)
                         for i, m in enumerate(hist)])
        if not msg:
            msg = "No history available."
        logger.info(str(hist))
        await split_send(ctx, msg)


async def setup(bot):
    await bot.add_cog(Debugging(bot))
