"""A script of `web-view eval` that fails prints one error line, not a traceback."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Error

from web_view import cdp
from web_view.cli import main

PREFIX = "error: the script failed: "
FAILURES = {
    "error": ("(() => { throw new Error('boom') })()", "Error: boom"),
    "text": ("(() => { throw 'plain text' })()", "plain text"),
    "rejection": ("Promise.reject(new Error('later'))", "Error: later"),
    "two-lines": ("(() => { throw new Error('line one\\nline two') })()", "Error: line one"),
    "carriage-return": ("(() => { throw 'line one\\rline two' })()", "line one"),
    "function": ("argument => argument.missing.name", "TypeError: "),
    "async-function": ("async function () { throw new RangeError('far') }", "RangeError: far"),
    "page-call": ("document.querySelector('[')", "SyntaxError: Failed to execute"),
    "null": ("(() => { throw null })()", "null"),
    "empty": ("(() => { throw '' })()", ""),
    "no-text": ("(() => { throw Object.create(null) })()", "a value with no text"),
    "syntax": ("(", "SyntaxError: "),
    "function-syntax": ("function () { return ( }", "SyntaxError: "),
}
LOGGED_FAILURES = {
    "error": ("(() => { throw new Error(document.title) })()", " (Error)"),
    "missing": ("document.title.missing.name", " (TypeError)"),
    "syntax": ("(", " (SyntaxError)"),
    "text": ("(() => { throw document.title })()", ""),
    "name-of-the-page": (
        "(() => { const e = new Error('x'); e.name = document.title; throw e })()",
        "",
    ),
    "rejection": ("Promise.reject(new RangeError(document.title))", " (RangeError)"),
    "text-like-an-error": ("(() => { throw `TypeError: ${document.title}` })()", ""),
    "object-like-an-error": (
        "(() => { throw {name: 'TypeError', message: document.title} })()",
        "",
    ),
    "name-that-starts-like-a-type": (
        "(() => { const e = new Error(); e.name = `Error ${document.title}`; throw e })()",
        "",
    ),
    "name-that-throws": (
        "(() => { const e = new Error(document.title);"
        " Object.defineProperty(e, 'name', {get() { throw e }}); throw e })()",
        "",
    ),
    "null": ("(() => { throw null })()", ""),
    "subclass": (
        "(() => { class Custom extends TypeError {} throw new Custom(document.title) })()",
        " (TypeError)",
    ),
    "page-call": ("document.querySelector(`[${document.title}`)", " (DOMException)"),
    "page-exception": (
        "(() => { throw new DOMException(document.title, document.title) })()",
        " (DOMException)",
    ),
    "other-frame": (
        "(() => { const frame = document.body.appendChild(document.createElement('iframe'));"
        " throw new frame.contentWindow.URIError(document.title) })()",
        " (URIError)",
    ),
}
OPEN_ENDED = {"function", "page-call", "syntax", "function-syntax"}


@pytest.fixture
def port(chrome_port: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> str:
    document = tmp_path / "page.html"
    document.write_text("<!doctype html><title>Invoice 4711</title><body></body>", encoding="utf-8")
    assert main(["navigate", "--url", document.as_uri(), "--port", str(chrome_port)]) == 0
    capsys.readouterr()
    return str(chrome_port)


@pytest.fixture
def log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    destination = tmp_path / "usage.jsonl"
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", str(destination))
    yield destination


@pytest.mark.parametrize("name", FAILURES)
def test_a_failing_script_prints_one_line(port: str, capsys: Any, name: str) -> None:
    script, message = FAILURES[name]
    argument = ["--argument", "{}"]
    assert main(["eval", f"--js={script}", *argument, "--port", port]) == 1
    output, error = capsys.readouterr()
    assert output == ""
    assert len(error.splitlines()) == 1 and error.endswith("\n")
    if name in OPEN_ENDED:
        assert error.startswith(PREFIX + message) and len(error.strip()) > len(PREFIX + message)
    else:
        assert error == f"{PREFIX}{message}\n"


@pytest.mark.parametrize("name", LOGGED_FAILURES)
def test_the_log_keeps_only_the_type_of_the_error(
    port: str, log: Path, capsys: Any, name: str
) -> None:
    script, error_type = LOGGED_FAILURES[name]
    assert main(["eval", "--js", script, "--port", port]) == 1
    assert capsys.readouterr().err.startswith(PREFIX)
    text = log.read_text(encoding="utf-8")
    line = json.loads(text)
    assert (line["exit"], line["error"]) == (1, f"error: the script failed{error_type}")
    assert "Invoice" not in text


def test_the_log_keeps_the_error_of_a_result_that_is_not_data(
    port: str, log: Path, capsys: Any
) -> None:
    assert main(["eval", "--js", "document.body", "--port", port]) == 1
    error = capsys.readouterr().err
    assert json.loads(log.read_text(encoding="utf-8"))["error"] == error.removesuffix("\n")


def test_a_long_message_is_cut_at_300_characters(port: str, capsys: Any) -> None:
    assert main(["eval", "--js", "(() => { throw 'x'.repeat(301) })()", "--port", port]) == 1
    assert capsys.readouterr() == ("", f"{PREFIX}{'x' * 300}\n")


def test_a_returned_error_is_not_a_failure(port: str, capsys: Any) -> None:
    assert main(["eval", "--js", "({failure: 'boom'})", "--port", port]) == 0
    assert capsys.readouterr() == ('{"failure": "boom"}\n', "")


def test_a_navigation_that_stops_the_script_is_not_a_failure_of_the_script(
    port: str, capsys: Any
) -> None:
    script = "location.reload(); new Promise(resolve => setTimeout(resolve, 10000))"
    with pytest.raises(Error, match="Execution context was destroyed"):
        main(["eval", "--js", script, "--port", port])
    assert PREFIX not in capsys.readouterr().err


def test_the_library_still_raises_the_error_of_playwright(port: str) -> None:
    with cdp.connect(port=int(port)) as (_, context):
        page = cdp.find_page(context, url_contains="")
        with pytest.raises(Error, match="boom"):
            cdp.evaluate(page, "(() => { throw new Error('boom') })()")
