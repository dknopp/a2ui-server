"""Running real commands, with this Python as the program."""

from __future__ import annotations

import sys

import pytest

from a2ui_server.runner import COMMAND_NOT_FOUND, CommandError, CommandResult, SubprocessRunner


def test_output_and_exit_code_are_captured(tmp_path):
    code = "import os, sys; print('ünï', os.path.basename(os.getcwd())); print('bad', file=sys.stderr); sys.exit(3)"
    result = SubprocessRunner().run([sys.executable, "-X", "utf8", "-c", code], cwd=tmp_path)
    assert (result.returncode, result.ok) == (3, False)
    assert result.output() == f"ünï {tmp_path.name}\nbad"


def test_a_missing_program_and_a_timeout_are_results_not_exceptions():
    assert SubprocessRunner().run(["no-such-program-a2ui"]).returncode == COMMAND_NOT_FOUND
    slow = SubprocessRunner().run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.5)
    assert not slow.ok
    assert "timed out after 0.5 s" in slow.stderr


def test_require_shows_the_end_of_the_output():
    fine = CommandResult(0, "yes")
    assert fine.require("it") is fine
    with pytest.raises(CommandError) as caught:
        CommandResult(1, "first\nsecond\nthird").require("podman build", lines=2)
    assert str(caught.value) == "podman build failed:\nsecond\nthird"
