"""The cogs log through `logging`; a stray print() goes to stdout (the service journal), without a level, and
used to dump users' messages and raw event payloads."""

import ast
import pathlib
import types

import pytest
from TDTbot.cogs import events

COGS = sorted((pathlib.Path(__file__).resolve().parents[1] / "cogs").glob("*.py"))


@pytest.mark.parametrize("path", COGS, ids=lambda p: p.name)
def test_cogs_do_not_print(path):
    calls = [
        node.lineno
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print"
    ]
    assert calls == [], f"{path.name}: print() at line(s) {calls}; use the module's logger"


def make_event(content):
    bot = types.SimpleNamespace(user="the bot", find_channel=lambda channel: "log channel")
    cog = types.SimpleNamespace(bot=bot, channel="events")
    message = types.SimpleNamespace(author="someone", id=1, channel="events", content=content)
    return events._Event(message, cog)


def test_a_post_without_the_required_keys_is_logged_not_dumped(capsys, caplog):
    event = make_event("What: Raid night\nWhen: Friday 9pm\nno who line\nbring snacks")

    assert not event  # nothing was registered
    assert 'Missing key "who"' in caplog.text
    assert capsys.readouterr().out == ""


async def test_search_finds_a_phrase_in_the_message(capsys):
    event = make_event("Who: everyone\nWhat: Raid night\nWhen: Friday 9pm\nbring snacks")

    async def content():
        return "Raid Night at nine\nBring Snacks"

    event.content = content

    assert await event.search(["nothing here", "snacks"]) is True
    assert await event.search(["nothing here"]) is False
    assert capsys.readouterr().out == ""
