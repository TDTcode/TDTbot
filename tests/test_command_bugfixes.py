"""Regressions: bugs found while converting the commands to hybrid."""

from unittest import mock

import discord
import pytest
from TDTbot.cogs import lore as lore_module
from TDTbot.cogs import main as main_module
from TDTbot.cogs.lore import Lore

LORE = """### Frost I
first frost

### Frost II
second frost

### Mix I
a mix
"""


def lore_cog(tmp_path, monkeypatch):
    path = tmp_path / "lore.md"
    path.write_text(LORE)
    monkeypatch.setattr(lore_module.param, "rc", lambda key, *a: str(path))
    return Lore(mock.Mock())


async def ask_lore(cog, title):
    ctx = mock.Mock(send=mock.AsyncMock())
    await Lore.lore.callback(cog, ctx, title=title)
    return ctx.send.await_args.args[0]


async def test_lore_by_title_and_arabic_number(tmp_path, monkeypatch):
    cog = lore_cog(tmp_path, monkeypatch)
    assert "second frost" in await ask_lore(cog, "frost 2")


async def test_lore_by_title_and_roman_number(tmp_path, monkeypatch):
    cog = lore_cog(tmp_path, monkeypatch)
    assert "second frost" in await ask_lore(cog, "Frost ii")


async def test_lore_by_title_alone(tmp_path, monkeypatch):
    cog = lore_cog(tmp_path, monkeypatch)
    assert "frost" in await ask_lore(cog, "frost")


async def test_lore_title_ending_in_something_that_looks_like_a_numeral(tmp_path, monkeypatch):
    cog = lore_cog(tmp_path, monkeypatch)
    assert "a mix" in await ask_lore(cog, "Mix I")
    assert "a mix" in await ask_lore(cog, "mix")


async def test_lore_without_a_match_says_so(tmp_path, monkeypatch):
    cog = lore_cog(tmp_path, monkeypatch)
    assert 'No lore card matches "nothing 99999"' in await ask_lore(cog, "nothing 99999")


def add_roles_context(*, slash):
    reaction = mock.Mock(emoji="🔥")
    user = mock.Mock(add_roles=mock.AsyncMock())

    async def users():
        yield user

    reaction.users = users
    message = mock.Mock(id=7, reactions=[reaction], reply=mock.AsyncMock())
    channel = mock.Mock(fetch_message=mock.AsyncMock(return_value=message))
    ctx = mock.Mock(interaction=mock.Mock() if slash else None, channel=channel, send=mock.AsyncMock())
    return ctx, message


async def add_roles(ctx):
    cog = main_module.MainCommands(mock.Mock())
    await type(cog).add_roles.callback(cog, ctx, role="Elf", emote="🔥", msg_id="7")


async def test_add_roles_reports_the_count_in_a_reply(monkeypatch):
    monkeypatch.setattr(main_module, "emotes_equal", lambda a, b: True)
    ctx, message = add_roles_context(slash=False)
    await add_roles(ctx)
    text = message.reply.await_args.args[0]
    assert text == "Added role Elf to 1 player who reacted with 🔥 to message 7."
    ctx.send.assert_not_called()


async def test_add_roles_falls_back_to_sending_when_it_cannot_reply(monkeypatch):
    monkeypatch.setattr(main_module, "emotes_equal", lambda a, b: True)
    ctx, message = add_roles_context(slash=False)
    message.reply.side_effect = discord.Forbidden(mock.Mock(status=403, reason=""), "no")
    await add_roles(ctx)
    assert ctx.send.await_args.args[0].startswith("Added role Elf to 1 player")


async def test_add_roles_answers_a_slash_command_directly(monkeypatch):
    monkeypatch.setattr(main_module, "emotes_equal", lambda a, b: True)
    ctx, message = add_roles_context(slash=True)
    await add_roles(ctx)
    message.reply.assert_not_called()
    assert ctx.send.await_args.args[0].startswith("Added role Elf to 1 player")


# --- supporters ---

from TDTbot.cogs import spam_filter, supporters  # noqa: E402


@pytest.fixture
def supporters_cog(tmp_path, monkeypatch):
    monkeypatch.setattr(supporters, "supporters_fn", str(tmp_path / "supporters.dbm"))
    monkeypatch.setattr(supporters.param, "rc", lambda key, *a: "UTC")
    cog = supporters.Supporters(mock.Mock())
    yield cog
    cog.data.close()


def send_context():
    return mock.Mock(send=mock.AsyncMock(), interaction=None)


def member(uid=5):
    return mock.Mock(id=uid, __str__=lambda self: "Ann")


async def call(command, cog, ctx, *args, **kwargs):
    return await command.callback(cog, ctx, *args, **kwargs)


