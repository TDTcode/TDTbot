"""
Snowball game cog (replaces snowstorm.py)

Every so often the bot calls a *volley* in the game channel.  Players press the button on the volley message and
get a private (ephemeral) menu: throw a snowball at one of a few random players, or take cover.

- The most targeted player is hit: they swap the Snowballer role for the Snowballed role for a while.
- If that player took cover, the snowballs bounce: they choose one of the players who threw at them, who is hit
  instead (``_reflect_all`` makes every thrower take the hit).
- Ties are broken at random.  Nobody learns who threw at whom unless they were the one who ducked.

Instructions for initiation:
- Create a channel named "winter_wonderland" (or change ``_channel``)
- Create roles named "Snowballer" and "Snowballed" (or change ``_role`` / ``_hit_role``); the bot needs the
  Manage Roles permission and its top role above both
- Set ``_game_on`` to "auto" (runs during ``_game_month``) or True.  The cog posts its own join message
  (Join/Leave buttons) in the channel; nothing to configure in param.py.
"""

import asyncio
import datetime
import logging
import os
import random
import time
import zoneinfo
from collections import Counter
from dataclasses import dataclass, field

import discord  # type: ignore
from discord.ext import commands  # type: ignore

from .. import param
from ..async_helpers import admin_check, sleep, split_send
from ..botcore import CoreCog
from ..botcore.cog import slash_admin_only
from ..config import UserConfig
from ..helpers import find_role

logger = logging.getLogger("discord." + __name__)


def _env(name, default):
    """Whole number of seconds from the environment variable SNOWBALL_<name> (default if unset or invalid)"""
    value = os.environ.get("SNOWBALL_" + name)
    if value is None:
        return default
    try:
        seconds = int(value)
    except ValueError:
        seconds = 0
    if seconds < 1:
        logger.warning("Ignoring SNOWBALL_%s=%r (want a whole number of seconds, at least 1)", name, value)
        return default
    logger.info("SNOWBALL_%s=%s overrides the default of %s", name, seconds, default)
    return seconds


# main settings:
_channel = "winter_wonderland"  # game channel name or id
_game_on = "auto"               # flag to run game, "auto" to run during _game_month
_game_month = 12                # month (in param.rc('timezone')) the "auto" game runs in
_role = "Snowballer"            # role name or id for game participation
_hit_role = "Snowballed"        # role name or id for players that were hit
# secondary settings (seconds); each can be overridden for testing with the environment variable SNOWBALL_<NAME>,
# e.g. SNOWBALL_WINDOW=30 (names: TMIN, TMAX, WINDOW, REFLECT_WINDOW, HIT_TIME, IDLE)
_tmin, _tmax = _env("TMIN", 5 * 60), _env("TMAX", 15 * 60)  # min/max time between volleys
_tmin = min(_tmin, _tmax)  # (so SNOWBALL_TMAX alone can shorten the wait)
_window = _env("WINDOW", 3 * 60)                # time players have to respond to a volley
_reflect_window = _env("REFLECT_WINDOW", 60)    # time a player who took cover has to pick who gets hit
_hit_time = _env("HIT_TIME", 20 * 60)           # how long a hit player stays Snowballed
_n_targets = 3                  # number of random targets offered to each player
_reflect_all = False            # True: everybody who threw at a player in cover is hit (not just one)
_idle = _env("IDLE", 5 * 60)    # recheck interval while the game is off or not set up
_snowball = "❄️"
_cover = "🛡️"
_target = "⛄"
_hit = "💥"
# the persistent join message is recognised by its first line
_join_header = "❄️ **Snowball Fight** ❄️"
_join_text = (
    _join_header + "\n"
    "Every so often a volley of snowballs is called in this channel. Press the button on the volley to grab a "
    "snowball, then choose in private: throw it at someone, or take cover.\n"
    "The most targeted player gets Snowballed and sits out for a while. If they took cover, the snowballs "
    "bounce and one of the players who threw at them is hit instead.\n"
    "Join the fight to get the **{role}** role."
)
# keywords for player/bot config storage
_name_base = "tdt.snowball."
_msg_key = _name_base + "msg"          # (bot) id of the active volley message
_hit_key = _name_base + "hit_until"    # (player) epoch time the Snowballed role runs out
THROW, COVER = "throw", "cover"
_max_options = 25                      # discord's limit on options in a select menu
_token_life = datetime.timedelta(minutes=14)  # an interaction can be followed up for 15 minutes
_tz = zoneinfo.ZoneInfo(param.rc("timezone"))


