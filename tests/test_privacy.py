import pathlib

import pytest
from TDTbot.cogs import main as main_cog
from TDTbot.cogs import privacy

ROOT = pathlib.Path(__file__).resolve().parents[1]
POLICY_URL = 'https://github.com/TDTcode/TDTbot/blob/master/PRIVACY.md'


class FakeCtx:
    def __init__(self):
        self.sent = []

    async def send(self, content=None, **kwargs):
        self.sent.append(content)


@pytest.mark.asyncio
async def test_privacy_command_prints_the_policy_itself():
    cog = privacy.Privacy(bot=None)
    ctx = FakeCtx()

    await cog.privacy_policy.callback(cog, ctx)

    policy = (ROOT / 'PRIVACY.md').read_text(encoding='utf-8')
    assert len(ctx.sent) >= 2  # it is longer than one Discord message
    assert all(len(message) <= 2000 for message in ctx.sent)
    assert '\n'.join(ctx.sent) == policy  # split_send only splits at line breaks


def test_command_names_still_work():
    command = privacy.Privacy.privacy_policy
    assert command.name == 'privacy_policy'
    assert set(command.aliases) == {'privacy', 'policy'}


@pytest.mark.asyncio
async def test_missing_policy_file_falls_back_to_the_link(monkeypatch):
    def missing(self, *args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(pathlib.Path, 'read_text', missing)
    cog = privacy.Privacy(bot=None)
    ctx = FakeCtx()

    await cog.privacy_policy.callback(cog, ctx)

    assert ctx.sent == ['My privacy policy is available at ' + POLICY_URL]


def test_policy_links_to_itself():
    policy = (ROOT / 'PRIVACY.md').read_text(encoding='utf-8')
    assert '<' + POLICY_URL + '>' in policy
    assert 'Last updated' in policy


def test_the_command_is_defined_in_one_cog_only():
    """A second `privacy_policy` command makes discord.py refuse to load one of the cogs."""
    main_commands = [c.name for c in main_cog.MainCommands.__cog_commands__]
    assert 'privacy_policy' not in main_commands
    for alias in ('privacy', 'policy'):
        assert not any(alias in c.aliases for c in main_cog.MainCommands.__cog_commands__)
