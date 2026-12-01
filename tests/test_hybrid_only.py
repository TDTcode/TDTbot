"""Only hybrid (or slash) commands: no old-style prefix-only text commands.

A command that exists only as ``tdt$thing`` cannot be found in Discord's slash picker, so every command is a hybrid
command (``commands.hybrid_command`` / ``hybrid_group``) or a plain slash command (``app_commands``).

The loaded commands are checked in ``test_hybrid_commands.py`` (``test_every_command_is_hybrid``); this checks the
source too, so that a command in a cog that fails to load, or one added later in some other way, is still caught.
"""

import ast
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEXT_ONLY_DECORATORS = {"command", "group"}
TEXT_ONLY_RECEIVERS = {"commands", "bot"}  # commands.command(...), bot.command(...), commands.group(...), ...
SKIPPED_DIRS = {"tests", ".venv", "botcore"}  # botcore (a submodule) has its own check


def text_only_decorators(path):
    """(line, source) of each ``commands.command(...)``-style call in a file."""
    tree = ast.parse(path.read_text(), filename=str(path))
    return [
        (node.lineno, f"{node.func.value.id}.{node.func.attr}")
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in TEXT_ONLY_DECORATORS
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in TEXT_ONLY_RECEIVERS
    ]


def test_the_checker_finds_old_style_commands(tmp_path):
    sample = tmp_path / "cog.py"
    sample.write_text(
        "@commands.command()\nasync def a(ctx): ...\n"
        "@commands.group(invoke_without_command=True)\nasync def b(ctx): ...\n"
        "@commands.hybrid_command()\nasync def c(ctx): ...\n"
        "d = commands.command(name='d')(func)\n"
    )
    assert [line for line, _ in text_only_decorators(sample)] == [1, 3, 7]


def test_no_source_file_declares_an_old_style_command():
    sources = [p for p in ROOT.rglob("*.py") if not SKIPPED_DIRS & set(p.relative_to(ROOT).parts)]
    assert sources
    found = {str(p.relative_to(ROOT)): text_only_decorators(p) for p in sources}
    assert {k: v for k, v in found.items() if v} == {}
