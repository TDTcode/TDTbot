import datetime
import random
import types
from unittest import mock

import pytest
import pytz
from TDTbot.cogs import snowball as sb

THROW, COVER = sb.THROW, sb.COVER


def test_most_votes_gets_hit_and_voters_are_recorded():
    out = sb.resolve({1: (THROW, 3), 2: (THROW, 3), 3: (THROW, 1), 4: (THROW, 2)})
    assert out.target == 3 and out.voters == [1, 2] and not out.covered
    assert out.tally == {3: 2, 1: 1, 2: 1}


def test_nobody_throwing_hits_nobody():
    out = sb.resolve({1: (COVER, None), 2: (COVER, None)})
    assert out.target is None
    assert sb.pick_victims(out) == ([], [])
    assert sb.resolve({}).target is None


def test_ties_are_broken_at_random_between_the_top_targets_only():
    choices = {1: (THROW, 10), 2: (THROW, 20), 3: (THROW, 30), 4: (THROW, 30), 5: (THROW, 30), 6: (THROW, 20)}
    # 20 and 30 are not tied (2 vs 3 votes): 30 always wins
    assert {sb.resolve(choices, random.Random(i)).target for i in range(20)} == {30}
    choices[7] = (THROW, 20)  # now 20 and 30 tie at 3
    assert {sb.resolve(choices, random.Random(i)).target for i in range(50)} == {20, 30}


def test_a_target_in_cover_passes_the_hit_to_the_voter_they_pick():
    choices = {1: (THROW, 9), 2: (THROW, 9), 3: (THROW, 9), 9: (COVER, None)}
    out = sb.resolve(choices)
    assert out.covered and out.voters == [1, 2, 3]
    assert sb.pick_victims(out, picked=2, reflect_all=False) == ([2], [9])
    # nothing (valid) picked: one of the voters, at random
    for picked in (None, 77):
        victims, credit = sb.pick_victims(out, picked=picked, reflect_all=False, rng=random.Random(1))
        assert len(victims) == 1 and victims[0] in (1, 2, 3) and credit == [9]


def test_reflect_all_hits_every_voter():
    out = sb.resolve({1: (THROW, 9), 2: (THROW, 9), 9: (COVER, None)})
    assert sb.pick_victims(out, reflect_all=True) == ([1, 2], [9])


def test_an_uncovered_target_is_hit_and_the_voters_get_credit():
    out = sb.resolve({1: (THROW, 9), 2: (THROW, 9)})
    assert sb.pick_victims(out) == ([9], [1, 2])


@pytest.mark.parametrize("zone", ["US/Pacific", "Asia/Kolkata", "Pacific/Auckland"])
def test_the_game_runs_in_december_in_the_bots_timezone(zone, monkeypatch):
    monkeypatch.setattr(sb, "_tz", pytz.timezone("US/Pacific"))
    tz = pytz.timezone(zone)
    # one second either side of Pacific midnight, however the moment is expressed
    start = pytz.timezone("US/Pacific").localize(datetime.datetime(2026, 12, 1))
    before, after = start - datetime.timedelta(seconds=1), start + datetime.timedelta(seconds=1)
    assert not sb.in_season(before.astimezone(tz))
    assert sb.in_season(after.astimezone(tz))
    end = pytz.timezone("US/Pacific").localize(datetime.datetime(2027, 1, 1))
    assert sb.in_season(end.astimezone(tz) - datetime.timedelta(seconds=1))
    assert not sb.in_season(end.astimezone(tz))


def test_season_year_is_the_year_the_december_started_in(monkeypatch):
    monkeypatch.setattr(sb, "_tz", pytz.utc)
    utc = datetime.UTC
    assert sb.season_year(datetime.datetime(2026, 12, 25, tzinfo=utc)) == 2026
    assert sb.season_year(datetime.datetime(2027, 1, 2, tzinfo=utc)) == 2026
    assert sb.season_year(datetime.datetime(2026, 6, 1, tzinfo=utc)) == 2025


def fake_member(uid, name=None):
    return types.SimpleNamespace(id=uid, display_name=name or f"player{uid}", bot=False)


def fake_interaction(user):
    interaction = mock.Mock(user=user)
    interaction.response.edit_message = mock.AsyncMock()
    interaction.response.send_message = mock.AsyncMock()
    return interaction


async def test_choosing_records_the_choice_and_can_be_changed():
    volley = sb.Volley(deadline=sb.time.monotonic() + 60)
    me, a, b = fake_member(1), fake_member(2), fake_member(3)
    view = sb.ChoiceView(volley, me, [a, b])
    first, second, third = (fake_interaction(me) for _ in range(3))

    await view.set_choice(first, THROW, 2)
    assert volley.choices == {1: (THROW, 2)} and volley.interactions[1] is first
    await view.set_choice(second, THROW, 3)
    assert volley.choices == {1: (THROW, 3)}
    await view.set_choice(third, COVER, None)
    assert volley.choices == {1: (COVER, None)} and volley.interactions[1] is third  # latest, for the follow-up
    assert "player3" in second.response.edit_message.call_args.kwargs["content"]


async def test_a_choice_after_the_volley_landed_is_refused():
    volley = sb.Volley(deadline=0, closed=True)
    me = fake_member(1)
    view = sb.ChoiceView(volley, me, [fake_member(2)])
    interaction = fake_interaction(me)

    await view.set_choice(interaction, THROW, 2)

    assert volley.choices == {}
    assert "Too late" in interaction.response.edit_message.call_args.kwargs["content"]


