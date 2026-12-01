from pathlib import Path

from discord.ext import commands  # type: ignore
from ..async_helpers import split_send
from ..version import usingV2


PRIVACY_POLICY_URL = 'https://github.com/TDTcode/TDTbot/blob/master/PRIVACY.md'


class Privacy(commands.Cog):
    """Command that explains how TDTbot handles Discord data."""

    def __init__(self, bot):
        self.bot = bot

    @commands.command(aliases=['privacy', 'policy'])
    async def privacy_policy(self, ctx):
        """Display the TDTbot privacy policy in chat."""
        policy_path = Path(__file__).resolve().parent.parent / 'PRIVACY.md'
        try:
            policy = policy_path.read_text(encoding='utf-8')
        except OSError:
            await ctx.send('My privacy policy is available at ' + PRIVACY_POLICY_URL)
            return
        await split_send(ctx, policy)


if usingV2:
    async def setup(bot):
        cog = Privacy(bot)
        await bot.add_cog(cog)
else:
    def setup(bot):
        bot.add_cog(Privacy(bot))
