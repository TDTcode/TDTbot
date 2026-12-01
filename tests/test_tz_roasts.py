import datetime
import types

from TDTbot.cogs import roasts

UTC = datetime.UTC


class Guild:
    owner = "guild owner"

    def __init__(self, entries):
        self.entries = entries
        self.options = None

    async def audit_logs(self, **options):
        self.options = options
        for entry in self.entries:
            yield entry


async def test_the_audit_log_search_uses_aware_times_whatever_the_host(host_tz):
    """Regression: `now` was naive, so subtracting it from the audit entry's aware created_at raised TypeError, and
    discord.py reads a naive `after=` as the host's local time."""
    bot = types.SimpleNamespace(user="the bot", owner="bot owner")
    entry = types.SimpleNamespace(
        created_at=datetime.datetime.now(UTC) - datetime.timedelta(seconds=5),
        target=bot.user,
        extra=types.SimpleNamespace(channel=types.SimpleNamespace(id=9)),
        user=types.SimpleNamespace(mention="<@42>"),
    )
    guild = Guild([entry])
    sent = []

    async def fetch_guild(gid):
        return guild

    async def fetch_channel(cid):
        return "the channel"

    async def send_roast(channel, prefix=None, **kwargs):
        sent.append((channel, prefix))

    bot.fetch_guild, bot.fetch_channel = fetch_guild, fetch_channel
    cog = object.__new__(roasts.Roast)
    cog.bot = bot
    cog._roasts = {1}
    cog._send_roast = send_roast
    payload = types.SimpleNamespace(message_id=1, guild_id=2, channel_id=9)

    await cog.on_raw_message_delete(payload)

    assert guild.options["after"].tzinfo is not None
    assert sent == [("the channel", "<@42>")]