async def test_retrieve_supporter_shows_the_stored_info(supporters_cog):
    supporters_cog.data[5] = [0, "annie"]
    ctx = send_context()
    await call(supporters.Supporters.retrieve_supporter, supporters_cog, ctx, member())
    text = ctx.send.await_args.args[0]
    assert "annie" in text and "Enrolled at" in text


async def test_retrieve_supporter_for_an_unknown_member(supporters_cog):
    ctx = send_context()
    await call(supporters.Supporters.retrieve_supporter, supporters_cog, ctx, member())
    assert "No member" in ctx.send.await_args.args[0]


async def test_delete_supporter_removes_them(supporters_cog):
    supporters_cog.data[5] = [0, ""]
    ctx = send_context()
    await call(supporters.Supporters.delete_supporter, supporters_cog, ctx, member())
    assert "Removed" in ctx.send.await_args.args[0]
    assert 5 not in supporters_cog.data


async def test_delete_supporter_for_an_unknown_member(supporters_cog):
    ctx = send_context()
    await call(supporters.Supporters.delete_supporter, supporters_cog, ctx, member())
    assert "No member" in ctx.send.await_args.args[0]


async def test_add_supporter_fills_in_the_alias_change_message(supporters_cog):
    supporters_cog.data[5] = [0, "old"]
    ctx = send_context()
    ctx.guild = mock.Mock()
    ctx.message.add_reaction = mock.AsyncMock()
    ann = mock.Mock(spec=discord.Member, id=5, top_role=9)
    with mock.patch.object(supporters, "find_role", return_value=1):
        await call(supporters.Supporters.add_supporter, supporters_cog, ctx, ann, alias="new")
    first = ctx.send.await_args_list[0].args[0]
    assert 'from "old" to "new"' in first and "{}" not in first


async def test_list_supporters_with_an_unknown_sort_key_stops(supporters_cog):
    supporters_cog.data[5] = [0, "a"]
    supporters_cog.bot.get_or_fetch_user = mock.AsyncMock(return_value=member())
    ctx = send_context()
    await call(supporters.Supporters.list_supporters, supporters_cog, ctx, sort_by="bogus")
    ctx.send.assert_awaited_once_with("Unknown sort option.")


async def test_a_training_request_can_be_reacted_to():
    message = mock.Mock(id=1, author=mock.Mock(), add_reaction=mock.AsyncMock())
    await supporters._Training(message).add_reaction("✅")
    message.add_reaction.assert_awaited_once_with("✅")


# --- spam filter ---


async def test_spam_debug_mode_logs_the_message_with_its_link():
    cog = spam_filter.SpamFilter(mock.Mock(user="bot"))
    cog._init = True
    cog._com = 2
    log = mock.Mock(send=mock.AsyncMock())
    cog._log_channel = log
    author = mock.Mock(spec=discord.Member, top_role=1)
    message = mock.Mock(content="https://discord.gift/abc", jump_url="https://jump", author=author)
    await cog.on_message(message)
    text = log.send.await_args.args[0]
    assert "https://jump" in text and "discord.gift/abc" in text


# --- internal callers have no ctx (no slash interaction to defer) ---

from TDTbot.cogs import trick_or_treat, welcome  # noqa: E402


async def test_welcome_startup_cleans_the_manual_page_without_a_context():
    """Regression: _async_init called the command with ctx=None, and the command awaited ctx.defer()."""
    cog = welcome.Welcome(mock.Mock(find_channel=mock.Mock(return_value=None)))
    await cog._async_init()
    assert cog._init is True


async def test_cleaning_the_coc_after_a_reaction_needs_no_context():
    cog = welcome.Welcome(mock.Mock())
    cog.fetch_coc = mock.AsyncMock(return_value=mock.Mock(reactions=[]))
    await cog._clean_coc()
    cog.fetch_coc.assert_awaited_once()


async def test_the_clean_commands_defer_then_clean():
    cog = welcome.Welcome(mock.Mock())
    cog._clean_coc = mock.AsyncMock()
    cog._clean_manual_page = mock.AsyncMock()
    ctx = mock.Mock(defer=mock.AsyncMock())
    await welcome.Welcome.clean_coc.callback(cog, ctx)
    await welcome.Welcome.clean_manual_page.callback(cog, ctx)
    assert ctx.defer.await_count == 2
    cog._clean_coc.assert_awaited_once()
    cog._clean_manual_page.assert_awaited_once()


async def test_trick_or_treat_stays_off_when_its_channel_is_missing(caplog):
    """Regression: on_ready crashed with 'NoneType' has no attribute 'fetch_message'."""
    cog = trick_or_treat.TrickOrTreat(mock.Mock(find_channel=mock.Mock(return_value=None)))
    await cog._async_init()
    assert "not found" in caplog.text
