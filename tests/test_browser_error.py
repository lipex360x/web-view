"""A mistake of use, or a refusal of the browser, prints one error line."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Error, TimeoutError

from web_view import cdp
from web_view.cli import main

from .conftest import FakeInstance, make_fake_page, run_cli

PAGE = """<!doctype html><title>Invoice 4711</title>
<h1>One heading</h1>
<button>Twice</button><button>Twice</button><button>Once</button>
<label>Note<input></label><label>Note<input></label>
<label>Tick<input type="checkbox"></label><label>Tick<input type="checkbox"></label>
<input type="file" aria-label="File"><input type="file" aria-label="File">
<p title="one">Invoice 4711 resolved to 7 elements:</p><p>Second text</p>"""
TWO_MATCHES = "error: the target matches 2 elements; give a target that matches 1"
WENT_AWAY = "error: the page went to another address before the script ended"
LEAVES = (
    "(() => { location.href = 'other.html';"
    " return new Promise(resolve => setTimeout(resolve, 5000)) })()"
)
REFUSED = "error: the browser refused the operation"
BLOCKED = "http://127.0.0.1:9/"
BLOCKED_MESSAGE = f"net::ERR_UNSAFE_PORT at {BLOCKED}\n"
BUTTON = ("--role", "button", "--name", "Twice")
AMBIGUOUS = {
    "click-selector": ("click", "--selector", "p"),
    "click-role": ("click", *BUTTON),
    "click-comma": ("click", "--selector", "button:nth-of-type(1),\nbutton:nth-of-type(2)"),
    "click-text-of-the-count": ("click", "--selector", "p, [title='resolved to 9 elements:']"),
    "dblclick-selector": ("dblclick", "--selector", "p"),
    "dblclick-role": ("dblclick", *BUTTON),
    "right-click-selector": ("right-click", "--selector", "p"),
    "right-click-role": ("right-click", *BUTTON),
    "hover-selector": ("hover", "--selector", "p"),
    "hover-role": ("hover", *BUTTON),
    "scroll-selector": ("scroll-into-view", "--selector", "p"),
    "scroll-role": ("scroll-into-view", *BUTTON),
    "fill-selector": ("fill", "--selector", "label input:not([type])", "--value", "text"),
    "fill-role": ("fill", "--role", "textbox", "--name", "Note", "--value", "text"),
    "check-selector": ("check", "--selector", "input[type=checkbox]"),
    "check-role": ("check", "--role", "checkbox", "--name", "Tick"),
    "upload-selector": ("upload", "--selector", "input[type=file]", "--file", __file__),
    "upload-role": ("upload", "--role", "button", "--name", "File", "--file", __file__),
    "drag-from": ("drag", "--from", "button:Twice", "--to", "button:Once"),
    "drag-to": ("drag", "--from", "button:Once", "--to", "button:Twice"),
}


@pytest.fixture
def port(chrome_port: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> str:
    document = tmp_path / "page.html"
    document.write_text(PAGE, encoding="utf-8")
    document.with_name("other.html").write_text("<title>Other page</title>", encoding="utf-8")
    assert main(["navigate", "--url", document.as_uri(), "--port", str(chrome_port)]) == 0
    capsys.readouterr()
    return str(chrome_port)


@pytest.fixture
def log(tmp_path: Path) -> Path:
    return tmp_path / "usage.jsonl"


@pytest.fixture
def one_tab(fake_cdp: dict[str, Any]) -> dict[str, Any]:
    fake_cdp["instances"] = [FakeInstance(pid=1, port=9500)]
    fake_cdp["pages"] = [make_fake_page(page_url="https://example.com/")]
    return fake_cdp


def _assert_one_line(log: Path, *tokens: str, line: str, logged: str | None = None) -> None:
    result = run_cli(*tokens, log=log)
    assert (result.returncode, result.stdout, result.stderr) == (1, "", f"{line}\n")
    entry = log.read_text(encoding="utf-8")
    assert json.loads(entry)["error"] == (line if logged is None else logged)
    assert "Invoice" not in entry


def test_start_on_a_port_in_use(port: str, log: Path, tmp_path: Path) -> None:
    command = ("start", "--port", port, "--user-data-dir", str(tmp_path / "other"), "--headless")
    _assert_one_line(log, *command, line=f"error: port {port} already has a CDP-listening Chrome")


def test_another_failure_of_start_keeps_its_traceback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(**_: Any) -> None:
        raise RuntimeError("Chrome not found")

    monkeypatch.setattr(cdp, "start_chrome", fail)
    with pytest.raises(RuntimeError, match="Chrome not found"):
        main(["start", "--port", "9500", "--user-data-dir", str(tmp_path)])


@pytest.mark.parametrize("selector", ["((", "p:bogus", "p:nth-child(", "engine=text"])
def test_snap_refuses_a_selector_with_the_line_of_inspect(
    port: str, log: Path, tmp_path: Path, selector: str
) -> None:
    inspected = run_cli("inspect", "--selector", selector, "--port", port)
    assert inspected.stderr.startswith("error: Invalid CSS selector: ")
    captures = tmp_path / "captures"
    options = ("--image", "--selector", selector, "--destination-dir", str(captures))
    line = inspected.stderr.removesuffix("\n")
    _assert_one_line(log, "snap", *options, "--port", port, line=line)
    assert not captures.exists()


def test_snap_does_not_blame_the_selector_for_another_error(
    one_tab: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def fail(*_: Any) -> None:
        raise Error("Locator.evaluate_all: Execution context was destroyed")

    one_tab["evaluate_result"] = "Invalid CSS selector: 'text=Save' is not a valid selector."
    monkeypatch.setattr(cdp, "element_boxes", fail)
    assert main(["snap", "--image", "--selector", "text=Save"]) == 1
    assert capsys.readouterr() == ("", "error: Execution context was destroyed\n")


def test_snap_keeps_the_error_of_a_selector_that_the_page_accepts(
    one_tab: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def fail(*_: Any) -> None:
        raise Error("Locator.evaluate_all: Unexpected token while parsing css selector")

    one_tab["evaluate_result"] = ""
    monkeypatch.setattr(cdp, "element_boxes", fail)
    assert main(["snap", "--image", "--selector", "p"]) == 1
    assert capsys.readouterr().err == "error: Unexpected token while parsing css selector\n"


@pytest.mark.parametrize("name", AMBIGUOUS)
def test_a_target_that_matches_two_elements(port: str, capsys: Any, name: str) -> None:
    assert main(["do", *AMBIGUOUS[name], "--port", port]) == 1
    assert capsys.readouterr() == ("", f"{TWO_MATCHES}\n")


def test_the_log_of_a_target_that_matches_two_elements(port: str, log: Path) -> None:
    command = ("do", "click", "--selector", "p", "--port", port)
    _assert_one_line(log, *command, line=TWO_MATCHES)


def test_a_target_that_matches_one_element(port: str) -> None:
    result = run_cli("do", "click", "--selector", "h1", "--port", port)
    assert (result.returncode, result.stdout, result.stderr) == (0, 'clicked: selector="h1"\n', "")


def test_debug_keeps_the_traceback_of_the_browser_library(port: str) -> None:
    result = run_cli("do", "--debug", "click", "--selector", "p", "--port", port)
    assert result.returncode == 1
    assert "Traceback" in result.stderr and "strict mode violation" in result.stderr


def test_a_page_that_goes_away_before_the_script_ends(port: str, log: Path) -> None:
    _assert_one_line(log, "eval", "--js", LEAVES, "--port", port, line=WENT_AWAY)


def test_a_script_that_ends(port: str) -> None:
    result = run_cli("eval", "--js", "document.title", "--port", port)
    assert (result.returncode, result.stdout, result.stderr) == (0, '"Invoice 4711"\n', "")


def test_a_refusal_of_the_browser_that_is_no_special_case(port: str, log: Path) -> None:
    command = ("navigate", "--url", "http://nothing.invalid/", "--port", port)
    line = "error: net::ERR_NAME_NOT_RESOLVED at http://nothing.invalid/"
    _assert_one_line(
        log, *command, line=line, logged="error: the browser refused the operation (Error)"
    )


@pytest.mark.parametrize(
    ("command", "words", "message"),
    [
        (
            ("wait", "--selector", "((", "--timeout", "2"),
            "unable to wait for condition",
            'Unexpected token "(" while parsing css selector "((".',
        ),
        (("console", "--url", BLOCKED), "console capture failed", BLOCKED_MESSAGE),
        (("perf", "--url", BLOCKED), "performance capture failed", BLOCKED_MESSAGE),
    ],
    ids=["wait", "console", "perf"],
)
def test_a_refusal_prints_one_line_with_the_words_of_the_command(
    port: str, log: Path, command: tuple[str, ...], words: str, message: str
) -> None:
    result = run_cli(*command, "--port", port, log=log)
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr.startswith(f"error: {words}: {message}")
    assert result.stderr.count("\n") == 1
    assert json.loads(log.read_text(encoding="utf-8"))["error"] == f"{REFUSED} (Error)"


def test_a_wait_that_ends_by_its_time_limit_keeps_its_line(port: str, log: Path) -> None:
    options = ("--selector", "text=One heading", "--state", "hidden", "--timeout", "1")
    line = "timeout: condition was not satisfied within 1s"
    _assert_one_line(log, "wait", *options, "--port", port, line=line)


@pytest.mark.parametrize(
    ("command", "words"),
    [
        (("wait", "--text", "Ready"), "unable to wait for condition"),
        (("state",), "could not read page state"),
        (("console", "--reload"), "console capture failed"),
        (("perf", "--reload"), "performance capture failed"),
    ],
    ids=["wait", "state", "console", "perf"],
)
def test_a_command_with_its_own_words_cuts_the_message(
    one_tab: dict[str, Any],
    log: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    command: tuple[str, ...],
    words: str,
) -> None:
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", str(log))
    one_tab["connect_raises"] = Error(f"Page.evaluate: {'x' * 301}\nCall log:\n  - Invoice 4711")
    assert main([*command]) == 1
    assert capsys.readouterr() == ("", f"error: {words}: {'x' * 300}\n")
    assert json.loads(log.read_text(encoding="utf-8"))["error"] == f"{REFUSED} (Error)"


def test_perf_names_the_trace_file_that_it_cannot_write(port: str, log: Path) -> None:
    trace = "/no/such/directory/trace.json"
    line = f"error: cannot write --trace '{trace}': [Errno 2] No such file or directory: '{trace}'"
    _assert_one_line(log, "perf", "--reload", "--trace", trace, "--port", port, line=line)


@pytest.mark.parametrize("target", [("--selector", "input"), ("--role", "button", "--name", "Go")])
@pytest.mark.parametrize("path", ["/no/such/file", ""])
def test_upload_refuses_a_file_that_does_not_exist_before_it_connects(
    one_tab: dict[str, Any], capsys: Any, target: tuple[str, ...], path: str
) -> None:
    one_tab["connect_raises"] = AssertionError("the command connected to an instance")
    assert main(["do", "upload", *target, "--file", path]) == 1
    line = f"error: cannot read --file '{path}': [Errno 2] No such file or directory: '{path}'\n"
    assert capsys.readouterr() == ("", line)


@pytest.mark.parametrize(
    ("message", "line"),
    [
        ("Locator.evaluate_all: first\nsecond", "first"),
        ("Invoice 4711: no method", "Invoice 4711: no method"),
        ("example.com: no method", "example.com: no method"),
        ("Page.evaluate: boom", "boom"),
        (
            "net::ERR_FAILED while Page.goto: was running",
            "net::ERR_FAILED while Page.goto: was running",
        ),
        (
            "the server said Retry.later: in 5 minutes",
            "the server said Retry.later: in 5 minutes",
        ),
        ("first\nPage.goto: second", "first"),
        ("APIRequestContext.get: " + "x" * 301, "x" * 300),
        ("", ""),
    ],
)
def test_an_error_of_the_browser_library_prints_its_first_line(
    one_tab: dict[str, Any],
    log: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    message: str,
    line: str,
) -> None:
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", str(log))
    one_tab["connect_raises"] = TimeoutError(message)
    assert main(["inspect"]) == 1
    assert capsys.readouterr() == ("", f"error: {line}\n")
    entry = json.loads(log.read_text(encoding="utf-8"))
    assert entry["exit"] == 1
    assert entry["error"] == "error: the browser refused the operation (TimeoutError)"


def test_an_error_of_another_kind_prints_its_traceback() -> None:
    script = (
        "import sys; from web_view import cdp; from web_view.cli import main\n"
        "def fail(): raise LookupError('a defect')\n"
        "cdp.list_cdp_instances = fail\n"
        "sys.exit(main(['state']))"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 1
    assert result.stderr.startswith("Traceback (most recent call last):")
    assert result.stderr.endswith("LookupError: a defect\n")
