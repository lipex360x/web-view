"""Every command that takes `--port` refuses a number that is not a port.

The commands come from the parser, so a new command is covered without a change here.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pytest

from web_view import cdp
from web_view.cli import _build_parser, main
from web_view.cli._issue import _facts

from .conftest import FakeInstance, run_cli

LAST_PORT = 65535
NOT_A_PORT = [-1, LAST_PORT + 1, 70000]
VALUES = {
    "--url": "https://example.com/",
    "--out": "report.pdf",
    "--js": "1",
    "--text": "Ready",
    "--width": "800",
    "--height": "600",
    "--keys": "Enter",
    "--tab": "0",
    "--from": "button:One",
    "--to": "button:Two",
    "--file": __file__,
}


def _commands(parser: argparse.ArgumentParser, *names: str) -> dict[str, argparse.ArgumentParser]:
    found = {" ".join(names): parser} if "--port" in parser._option_string_actions else {}
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                found.update(_commands(child, *names, name))
    return found


def _required_options(parser: argparse.ArgumentParser) -> list[str]:
    groups = [group for group in parser._mutually_exclusive_groups if group.required]
    names = [action.option_strings[0] for action in parser._actions if action.required]
    for group in groups:
        choices = [name for action in group._group_actions for name in action.option_strings]
        names.append(next(name for name in choices if name in VALUES))
    return [token for name in names for token in (name, VALUES[name])]


COMMANDS = _commands(_build_parser())


def _line(command: str, port: int) -> str:
    if port == 0:
        return (
            "error: port 0 means that the port of an instance is not known; "
            f"web-view {command} needs a real port\n"
        )
    return f"error: {port} is not a port; give a number from 1 to 65535\n"


def _fail(*_: Any, **_options: Any) -> None:
    raise AssertionError("the command looked for an instance")


@pytest.fixture
def no_instance_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("list_cdp_instances", "connect", "start_chrome", "stop_chrome"):
        monkeypatch.setattr(cdp, name, _fail)
    monkeypatch.setattr(_facts, "read_version_endpoint", _fail)


def test_the_parser_gives_the_commands_that_take_a_port() -> None:
    assert len(COMMANDS) >= 26
    assert {"start", "stop", "snap", "eval", "do click", "tab new", "issue facts"} <= set(COMMANDS)


@pytest.mark.usefixtures("no_instance_lookup")
@pytest.mark.parametrize("port", [0, *NOT_A_PORT])
@pytest.mark.parametrize("command", COMMANDS)
def test_a_command_refuses_a_number_that_is_not_a_port(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: Any,
    command: str,
    port: int,
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    options = _required_options(COMMANDS[command])
    assert main([*command.split(), *options, "--port", str(port)]) == 1
    assert capsys.readouterr() == ("", _line(command, port))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("port", [1, LAST_PORT])
def test_the_first_and_the_last_port_are_accepted(
    fake_cdp: dict[str, Any], capsys: Any, port: int
) -> None:
    fake_cdp["instances"] = [FakeInstance(pid=111, port=port)]
    assert main(["stop", "--port", str(port)]) == 0
    assert capsys.readouterr().err == ""
    assert fake_cdp["stopped"] == [port]


@pytest.mark.parametrize("port", [0, -1])
def test_the_usage_log_keeps_the_line_of_a_refused_port(tmp_path: Path, port: int) -> None:
    log = tmp_path / "usage.jsonl"
    result = run_cli("snap", "--port", str(port), "--stdout", log=log)
    assert (result.returncode, result.stdout, result.stderr) == (1, "", _line("snap", port))
    assert _line("snap", port).strip() in log.read_text(encoding="utf-8")