def _now():
    return datetime.datetime.now(_tz)


def season_year(now=None):
    """Year of the December the game is (or last was) played in; keys this season's stats."""
    now = (now or _now()).astimezone(_tz)
    return now.year if now.month >= _game_month else now.year - 1


def in_season(now=None):
    """Is it game time (``_game_month``, in the configured timezone)?"""
    return (now or _now()).astimezone(_tz).month == _game_month


def _stat_key(name):
    return f"{_name_base}{season_year()}.{name}"


@dataclass
class Outcome:
    """Result of tallying a volley."""
    tally: Counter
    target: int | None = None                    # most targeted player (None: nobody threw)
    voters: list = field(default_factory=list)   # ids of the players who threw at ``target``
    covered: bool = False                        # ``target`` took cover


def resolve(choices, rng=random):
    """Tally ``{user id: (THROW, target id) | (COVER, None)}``; ties are broken at random."""
    votes = Counter(target for kind, target in choices.values() if kind == THROW)
    if not votes:
        return Outcome(votes)
    top = max(votes.values())
    target = rng.choice(sorted(t for t, n in votes.items() if n == top))
    voters = sorted(u for u, (kind, t) in choices.items() if kind == THROW and t == target)
    covered = choices.get(target, (None, None))[0] == COVER
    return Outcome(votes, target, voters, covered)


def pick_victims(outcome, picked=None, reflect_all=None, rng=random):
    """``(victims, credit)``: who gets hit, and who gets credit for the hit (ids).

    A target in cover passes the hit to one of their voters: ``picked`` if it is one of them, else random."""
    if outcome.target is None:
        return [], []
    if not outcome.covered:
        return [outcome.target], list(outcome.voters)
    if _reflect_all if reflect_all is None else reflect_all:
        return list(outcome.voters), [outcome.target]
    if picked not in outcome.voters:
        picked = rng.choice(outcome.voters)
    return [picked], [outcome.target]


@dataclass
class Volley:
    """State of the volley that is in the air."""
    deadline: float                                     # time.monotonic() when the volley lands
    message: discord.Message | None = None
    choices: dict = field(default_factory=dict)         # user id -> (THROW, target id) | (COVER, None)
    interactions: dict = field(default_factory=dict)    # user id -> their latest interaction (for follow-ups)
    closed: bool = False

    def remaining(self):
        return max(self.deadline - time.monotonic(), 1)


class VolleyView(discord.ui.View):
    """The button on the volley message."""

    def __init__(self, cog, volley):
        super().__init__(timeout=None)  # the cog closes the volley
        self.cog = cog
        self.volley = volley

    @discord.ui.button(label="Grab a snowball", emoji=_snowball, style=discord.ButtonStyle.primary)
    async def grab(self, interaction, button):
        await self.cog.on_grab(interaction, self.volley)


class TargetSelect(discord.ui.Select):
    def __init__(self, targets):
        options = [discord.SelectOption(label=m.display_name[:100], value=str(m.id), emoji=_target) for m in targets]
        super().__init__(placeholder="Pick a target to throw at", options=options)

    async def callback(self, interaction):
        await self.view.set_choice(interaction, THROW, int(self.values[0]))