async def test_only_the_owner_can_use_their_private_menu():
    me, other = fake_member(1), fake_member(2)
    view = sb.ChoiceView(sb.Volley(deadline=sb.time.monotonic() + 60), me, [other])
    assert await view.interaction_check(fake_interaction(me)) is True
    assert await view.interaction_check(fake_interaction(other)) is False


async def test_a_player_with_no_other_players_can_only_take_cover():
    view = sb.ChoiceView(sb.Volley(deadline=sb.time.monotonic() + 60), fake_member(1), [])
    assert not any(isinstance(item, sb.TargetSelect) for item in view.children)


async def test_the_cover_menu_lists_the_voters_and_returns_the_pick():
    view = sb.ReflectView([fake_member(5), fake_member(6)])
    select = view.children[0]
    assert [o.value for o in select.options] == ["5", "6"]
    interaction = fake_interaction(fake_member(9))
    interaction.data = {"values": ["6"]}
    await view._select(interaction)
    assert view.picked == 6



class FakeGuild:
    def __init__(self, members):
        self.members = {m.id: m for m in members}

    def get_member(self, uid):
        return self.members.get(uid)


@pytest.fixture
def game(monkeypatch):
    """A cog with five players, with role changes and stat storage replaced by recorders"""
    players = [fake_member(i) for i in range(1, 6)]
    for m in players:
        m.mention = f"<@{m.id}>"
    role = types.SimpleNamespace(members=players)
    hit_role = types.SimpleNamespace(members=[])
    channel = mock.Mock()
    channel.send = mock.AsyncMock()
    cog = sb.Snowball(mock.Mock())
    cog.hits, cog.bumps = [], []

    async def set_hit(member, *_):
        cog.hits.append(member.id)
        return True

    monkeypatch.setattr(cog, "_set_hit", set_hit)
    monkeypatch.setattr(cog, "_bump", lambda user, name, n=1: cog.bumps.append((user.id, name, n)))
    cog.args = (channel, FakeGuild(players), role, hit_role)
    return cog, channel


async def test_landing_hits_the_most_targeted_player_and_announces_it(game):
    cog, channel = game
    volley = sb.Volley(deadline=0, choices={1: (THROW, 3), 2: (THROW, 3), 4: (THROW, 5), 3: (THROW, 1)})

    await cog._land(volley, *cog.args)

    assert cog.hits == [3]
    assert sorted(cog.bumps) == [(1, "landed", 1), (2, "landed", 1)]
    text = channel.send.call_args.args[0]
    assert "<@3>" in text and "2 snowballs" in text and "(4 thrown, 0 in cover)" in text


async def test_landing_on_a_player_in_cover_hits_the_voter_they_pick(game, monkeypatch):
    cog, channel = game
    volley = sb.Volley(deadline=0, choices={1: (THROW, 3), 2: (THROW, 3), 3: (COVER, None)})
    asked = mock.AsyncMock(return_value=2)
    monkeypatch.setattr(cog, "_ask_reflect", asked)

    await cog._land(volley, *cog.args)

    assert asked.await_args.args[1].voters == [1, 2]
    assert cog.hits == [2]
    assert cog.bumps == [(3, "landed", 1)]  # the player in cover gets the credit
    text = channel.send.call_args.args[0]
    assert "ducked" in text and "<@2>" in text


async def test_throws_at_players_who_left_the_fight_do_not_count(game):
    cog, channel = game
    volley = sb.Volley(deadline=0, choices={1: (THROW, 99), 2: (THROW, 99), 4: (THROW, 5)})

    await cog._land(volley, *cog.args)

    assert cog.hits == [5]


async def test_landing_with_no_throws_hits_nobody(game):
    cog, channel = game
    await cog._land(sb.Volley(deadline=0, choices={1: (COVER, None)}), *cog.args)
    assert cog.hits == [] and "Nobody threw" in channel.send.call_args.args[0]


def test_timings_can_be_overridden_from_the_environment(monkeypatch):
    monkeypatch.setenv("SNOWBALL_WINDOW", "30")
    assert sb._env("WINDOW", 180) == 30
    assert sb._env("HIT_TIME", 1200) == 1200  # unset: the default


@pytest.mark.parametrize("bad", ["", "abc", "0", "-5", "1.5"])
def test_bad_environment_values_fall_back_to_the_default(bad, monkeypatch, caplog):
    monkeypatch.setenv("SNOWBALL_WINDOW", bad)
    assert sb._env("WINDOW", 180) == 180
    assert "SNOWBALL_WINDOW" in caplog.text


def test_every_command_is_hybrid():
    cog = sb.Snowball(mock.Mock())
    commands = cog.get_commands()
    assert {c.name for c in commands} == {"snow_rankings", "snow_volley", "snow_end"}
    assert all(isinstance(c, sb.commands.HybridCommand) for c in commands)
    # slash versions of the admin commands are hidden from non-admins; rankings is for everyone
    tree = {c.name: c.app_command for c in commands}
    assert tree["snow_rankings"].default_permissions is None
    assert tree["snow_volley"].default_permissions.administrator
    assert tree["snow_end"].default_permissions.administrator
