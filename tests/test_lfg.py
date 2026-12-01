import datetime
import types

import discord
import pytest
from TDTbot import param
from TDTbot.cogs import lfg

UTC = datetime.UTC
PVP, PVE = param.roles.d2pvp, param.roles.d2pve
TIME = datetime.datetime(2026, 7, 4, 19, 30, tzinfo=UTC).timestamp()


class Role:
    def __init__(self, name, role_id):
        self.name, self.id = name, role_id


@pytest.fixture
def pings(tmp_path):
    guild = types.SimpleNamespace(roles=[Role("D2 PvP", PVP), Role("d2 pve", PVE)])
    cog = types.SimpleNamespace(bot=types.SimpleNamespace(tdt=lambda: guild))
    return lfg._ActivityFile(cog, fn=str(tmp_path / "lfg.dbm"))


def test_a_role_id_is_returned_as_it_is(pings):
    assert pings._get_role_id(PVP) == PVP


def test_a_role_name_is_looked_up_in_the_tdt_guild_and_gives_its_id(pings):
    """Regression: `bot.tdt` (the method) was passed as the guild, and the Role (not its id) was returned."""
    assert pings._get_role_id("pvp") == PVP  # tried as "pvp", then as "d2 pvp"
    assert pings._get_role_id("d2 pve") == PVE
    assert pings._get_role_id("no such role") is None


def test_a_row_with_role_names_shows_their_emoji(pings):
    text = pings._fmt_row([123, TIME, "pvp", "pve", "no such role"])

    emojis = f":{param.role2emoji[PVP]}: :{param.role2emoji[PVE]}:"
    assert text == f"{emojis} 2026-07-04 12:30:00-07:00; message ID: 123"


def test_the_summary_counts_pings_per_role(pings):
    """Regression: the counts were stored under `role.id` of an int (AttributeError) and read back under `role`."""
    pings[7] = [[1, TIME, PVP], [2, TIME, PVP, PVE], [3, TIME, PVE]]

    total, per_role = pings.member_summary(7)

    assert total == 4
    assert per_role == {PVP: 2, PVE: 2}


# --- the reactions ---------------------------------------------------------------------------------------------
class Emoji:
    def __init__(self, emoji_id, name):
        self.id, self.name = emoji_id, name

    def __str__(self):
        return f"<:{self.name}:{self.id}>"


LFG_CHANNEL = param.channels.lfg_pvp
CUSTOM_ROLE = param.roles.tdt_peeps  # its emoji is a custom emoji (an id)
CUSTOM_EMOJI_ID = param.role2emoji[CUSTOM_ROLE]


class Message:
    def __init__(self, role_ids, channel_id=LFG_CHANNEL, guild_emojis=(), fail_reactions=False):
        self.id = 77
        self.channel = types.SimpleNamespace(id=channel_id)
        self.role_mentions = [Role("some role", rid) for rid in role_ids]
        self.guild = types.SimpleNamespace(emojis=list(guild_emojis))
        self.author = types.SimpleNamespace(id=5)
        self.created_at = datetime.datetime.now(UTC)
        self.reactions = []
        self._fail = fail_reactions

    async def add_reaction(self, emoji):
        if self._fail:
            raise discord.HTTPException(types.SimpleNamespace(status=403, reason="no"), "Missing Permissions")
        self.reactions.append(emoji)


@pytest.fixture
def cog(tmp_path):
    cog = object.__new__(lfg.LFG)
    cog.data = lfg._ActivityFile(types.SimpleNamespace(), fn=str(tmp_path / "lfg.dbm"))
    return cog


async def test_pings_of_lfg_roles_in_an_lfg_channel_get_the_roles_emoji_and_are_recorded(cog):
    """Regression: the channel check was inverted (the lfg channels were the ones ignored), and the emoji was looked
    up by *name* (a unicode emoji or a custom emoji's id never matched), so nothing was ever added."""
    message = Message([PVP, PVE])

    await cog.on_message(message)

    assert message.reactions == [param.role2emoji[PVP], param.role2emoji[PVE]]  # the unicode emoji
    assert [row[2:] for row in cog.data[5]] == [[PVP, PVE]]


async def test_a_custom_emoji_is_found_in_the_guild_by_id(cog):
    emoji = Emoji(CUSTOM_EMOJI_ID, "TDT_Bruh")
    message = Message([CUSTOM_ROLE], guild_emojis=[Emoji(1, "other"), emoji])

    await cog.on_message(message)

    assert message.reactions == [emoji]


async def test_a_custom_emoji_the_guild_lacks_is_skipped_but_the_ping_is_still_recorded(cog):
    message = Message([CUSTOM_ROLE])

    await cog.on_message(message)

    assert message.reactions == [] and [row[2:] for row in cog.data[5]] == [[CUSTOM_ROLE]]


async def test_other_channels_and_other_roles_are_ignored(cog):
    elsewhere = Message([PVP], channel_id=12345)
    unrelated = Message([999])

    await cog.on_message(elsewhere)
    await cog.on_message(unrelated)

    assert elsewhere.reactions == [] and unrelated.reactions == []
    assert 5 not in cog.data


async def test_a_failing_reaction_does_not_lose_the_ping_or_raise(cog):
    message = Message([PVP], fail_reactions=True)

    await cog.on_message(message)

    assert [row[2:] for row in cog.data[5]] == [[PVP]]


def test_the_emoji_text_for_the_summary(cog):
    guild = types.SimpleNamespace(emojis=[Emoji(CUSTOM_EMOJI_ID, "TDT_Bruh")])

    assert cog._get_emoji(PVP, guild) == param.role2emoji[PVP]
    assert cog._get_emoji(CUSTOM_ROLE, guild) == f"<:TDT_Bruh:{CUSTOM_EMOJI_ID}>"
    assert cog._get_emoji(CUSTOM_ROLE, types.SimpleNamespace(emojis=[])) == ""
    assert cog._get_emoji(999, guild) == ""