class ChoiceView(discord.ui.View):
    """The private (ephemeral) menu: pick a target or take cover (changeable until the volley lands)."""

    def __init__(self, volley, member, targets):
        super().__init__(timeout=volley.remaining())
        self.volley = volley
        self.member = member
        self.names = {m.id: m.display_name for m in targets}
        if targets:
            self.add_item(TargetSelect(targets))

    async def interaction_check(self, interaction):
        return interaction.user.id == self.member.id

    async def set_choice(self, interaction, kind, target):
        if self.volley.closed:
            await interaction.response.edit_message(content="Too late, the volley has already landed.", view=None)
            return
        self.volley.choices[self.member.id] = (kind, target)
        self.volley.interactions[self.member.id] = interaction
        if kind == THROW:
            text = f"{_snowball} You wind up and throw at **{self.names[target]}**. Choose again to change your mind."
        else:
            text = f"{_cover} You duck behind cover. Choose again to change your mind."
        await interaction.response.edit_message(content=text)

    @discord.ui.button(label="Take cover", emoji=_cover, style=discord.ButtonStyle.secondary)
    async def cover(self, interaction, button):
        await self.set_choice(interaction, COVER, None)


class ReflectView(discord.ui.View):
    """Private menu for a player in cover who was the most targeted: who gets hit instead?"""

    def __init__(self, voters):
        super().__init__(timeout=_reflect_window)
        self.picked = None
        options = [discord.SelectOption(label=m.display_name[:100], value=str(m.id), emoji=_snowball)
                   for m in voters]
        select = discord.ui.Select(placeholder="Who gets hit instead?", options=options)
        select.callback = self._select
        self.add_item(select)

    async def _select(self, interaction):
        self.picked = int(interaction.data["values"][0])
        await interaction.response.edit_message(content=f"{_snowball} Sent right back.", view=None)
        self.stop()


class JoinView(discord.ui.View):
    """Persistent Join/Leave buttons on the join message."""

    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Join the fight", emoji=_snowball, style=discord.ButtonStyle.green,
                       custom_id="tdt:snowball:join")
    async def join(self, interaction, button):
        await self.cog.on_join(interaction, True)

    @discord.ui.button(label="Leave", style=discord.ButtonStyle.grey, custom_id="tdt:snowball:leave")
    async def leave(self, interaction, button):
        await self.cog.on_join(interaction, False)


