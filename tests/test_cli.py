"""The command line, from arguments to exit code."""

from __future__ import annotations

import pytest
from conftest import FakeRunner

from a2ui_server import cli
from a2ui_server.canvas import CanvasError
from a2ui_server.steps import Mode, State, Status, StepResult


@pytest.mark.parametrize(
    ("arguments", "mode"), [([], Mode.INSTALL), (["--check"], Mode.CHECK), (["--doctor"], Mode.DOCTOR)]
)
def test_the_mode_and_settings_reach_the_steps(arguments, mode, tmp_path, monkeypatch, capsys):
    seen = {}

    def build(settings, _runner, _profile, chosen, **_):
        seen.update(settings=settings, mode=chosen)
        return []

    monkeypatch.setattr(cli, "build_steps", build)
    assert cli.main([*arguments, "--port", "9000", "--data-dir", str(tmp_path)]) == cli.EXIT_OK
    assert (seen["mode"], seen["settings"].port, seen["settings"].data_dir) == (mode, 9000, tmp_path.resolve())
    assert f"a2ui-server {mode.value}" in capsys.readouterr().out


def test_a_missing_podman_stops_the_run(monkeypatch, capsys):
    monkeypatch.setattr(cli, "SubprocessRunner", FakeRunner)
    assert cli.main(["--check"]) == cli.EXIT_FAILED
    assert "[FAIL] Podman: podman not found" in capsys.readouterr().out


def test_open_reports_success_and_problems(monkeypatch, capsys):
    monkeypatch.setattr(cli, "show_surface", lambda url, *_: f"opened {url}")
    assert cli.main(["--open", "http://127.0.0.1:8780/#/ops"]) == cli.EXIT_OK
    assert "opened" in capsys.readouterr().out

    def fail(*_):
        raise CanvasError("not answering")

    monkeypatch.setattr(cli, "show_surface", fail)
    assert cli.main(["--open", "http://127.0.0.1:8780/#/ops"]) == cli.EXIT_FAILED
    assert "not answering" in capsys.readouterr().out


def test_results_are_printed_with_their_details_indented(capsys):
    cli.print_result(StepResult("Image", Status.ok("built"), changed=True))
    cli.print_result(StepResult("Log", Status.warn("2 errors:\none\ntwo")))
    assert capsys.readouterr().out == "[done] Image: built\n[warn] Log: 2 errors:\n       one\n       two\n"


def test_the_closing_line_counts_what_happened(capsys):
    results = [StepResult("a", Status.ok(""), changed=True), StepResult("b", Status(State.WARN, ""))]
    assert cli.summarize(results, Mode.INSTALL) == cli.EXIT_OK
    assert "1 change(s) made). 1 warning(s)" in capsys.readouterr().out
    assert cli.summarize([StepResult("a", Status.fail(""))], Mode.DOCTOR) == cli.EXIT_FAILED
    assert "1 step(s) failed" in capsys.readouterr().out
