import pathlib

from TDTbot.bot import MainBot
from TDTbot.botcore import testing

ROOT = pathlib.Path(__file__).resolve().parents[1]
POLICY_URL = 'https://github.com/TDTcode/TDTbot/blob/master/PRIVACY.md'


async def _loaded_bot():
    bot = testing.make_bot(MainBot)
    await bot.load_cogs()
    assert bot.failed_cogs == {}
    return bot


async def test_privacy_command_and_aliases_come_from_the_shared_cog():
    bot = await _loaded_bot()
    command = bot.get_command('privacy_policy')
    assert command is not None
    assert sorted(command.aliases) == ['policy', 'privacy']
    assert command.cog.__class__.__module__ == 'TDTbot.botcore.cogs.privacy'
    assert bot.config('privacy_url') == POLICY_URL
    assert (bot.paths.root / 'PRIVACY.md').is_file()  # the file the shared cog prints


async def test_the_command_is_defined_in_one_cog_only():
    """A second `privacy_policy` command makes discord.py refuse to load one of the cogs."""
    bot = await _loaded_bot()
    owners = [name for name, cog in bot.cogs.items()
              if any('privacy_policy' in (c.name, *c.aliases) for c in cog.get_commands())]
    assert owners == ['Privacy']


def test_policy_links_to_itself():
    policy = (ROOT / 'PRIVACY.md').read_text(encoding='utf-8')
    assert '<' + POLICY_URL + '>' in policy
    assert 'Last updated' in policy
