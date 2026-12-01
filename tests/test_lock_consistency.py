"""The bot's uv.lock must agree with botcore's (the one in the pinned submodule) on every package they share.

If this fails, the message says which packages differ and the `uv lock` command that fixes it.  It is expected to
fail after the botcore pin is bumped to a commit whose uv.lock changed: re-lock the bot as the message says.
"""

from pathlib import Path

from TDTbot.botcore import lockcheck

ROOT = Path(__file__).resolve().parents[1]


def test_lock_files_exist():
    assert (ROOT / "uv.lock").is_file(), "uv.lock must be tracked in git (see .gitignore)"
    assert (ROOT / "botcore" / "uv.lock").is_file(), "the botcore submodule has no uv.lock"


def test_lock_agrees_with_botcore():
    found = lockcheck.mismatches(ROOT / "uv.lock", ROOT / "botcore" / "uv.lock")
    assert not found, "\n" + lockcheck.report(found)
