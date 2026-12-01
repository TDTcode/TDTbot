"""Import smoke test: build MainBot, load every cog, check the wiring that botcore expects from param.py."""

from TDTbot import param
from TDTbot.bot import MainBot
from TDTbot.botcore import testing

EXPECTED_COGS = {
    "AAR", "Activity", "AdminTools", "AutoMod", "Chron", "Content", "Debugging", "DirectMessages", "Events",
    "FashionContest", "GitTools", "LFG", "Lore", "MainCommands", "MessageParse", "Privacy", "Roast", "SpamFilter",
    "Snowball", "Supporters", "TrickOrTreat", "VoteListener", "Welcome",
}


async def test_every_cog_loads():
    bot = testing.make_bot(MainBot)
    await bot.load_cogs()
    assert bot.failed_cogs == {}
    assert set(bot.cogs) == EXPECTED_COGS


async def test_the_bots_own_cogs_load_before_the_shared_ones():
    bot = testing.make_bot(MainBot)
    exts = bot.cog_extensions()
    own = [e for e in exts if e.startswith("TDTbot.cogs.")]
    shared = [e for e in exts if e.startswith("TDTbot.botcore.cogs.")]
    assert own and shared
    assert exts == own + shared
    # TDT's own admin_tools and debugging extend the shared cogs, so the shared modules are skipped
    assert not any(e.endswith((".admin_tools", ".debugging")) for e in shared)


async def test_the_extended_shared_cogs_keep_their_commands():
    bot = testing.make_bot(MainBot)
    await bot.load_cogs()
    for name in ("reboot", "speak", "clear_rxn", "channel_id", "reload_cogs", "member_hist", "git_pull", "git_log"):
        assert bot.get_command(name) is not None, name
    assert bot.get_command("clear_rxn").hidden and bot.get_command("reboot").hidden


def test_config_wiring():
    bot = testing.make_bot(MainBot)
    assert bot.config is param.rc
    assert bot.command_prefix == ["TDT$", "Tdt$", "tdt$"]
    assert bot.config("admin_role_ids") == [param.roles.admin, param.roles.devoted]
    assert bot.config("home_guild_id") == param.guilds.tdt
    assert bot.config("channel") == "devoted_chat"
    assert bot.config("log_channel") == param.channels.debugging
    assert bot.config["roasts"]  # read from config/roasts.txt when param is imported
    assert bot.paths.users == bot.paths.root / "config" / "users"


def test_intents_include_members_and_message_content_but_not_presences():
    bot = testing.make_bot(MainBot)
    testing.assert_least_privilege(bot, members=True)


def test_user_config_directory_is_the_historical_one():
    from TDTbot.botcore.storage import UserConfig

    bot = testing.make_bot(MainBot)
    assert UserConfig.directory == bot.paths.users

