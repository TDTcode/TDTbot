"""Regression: Participant.__getitem__/__setitem__ built a KeyError for an invalid key but never raised it, so a
typo silently returned None / stored nothing (and __setitem__'s `if`/`else` pair could never have worked)."""

import pytest
from TDTbot.cogs import snowstorm, wilds

PARTICIPANTS = {"snowstorm": snowstorm.Participant, "wilds": wilds.Participant}


class FakeConfig(dict):
    def set_if_not_set(self, key, value):
        return self.setdefault(key, value)


@pytest.fixture(params=PARTICIPANTS)
def participant(request):
    return PARTICIPANTS[request.param](bot=None, user=None, config=FakeConfig())


def test_unknown_keys_raise(participant):
    with pytest.raises(KeyError):
        participant["no such stat"]
    with pytest.raises(KeyError):
        participant["no such stat"] = 3


def test_stats_can_be_read_and_set(participant):
    name = participant.stat_names[0]
    assert participant[name] == 1  # stats start at 1
    participant[name] = 7
    assert participant[name] == 7
    assert participant.config[participant._stat_base + name] == 7


def test_negative_values_are_rejected(participant):
    with pytest.raises(ValueError):
        participant[participant.stat_names[0]] = -1


def test_items_can_be_read_and_set():
    for module in (snowstorm, wilds):
        item = next(iter(module._items))
        participant = module.Participant(bot=None, user=None, config=FakeConfig())
        assert participant[item] == 0
        participant[item] = 2
        assert participant[item] == 2
