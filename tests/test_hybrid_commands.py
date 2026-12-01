"""Every text command is also a slash command (hybrid), and the slash side stays valid."""

import asyncio
import inspect
from unittest import mock

import discord
import pytest
from discord.ext import commands
from TDTbot.async_helpers import admin_check
from TDTbot.bot import MainBot, answer_slash
from TDTbot.botcore import testing

MAX_GLOBAL_SLASH_COMMANDS = 100  # Discord's limit on top-level application commands


@pytest.fixture(scope="module")
def bot():
    async def build():
        bot = testing.make_bot(MainBot)
        await bot.load_cogs()
        return bot

    bot = asyncio.run(build())
    assert bot.failed_cogs == {}
    return bot


def test_every_command_is_hybrid(bot):
    text_only = [
        c.qualified_name
        for c in bot.walk_commands()
        if not isinstance(c, (commands.HybridCommand, commands.HybridGroup))
    ]
    assert text_only == ["help"]  # discord.py's own


def test_the_slash_commands_fit_under_discords_limit(bot):
    # (a limit of 100 shared with everything the bot and botcore add later: keep some headroom)
    assert len(bot.tree.get_commands()) <= MAX_GLOBAL_SLASH_COMMANDS - 10


def test_every_slash_command_has_a_valid_payload(bot):
    for command in bot.tree.get_commands():
        payload = command.to_dict(bot.tree)
        assert 1 <= len(payload["description"]) <= 100, command.name
        assert len(payload["name"]) <= 32 and payload["name"] == payload["name"].lower(), command.name


def test_no_command_takes_a_variable_number_of_arguments(bot):
    """A slash command cannot: they take one text option instead."""
    for command in bot.walk_commands():
        kinds = {p.kind for p in inspect.signature(command.callback).parameters.values()}
        assert inspect.Parameter.VAR_POSITIONAL not in kinds, command.qualified_name


def test_no_slash_option_takes_an_id_as_a_number(bot):
    """Discord integer options stop at 2**53, below message/channel/event snowflakes: those are text options."""
    for command in bot.tree.walk_commands():
        for parameter in getattr(command, "parameters", []):
            if parameter.type is discord.AppCommandOptionType.integer:
                assert not parameter.name.endswith("_id") and parameter.name not in ("id", "event"), (
                    command.qualified_name,
                    parameter.name,
                )


def test_commands_checked_for_admin_are_hidden_from_everyone_else_in_the_slash_picker(bot):
    unhidden = []
    for command in bot.commands:
        if admin_check in command.checks and not (command.app_command.default_permissions or 0):
            unhidden.append(command.qualified_name)
    assert unhidden == []


def test_the_admin_only_cogs_hide_all_of_their_commands(bot):
    for name in ("Activity", "Chron", "Content", "DirectMessages", "Roast", "Supporters", "Welcome"):
        for command in bot.get_cog(name).get_commands():
            assert command.app_command.default_permissions, f"{name}.{command.name}"


def test_groups_can_be_used_without_a_subcommand_in_slash(bot):
    # a bare slash group cannot be invoked; the fallback subcommand runs the group's own callback
    for name, fallback in (("events", "list"), ("spam_debug", "status")):
        group = bot.get_command(name)
        assert group.fallback == fallback
        assert {c.name for c in group.app_command.commands} >= {fallback}


def slash_context(*, done, loading=False):
    interaction = mock.Mock()
    interaction.response.is_done.return_value = done
    interaction.response.send_message = mock.AsyncMock()
    interaction.original_response = mock.AsyncMock(return_value=mock.Mock(flags=mock.Mock(loading=loading)))
    interaction.edit_original_response = mock.AsyncMock()
    return mock.Mock(interaction=interaction), interaction


async def test_a_text_command_is_left_alone():
    await answer_slash(mock.Mock(interaction=None))


async def test_a_silent_slash_command_is_answered_privately():
    ctx, interaction = slash_context(done=False)
    await answer_slash(ctx)
    interaction.response.send_message.assert_awaited_once_with("Done.", ephemeral=True)


async def test_a_deferred_slash_command_that_said_nothing_is_answered():
    ctx, interaction = slash_context(done=True, loading=True)
    await answer_slash(ctx)
    interaction.edit_original_response.assert_awaited_once_with(content="Done.")


async def test_a_slash_command_that_already_said_something_is_left_alone():
    ctx, interaction = slash_context(done=True, loading=False)
    await answer_slash(ctx)
    interaction.edit_original_response.assert_not_called()
    interaction.response.send_message.assert_not_called()

    ctx, interaction = slash_context(done=True, loading=False)
    interaction.response.is_done.return_value = True
    await answer_slash(ctx)
    interaction.response.send_message.assert_not_called()


async def test_failing_to_answer_is_logged_not_raised(caplog):
    ctx, interaction = slash_context(done=False)
    interaction.response.send_message.side_effect = discord.HTTPException(mock.Mock(status=500), "boom")
    await answer_slash(ctx)
    assert "Could not answer" in caplog.text
