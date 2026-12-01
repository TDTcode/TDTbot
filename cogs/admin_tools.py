import asyncio
import discord  # type: ignore
from discord.ext import commands  # type: ignore
import os
import logging
from ..botcore.cogs.admin_tools import AdminTools as _CoreAdminTools
from ..botcore.storage import PermaDict
from ..helpers import emotes_equal
from ..botcore.cog import slash_admin_only


logger = logging.getLogger('discord.' + __name__)
_dbm = os.path.split(os.path.split(os.path.realpath(__file__))[0])[0]
_dbm = os.path.join(_dbm, 'config', 'admin_tools_sticky.dbm')


class AdminTools(_CoreAdminTools, command_attrs={"hidden": True}):
    """The shared admin commands (reboot, speak), plus clear_rxn and sticky messages"""
    def __init__(self, bot):
        super().__init__(bot)
        self.stickies = PermaDict(_dbm)
        self._sticky_lock = asyncio.Lock()

    @commands.hybrid_command()
    @slash_admin_only
    async def clear_rxn(self, ctx, emote: str, msg_id: str = None, channel: str = None):
        """<emote> <message id (optional)> <channel (optional)>
        Clear all of the specified reaction for the message

        Can be used as a reply to a message, in this case:
        <message id> defaults to the message that's being replied to.
        <channel> defaults to the channel where this command was entered."""
        logger.info('clear_rxn: {}'.format(dict(ctx=ctx, emote=emote, msg_id=msg_id, channel=channel)))
        ref = None if ctx.interaction else ctx.message.reference
        try:
            emote = int(emote)
        except ValueError:
            pass
        if channel is not None:
            try:
                channel = int(channel)  # (slash commands cannot take ids as numbers: too big)
            except ValueError:
                channel = await commands.TextChannelConverter().convert(ctx, channel)
        if isinstance(channel, int):
            channel_id = channel
            channel = self.bot.find_channel(channel_id)
            if channel is None:
                channel = await self.bot.fetch_channel(channel_id)
        if channel is None:
            channel = ctx.channel
        msg = None
        if msg_id is not None:
            msg = await channel.fetch_message(int(msg_id))
        if msg is None and msg_id is None and ref:
            if hasattr(ref, 'resolved'):
                msg = ref.resolved
            else:
                channel = self.bot.find_channel(ref.channel_id)
                if channel is None:
                    channel = await self.bot.fetch_channel(ref.channel_id)
                if channel is None:
                    msg = ref
                else:
                    msg = await channel.fetch_message(ref.message_id)
        if not msg:
            raise ValueError("Cannot identify message.")
        rxns = [rxn for rxn in msg.reactions if emotes_equal(emote, rxn.emoji)]
        if rxns:
            await rxns[0].clear()

    def _add_sticky(self, msg):
        self.stickies[msg.channel.id] = self.stickies.get(msg.channel.id, []) + [msg.id]

    def _rm_sticky(self, message_id, channel_id):
        # the dbm file hands out copies: change the list and store it again
        ids = [i for i in self.stickies.get(channel_id, []) if i != message_id]
        if ids:
            self.stickies[channel_id] = ids
        elif channel_id in self.stickies:
            del self.stickies[channel_id]

    @commands.hybrid_command()
    @slash_admin_only
    async def sticky(self, ctx, message, channel: discord.TextChannel = None,
                     reply: discord.Message = None):
        """<message> <channel (optional)> <reply (optional)> - Make a sticky message (untested)"""
        if channel is None:
            channel = ctx.channel
        msg = await channel.send(message, reference=reply, mention_author=False)
        self._add_sticky(msg)

    @commands.hybrid_command(aliases=['wd40'])
    @slash_admin_only
    async def unsticky(self, ctx, message: discord.Message = None):
        """<message> - Remove a sticky message"""
        if message is not None:
            self._rm_sticky(message.id, message.channel.id)
            return
        ref = None if ctx.interaction else ctx.message.reference
        if ref is None:
            await ctx.send("Reply to the sticky message, or give its id or link.")
            return
        self._rm_sticky(ref.message_id, ref.channel_id)

    def _is_command(self, message):
        prefixes = self.bot.command_prefix
        if isinstance(prefixes, str):
            prefixes = [prefixes]
        return message.content.startswith(tuple(prefixes))

    @commands.Cog.listener()
    async def on_message(self, message):
        """Keep the sticky messages of a channel at the bottom, by posting them again"""
        channel = message.channel
        if channel.id not in self.stickies:
            return
        if message.author == self.bot.user or self._is_command(message):
            # let the command (or this bot's own reply) finish, so the sticky ends up below it
            await asyncio.sleep(1)
        async with self._sticky_lock:  # one repost at a time, or two quick messages would both repost
            ids = list(self.stickies.get(channel.id, []))
            if message.id in ids:
                return  # that is a sticky message itself
            for mid in ids:
                try:
                    old = await channel.fetch_message(mid)
                except discord.NotFound:
                    self._rm_sticky(mid, channel.id)
                    continue
                new = await channel.send(old.content, reference=old.reference, mention_author=False)
                self._rm_sticky(mid, channel.id)
                self._add_sticky(new)
                try:
                    await old.delete()
                except discord.HTTPException:
                    logger.info('Could not delete the old copy of sticky message {}'.format(mid))


async def setup(bot):
    cog = AdminTools(bot)
    await bot.add_cog(cog)
