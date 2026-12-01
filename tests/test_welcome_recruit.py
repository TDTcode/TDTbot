"""Agreeing to the code of conduct makes a member a recruit however long ago they joined (a feature: the old
"joined in the last two weeks" check was never effective, and is gone)."""

import datetime
import types

import pytest
from TDTbot.cogs import welcome

UTC = datetime.UTC


class Role:
    def __init__(self, position):
        self.position = position

    def __lt__(self, other):
        return self.position < other.position


class Member:
    display_name = "someone"

    def __init__(self, days_ago, position=1):
        self.joined_at = datetime.datetime.now(UTC) - datetime.timedelta(days=days_ago)
        self.top_role = Role(position)
        self.added = []

    async def add_roles(self, role, reason=None):
        self.added.append(role)


class Reaction:
    def __init__(self, emoji, users):
        self.emoji, self._users = emoji, users

    async def users(self):
        for user in self._users:
            yield user


async def agree(member, reactions=()):
    recruit = Role(5)
    recruit.id = welcome._recruit
    guild = types.SimpleNamespace(id=1, roles=[recruit])
    role_calls = []

    async def emoji2role(payload, emoji_dict, emoji=None, **kwargs):
        role_calls.append(emoji)

    cog = object.__new__(welcome.Welcome)
    cog.bot = types.SimpleNamespace(user=types.SimpleNamespace(id=99), guilds=[guild], emoji2role=emoji2role)

    async def fetch_coc():
        return types.SimpleNamespace(reactions=list(reactions))

    cog.fetch_coc = fetch_coc
    payload = types.SimpleNamespace(
        user_id=2, message_id=welcome._CoC_id, emoji="👍", member=member, guild_id=1, channel_id=3
    )

    await cog.on_raw_reaction_add(payload)
    return recruit, role_calls


@pytest.mark.parametrize("days_ago", [0, 3, 13, 15, 40, 400])
async def test_anyone_who_agrees_becomes_a_recruit_whenever_they_joined(days_ago):
    member = Member(days_ago)

    recruit, _ = await agree(member)

    assert member.added == [recruit]


async def test_a_member_who_is_already_a_recruit_or_higher_is_left_alone():
    member = Member(40, position=9)

    await agree(member)

    assert member.added == []


async def test_platform_roles_reacted_for_earlier_are_applied_on_agreement():
    member = Member(40)
    platform = next(iter(welcome.Welcome._emoji_dict))
    reactions = [Reaction(platform, [member]), Reaction(platform, [])]

    _, role_calls = await agree(member, reactions)

    assert role_calls == [platform]  # only the reaction this member made
