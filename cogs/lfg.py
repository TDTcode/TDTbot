import discord  # type: ignore # noqa: F401
from discord.ext import commands  # type: ignore
import asyncio
import datetime
import pytz
import logging
import os
from .. import param
from ..botcore.storage import IntPermaDict
from ..param import channels
from ..helpers import find_role
from ..async_helpers import admin_check, split_send
from ..botcore.cog import slash_admin_only


logger = logging.getLogger('discord.' + __name__)
_dbm = os.path.split(os.path.split(os.path.realpath(__file__))[0])[0]
_dbm = os.path.join(_dbm, 'config', 'lfg.dbm')
_tmax = datetime.timedelta(days=90)
_role2emoji = param.role2emoji
_tz = pytz.timezone(param.rc('timezone'))

# todo: auto react(drop or update?), CoC rxn for role/multi-lfgs


class _ActivityFile(IntPermaDict):
    def __init__(self, cog, fn=_dbm):
        self.cog = cog
        super().__init__(fn)

    def _clear_old(self, key):
        old = (datetime.datetime.now(datetime.UTC) - _tmax).timestamp()
        if key in self:
            keep = [i for i in self[key] if i[1] >= old]
            if len(keep) != len(self[key]):
                self[key] = keep  # the dbm file hands out copies: store the list again

    def update_pings(self, msg, _roles):
        user_id = msg.author.id
        self._clear_old(user_id)
        entry = [msg.id, msg.created_at.timestamp()] + _roles
        self[user_id] = self.get(user_id, []) + [entry]

    def _get_role_id(self, role):
        if isinstance(role, int):
            return role
        guild = self.cog.bot.tdt()
        out = find_role(guild, role)
        if out is None:
            out = find_role(guild, "d2 " + role)
        return None if out is None else out.id  # the role id, like the ids the rows store

    def _row_to_role_ids(self, row):
        return filter(None, [self._get_role_id(r) for r in row[2:]])

    def _fmt_row(self, row):
        msg = row[0]
        # a unix timestamp is UTC; convert to server timezone
        dt = datetime.datetime.fromtimestamp(row[1], tz=pytz.utc).astimezone(_tz)
        _roles = [r for r in self._row_to_role_ids(row) if r in _role2emoji]
        _roles = ' '.join([':{}:'.format(_role2emoji[r]) for r in _roles])
        return _roles + ' {}; message ID: {}'.format(dt, msg)

    def member_list(self, mid):
        out = []
        if mid in self:
            out = [self._fmt_row(i) for i in self[mid]]
        return out

    def member_summary(self, mid):
        data = self[mid]
        tot = 0
        _roles = dict()
        for d in data:
            for role in self._row_to_role_ids(d):
                tot += 1
                _roles[role] = _roles.get(role, 0) + 1
        return tot, _roles


class LFG(commands.Cog):
    channels = [channels.lfg_pvp, channels.lfg_pve, channels.lfg_shenanigans]

    def __init__(self, bot, debug=False):
        self.bot = bot
        self._last_member = None
        self._kicks = []
        self.data = _ActivityFile(self)
        self._init = False
        self._init_finished = False
        self._debug = debug
        self._cached_search = None

    @staticmethod
    def _reaction_emoji(role_id, guild):
        """What to react with for a role: the unicode emoji, or the guild's custom emoji (None if the guild lacks it)"""
        emoji = _role2emoji[role_id]
        if isinstance(emoji, int):  # the id of a custom emoji
            return discord.utils.get(guild.emojis, id=emoji)
        return emoji

    def _get_emoji(self, role, guild):
        """The emoji for a role as text for a message ('' if there is none)"""
        if role not in _role2emoji:
            return ''
        emoji = self._reaction_emoji(role, guild)
        return '' if emoji is None else str(emoji)

    @commands.Cog.listener()
    async def on_ready(self):
        await asyncio.sleep(5)
        await self._async_init()

    async def _async_init(self):
        if self._init:
            return
        self._init = True

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        """Parse reactions"""
        pass

    @commands.Cog.listener()
    async def on_message(self, message):
        """Parse messages for new lfg post"""
        # if not lfg channel
        if message.channel.id not in self.channels:
            return
        roles_tagged = []
        for role in message.role_mentions:
            if role.id not in _role2emoji:
                continue
            roles_tagged.append(role.id)
            emoji = self._reaction_emoji(role.id, message.guild)
            if emoji is None:
                continue
            try:
                await message.add_reaction(emoji)
            except discord.HTTPException as e:  # the post may be gone, or we may lack permission
                logger.info('Could not react to lfg post {}: {}'.format(message.id, e))
        if roles_tagged:
            self.data.update_pings(message, roles_tagged)

    @commands.hybrid_command()
    @slash_admin_only
    @commands.check(admin_check)
    async def ping_data(self, ctx, member: discord.User = None):
        """<member (optional:caller)> - Show ping data for a member"""
        if member is None:
            member = ctx.author
        await split_send(ctx, self.data.member_list(member.id))

    @commands.hybrid_command()
    @slash_admin_only
    @commands.check(admin_check)
    async def ping_summary(self, ctx, member: discord.User = None):
        """<member (optional:caller)> - Show ping summary for a member"""
        if member is None:
            member = ctx.author
        tot, data = self.data.member_summary(member.id)
        out = 'Total: {}; '.format(tot)
        out += ', '.join(['{} {}'.format(value, self._get_emoji(role, ctx.guild)) for
                          role, value in data.items()])
        await ctx.send(out)


async def setup(bot):
    cog = LFG(bot)
    await bot.add_cog(cog)
