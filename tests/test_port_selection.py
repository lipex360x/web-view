"""Which instance a command without `--port` uses, and what it says when it cannot choose."""

from __future__ import annotations

from typing import Any

import pytest

from web_view.cli import main

from .conftest import FakeInstance, make_fake_page

FIRST = FakeInstance(pid=111, port=9555)
SECOND = FakeInstance(pid=222, port=9556)
UNKNOWN = FakeInstance(pid=333, port=0)

GUIDANCE = """\
error: 2 CDP Chrome instances are running; add --port <port>:
  --port 9555
  --port 9556
web-view list shows what each one has open.
"""
STOP_GUIDANCE = """\
error: 2 CDP Chrome instances are running; add --port <port>:
  web-view stop --port 9555
  web-view stop --port 9556
"""
NO_INSTANCE = "No CDP Chrome instances running.\nStart one with: web-view start\n"

COMMANDS_WITHOUT_PORT = [
    ["snap", "--stdout"],
    ["state"],
    ["eval", "--js", "1"],
    ["inspect", "--selector", "body"],
    ["navigate", "--url", "https://example.com"],
    ["wait", "--text", "Ready"],
    ["resize", "--width", "800", "--height", "600"],
    ["console", "--reload"],
    ["perf", "--reload"],
    ["download", "--url", "https://example.com/report.pdf", "--out", "report.pdf"],
    ["tab", "new"],
    ["tab", "switch", "--tab", "0"],
    ["tab", "close", "--tab", "0"],
    ["do", "click", "--selector", "button"],
    ["do", "press", "--keys", "Enter"],
]


@pytest.fixture
def untouched_cdp(fake_cdp: dict[str, Any]) -> dict[str, Any]:
    fake_cdp["connect_raises"] = AssertionError("the command connected to an instance")
    return fake_cdp


@pytest.mark.parametrize("command", COMMANDS_WITHOUT_PORT, ids=" ".join)
@pytest.mark.parametrize(
    "instances",
    [[FIRST, SECOND], [SECOND, FIRST], [UNKNOWN, FIRST, SECOND]],
    ids=["ascending", "descending", "with-unknown-port"],
)
def test_several_instances_ask_for_a_port(
    untouched_cdp: dict[str, Any], capsys: Any, command: list[str], instances: list[FakeInstance]
) -> None:
    untouched_cdp["instances"] = instances
    assert main(command) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", GUIDANCE)
    assert untouched_cdp["stopped"] == []


@pytest.mark.parametrize("instances", [[FIRST, SECOND], [SECOND, UNKNOWN, FIRST]])
def test_stop_names_itself_for_several_instances(
    untouched_cdp: dict[str, Any], capsys: Any, instances: list[FakeInstance]
) -> None:
    untouched_cdp["instances"] = instances
    assert main(["stop"]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", STOP_GUIDANCE)
    assert untouched_cdp["stopped"] == []


@pytest.mark.parametrize("instances", [[FIRST, UNKNOWN], [UNKNOWN, FIRST]])
def test_the_only_known_port_is_used(
    fake_cdp: dict[str, Any], capsys: Any, instances: list[FakeInstance]
) -> None:
    fake_cdp["instances"] = instances
    fake_cdp["pages"] = [make_fake_page(page_url="https://example.com/", page_title="Example")]
    fake_cdp["evaluate_result"] = {"url": "https://example.com/"}
    assert main(["state"]) == 0
    assert "https://example.com/" in capsys.readouterr().out
    assert main(["stop"]) == 0
    assert fake_cdp["stopped"] == [9555]


@pytest.mark.parametrize("command", [*COMMANDS_WITHOUT_PORT, ["stop"]], ids=" ".join)
def test_an_unknown_port_alone_counts_as_no_instance(
    untouched_cdp: dict[str, Any], capsys: Any, command: list[str]
) -> None:
    untouched_cdp["instances"] = [UNKNOWN]
    assert main(command) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", NO_INSTANCE)
    assert untouched_cdp["stopped"] == []


def test_list_shows_an_unknown_port(untouched_cdp: dict[str, Any], capsys: Any) -> None:
    untouched_cdp["instances"] = [UNKNOWN]
    assert main(["list"]) == 0
    row = capsys.readouterr().out.splitlines()[1]
    assert row.split() == ["333", "0", "-", "?"]


def test_the_issue_guide_does_not_print_a_stop_line_to_copy(capsys: Any) -> None:
    assert main(["issue", "guide"]) == 0
    assert "web-view stop --port" not in capsys.readouterr().out