class Snowball(CoreCog):
    """Cog for the snowball game"""

    def __init__(self, bot):
        super().__init__(bot)
        self._game_on = _game_on
        self._volley = None
        self._lock = asyncio.Lock()
        self._join_view = None
        self._join_posted = False
        self._was_on = False
        self._warned = False
        self._tasks = set()

    # -- setup / lifecycle ------------------------------------------------------
    @property
    def game_on(self):
        """Return game on/off flag"""
        if not self._game_on:
            return False
        if self._game_on == "auto":
            return in_season()
        return True

    def _spawn(self, coro):
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def after_ready(self):
        self._join_view = JoinView(self)
        self.bot.add_view(self._join_view)
        await self._cleanup_stale_volley()
        self._spawn(self._run())

    async def cog_unload(self):
        for task in list(self._tasks):
            task.cancel()
        if self._join_view is not None:
            self._join_view.stop()
        await super().cog_unload()

    def cog_check(self, ctx):
        """Permission check for this cog"""
        # if game is not active, we can access this cog from any channel
        if not self.game_on:
            return True
        # otherwise only the designated channel and log channel have access
        return ctx.channel in (self._game_channel(), self.log_channel)

    def _game_channel(self):
        return self.channel(_channel)

    def _setup(self):
        """``(channel, guild, role, hit role)`` once the game is set up in the guild, else None"""
        channel = self._game_channel()
        if channel is None:
            missing = f"channel {_channel!r}"
        else:
            role, hit = find_role(channel.guild, _role), find_role(channel.guild, _hit_role)
            if role and hit:
                self._warned = False
                return channel, channel.guild, role, hit
            missing = f"role {_role!r}" if role is None else f"role {_hit_role!r}"
        if not self._warned:
            logger.warning("Snowball game is not set up: no %s", missing)
            self._warned = True

    async def _run(self):
        """Call volleys at random times while the game is on"""
        while True:
            try:
                if self.game_on:
                    self._was_on = True
                    ready = self._setup()
                    if ready:
                        await self._ensure_join_message(ready[0])
                        await sleep(random.randint(_tmin, _tmax))
                        if self.game_on:
                            await self.run_volley()
                        continue
                elif self._was_on:
                    self._was_on = False
                    await self._finish_season()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Snowball game loop failed")
            await sleep(_idle)

    async def _ensure_join_message(self, channel):
        """Post the join message (Join/Leave buttons) unless the bot already has one in the channel"""
        if self._join_posted:
            return
        async for message in channel.history(limit=100):
            if message.author == self.bot.user and message.content.startswith(_join_header):
                self._join_posted = True
                return
        await channel.send(_join_text.format(role=_role), view=self._join_view)
        self._join_posted = True

    def _set_msg_id(self, idn):
        """Remember the active volley message (so it can be cleaned up after a restart)"""
        UserConfig(self.bot.user)[_msg_key] = idn

    async def _cleanup_stale_volley(self):
        """A volley message left over from before a restart has dead buttons: close it."""
        idn = UserConfig(self.bot.user).set_if_not_set(_msg_key, 0)
        channel = self._game_channel()
        if idn and channel:
            try:
                message = await channel.fetch_message(idn)
                await message.edit(content=f"{_snowball} This volley melted away.", view=None)
            except discord.HTTPException:
                pass
        if idn:
            self._set_msg_id(0)

    # -- helpers ------------------------------------------------------------------
    @staticmethod
    async def _member(guild, user_id):
        member = guild.get_member(user_id)
        if member is None:
            try:
                member = await guild.fetch_member(user_id)
            except discord.HTTPException:
                member = None
        return member

    @staticmethod
    def _bump(user, name, n=1):
        """Add n to one of a player's season stats"""
        config = UserConfig(user)
        key = _stat_key(name)
        config[key] = config.set_if_not_set(key, 0) + n

    @staticmethod
    def _stat(user, name):
        return UserConfig(user).set_if_not_set(_stat_key(name), 0)

    async def _set_hit(self, member, role, hit_role):
        """Snowballed role for ``_hit_time``"""
        try:
            await member.remove_roles(role, reason="Snowballed")
            await member.add_roles(hit_role, reason="Snowballed")
        except discord.HTTPException:
            logger.exception("Could not give %s the %s role", member, hit_role)
            return False
        UserConfig(member)[_hit_key] = time.time() + _hit_time
        self._bump(member, "taken")
        return True

    async def restore_expired(self, everyone=False):
        """Swap the Snowballed role back for Snowballer once it has run out (``everyone``: regardless)"""
        ready = self._setup()
        if not ready:
            return
        _, _, role, hit_role = ready
        for member in list(hit_role.members):
            config = UserConfig(member)
            if _hit_key not in config:
                continue  # given by hand: leave it alone
            if not everyone and config[_hit_key] > time.time():
                continue
            try:
                await member.remove_roles(hit_role, reason="Snow melted")
                await member.add_roles(role, reason="Snow melted")
            except discord.HTTPException:
                logger.exception("Could not restore %s", member)
                continue
            del config[_hit_key]

    # -- button handlers ----------------------------------------------------------
    async def on_join(self, interaction, join):
        """Join/Leave buttons"""
        await interaction.response.defer(ephemeral=True)
        member = interaction.user
        role = find_role(interaction.guild, _role)
        hit_role = find_role(interaction.guild, _hit_role)
        if role is None or hit_role is None:
            await interaction.followup.send("The game is not set up yet.", ephemeral=True)
        elif hit_role in member.roles:
            await interaction.followup.send("You are covered in snow right now. Wait for it to melt.",
                                            ephemeral=True)
        elif join == (role in member.roles):
            msg = "You are already in the fight." if join else "You are not in the fight."
            await interaction.followup.send(msg, ephemeral=True)
        else:
            try:
                if join:
                    await member.add_roles(role, reason="Snowball game")
                else:
                    await member.remove_roles(role, reason="Snowball game")
            except discord.HTTPException:
                logger.exception("Could not change the %s role of %s", role, member)
                await interaction.followup.send("I could not change your role, ask an admin.", ephemeral=True)
                return
            msg = f"{_snowball} You are in the fight!" if join else "You left the fight."
            await interaction.followup.send(msg, ephemeral=True)

    async def on_grab(self, interaction, volley):
        """Volley button: show the private menu"""
        member = interaction.user
        role = find_role(interaction.guild, _role)
        hit_role = find_role(interaction.guild, _hit_role)
        if volley.closed:
            msg = "Too late, the volley has already landed."
        elif role is None or hit_role is None:
            msg = "The game is not set up yet."
        elif hit_role in member.roles:
            until = UserConfig(member).set_if_not_set(_hit_key, 0)
            msg = "You are covered in snow, sit this one out."
            if until > time.time():
                msg += f" It melts <t:{int(until)}:R>."
        elif role not in member.roles:
            msg = "Join the fight first (use the Join button in this channel)."
        else:
            others = [m for m in role.members if m.id != member.id and not m.bot]
            targets = random.sample(others, min(_n_targets, len(others)))
            view = ChoiceView(volley, member, targets)
            if targets:
                msg = f"{_snowball} Throw at someone, or take cover. Only you can see this."
            else:
                msg = f"Nobody else is in the fight yet, you can only take cover. {_cover}"
            await interaction.response.send_message(msg, view=view, ephemeral=True)
            return
        await interaction.response.send_message(msg, ephemeral=True)

    # -- the volley -----------------------------------------------------------------
    async def run_volley(self):
        """Call a volley, wait for the responses, apply the result"""
        async with self._lock:
            ready = self._setup()
            if not ready:
                return
            channel = ready[0]
            await self.restore_expired()
            volley = Volley(deadline=time.monotonic() + _window)
            view = VolleyView(self, volley)
            landing = int(time.time() + _window)
            text = (f"{_snowball} **Incoming volley!** {_snowball}\nGrab a snowball: it lands <t:{landing}:R>. "
                    f"Throw it at someone, or take cover.")
            volley.message = await channel.send(text, view=view)
            self._volley = volley
            self._set_msg_id(volley.message.id)
            try:
                await sleep(_window)
            finally:
                volley.closed = True
                self._volley = None
                self._set_msg_id(0)
                view.stop()
            try:
                await volley.message.edit(content=f"{_snowball} The volley has landed.", view=None)
            except discord.HTTPException:
                pass
            await self._land(volley, *ready)

    async def _land(self, volley, channel, guild, role, hit_role):
        """Tally a volley and announce/apply the result"""
        eligible = {m.id for m in role.members}
        # drop throws at players who left the fight in the meantime
        choices = {u: c for u, c in volley.choices.items() if c[0] == COVER or c[1] in eligible}
        throws = sum(1 for kind, _ in choices.values() if kind == THROW)
        covers = len(choices) - throws
        outcome = resolve(choices)
        stats = f"({throws} thrown, {covers} in cover)"
        if outcome.target is None:
            await channel.send(f"{_snowball} Nobody threw a snowball. {stats}")
            return
        picked = None
        if outcome.covered and not _reflect_all:
            picked = await self._ask_reflect(volley, outcome, guild)
        victims, credit = pick_victims(outcome, picked)
        victims = [m for m in [await self._member(guild, u) for u in victims] if m]
        hit = [m for m in victims if await self._set_hit(m, role, hit_role)]
        for user_id in credit:
            member = await self._member(guild, user_id)
            if member:
                self._bump(member, "landed", len(hit) if outcome.covered else 1)
        names = " ".join(m.mention for m in hit)
        target = await self._member(guild, outcome.target)
        who = target.mention if target else "Somebody"
        if not hit:
            text = f"{_snowball} The snowballs missed in the confusion."
        elif outcome.covered:
            text = (f"{_cover} {who} was the top target but ducked behind cover. The snowballs bounced back "
                    f"and hit {names}! {_hit}")
        else:
            n = outcome.tally[outcome.target]
            text = f"{_hit} {names} was hit by {n} snowball{'s' * (n != 1)}!"
        await channel.send(f"{text} {stats}")

    async def _ask_reflect(self, volley, outcome, guild):
        """Privately ask the player in cover who gets hit instead: a voter's id, or None (nothing picked)"""
        interaction = volley.interactions.get(outcome.target)
        voters = [m for m in [await self._member(guild, u) for u in outcome.voters] if m]
        if interaction is None or not voters:
            return None
        if datetime.datetime.now(datetime.UTC) - interaction.created_at > _token_life:
            return None  # too old to follow up
        view = ReflectView(random.sample(voters, min(len(voters), _max_options)))
        text = (f"{_cover} You were the most targeted player and you took cover! "
                f"Choose who gets hit instead ({_reflect_window} s).")
        try:
            message = await interaction.followup.send(text, view=view, ephemeral=True, wait=True)
        except discord.HTTPException:
            logger.exception("Could not send the cover menu to %s", outcome.target)
            return None
        await view.wait()
        if view.picked is None:
            try:
                await message.edit(content="Too slow, the snowballs went to a random thrower.", view=None)
            except discord.HTTPException:
                pass
        return view.picked

    async def _finish_season(self):
        """The game ended: clear the snow and show the final tally"""
        ready = self._setup()
        if not ready:
            return
        await self.restore_expired(everyone=True)
        await ready[0].send("Thank you all for playing this year. Here is the final tally:")
        await self._send_rankings(ready[0])

    async def _send_rankings(self, destination):
        ready = self._setup()
        if not ready:
            return
        _, _, role, hit_role = ready
        players = {m for r in (role, hit_role) for m in r.members if not m.bot}
        data = {m: (self._stat(m, "landed"), self._stat(m, "taken")) for m in players}
        users = sorted(data, key=lambda u: (-data[u][0], data[u][1], u.display_name))
        summary = [f"{u.display_name} : {data[u][0]} hits landed, {data[u][1]} taken" for u in users]
        if summary:
            await split_send(destination, summary, style="```")
        else:
            await destination.send("Nobody has played yet.")

    # -- commands (hybrid: prefix and slash) ------------------------------------------
    @commands.hybrid_command()
    async def snow_rankings(self, ctx):
        """Show the snowball game rankings"""
        channel = self._game_channel() if self.game_on else None
        if channel is None or channel == ctx.channel:
            await self._send_rankings(ctx)
        else:
            await self._send_rankings(channel)
            # a slash command must be answered, and this answer is only for the caller
            await ctx.send(f"Posted the rankings in {channel.mention}.", ephemeral=True)

    @commands.hybrid_command()
    @slash_admin_only
    @commands.check(admin_check)
    async def snow_volley(self, ctx):
        """Call a volley right now"""
        if self._lock.locked():
            await ctx.send("A volley is already in the air.", ephemeral=True)
            return
        await ctx.send("Calling a volley.", ephemeral=True)
        self._spawn(self.run_volley())

    @commands.hybrid_command()
    @slash_admin_only
    @commands.check(admin_check)
    async def snow_end(self, ctx):
        """Finish the snowball game"""
        self._game_on = False
        await ctx.send("The snowball game is over.")


async def setup(bot):
    if _game_on:
        await bot.add_cog(Snowball(bot))
