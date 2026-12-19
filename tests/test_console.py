"""`web-view console` reports the console messages and CSP violations of one page load."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError

from web_view.cli import _console, main

CSP = (
    '<!doctype html>\n<html><head><meta http-equiv="Content-Security-Policy" '
    "content=\"script-src 'self'\"></head>\n"
    "<body><p>CSP test</p><script>console.log('inline ran')</script></body></html>"
)
PAGES = {
    "/csp.html": CSP,
    "/hello.html": "<!doctype html><script>console.log('hello')</script>",
    "/throw.html": "<!doctype html><script>throw new Error('boom')</script>",
    "/empty.html": "<!doctype html><p>No script</p>",
    "/levels.html": """<!doctype html><script>
      console.info('one'); console.warn('two'); console.error('three');
      console.debug('four'); console.log('count', 2, NaN, true, null, undefined, {a: 1});
    </script>""",
    "/rejection.html": "<!doctype html><script>Promise.reject(new Error('later'))</script>",
    "/binding.html": "<!doctype html><script>console.log(typeof __webViewConsole)</script>",
    "/ticker.html": "<!doctype html><script>setInterval(() => console.log('tick'), 1)</script>",
    "/image.html": (
        "<!doctype html><meta http-equiv='Content-Security-Policy' content=\"img-src 'none'\">"
        "<img src='/blocked.png'>"
    ),
    "/eval.html": (
        "<!doctype html><meta http-equiv='Content-Security-Policy' "
        "content=\"script-src 'unsafe-inline'\"><script>try { eval('1') } catch (_) {}</script>"
    ),
    "/leave.html": (
        "<!doctype html><script>console.log('first page'); location.href = '/hello.html'</script>"
        "<img src='/slow.png'>"
    ),
    "/order.html": (
        "<!doctype html><meta http-equiv='Content-Security-Policy' "
        "content=\"script-src 'nonce-a'\"><body><script nonce='a'>"
        "const blocked = document.createElement('script');"
        "blocked.textContent = '1'; document.body.append(blocked); console.log('later')</script>"
    ),
    "/hang.html": "<!doctype html><img src='/slow.png'>",
}
CSP_ENTRY = {"type": "csp", "directive": "script-src-elem", "blocked": "inline", "line": 3}


def _respond(handler: BaseHTTPRequestHandler) -> None:
    if handler.path == "/slow.png":
        time.sleep(3)
    body = PAGES.get(handler.path, "").encode()
    handler.send_response(200 if handler.path in PAGES else 404)
    handler.send_header("Content-Type", "text/html")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


_HANDLER = type(
    "Handler",
    (BaseHTTPRequestHandler,),
    {"do_GET": _respond, "log_message": lambda *_: None},
)


@pytest.fixture(scope="module")
def site() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _HANDLER)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def console(
    chrome_port: int, capsys: pytest.CaptureFixture[str]
) -> Callable[..., tuple[int, dict[str, Any] | None, str]]:
    def run(*options: str) -> tuple[int, dict[str, Any] | None, str]:
        capsys.readouterr()
        exit_code = main(["console", *options, "--port", str(chrome_port)])
        captured = capsys.readouterr()
        return exit_code, json.loads(captured.out) if captured.out else None, captured.err

    return run


def _load(console: Any, address: str) -> list[dict[str, Any]]:
    exit_code, report, error = console("--url", address)
    assert (exit_code, error) == (0, "")
    assert report is not None
    assert report["url"] == address
    return list(report["entries"])


def test_a_blocked_inline_script_is_a_csp_entry(console: Any, site: str) -> None:
    address = f"{site}/csp.html"
    assert _load(console, address) == [{**CSP_ENTRY, "source": address}]


@pytest.mark.parametrize(
    ("page", "directive", "blocked"),
    [("image.html", "img-src", "{site}/blocked.png"), ("eval.html", "script-src", "eval")],
)
def test_blocked_urls_and_eval_are_csp_entries(
    console: Any, site: str, page: str, directive: str, blocked: str
) -> None:
    entries = _load(console, f"{site}/{page}")
    assert [(entry["directive"], entry["blocked"]) for entry in entries] == [
        (directive, blocked.format(site=site))
    ]


def test_an_allowed_script_logs_a_console_entry(console: Any, site: str) -> None:
    assert _load(console, f"{site}/hello.html") == [
        {"type": "console", "level": "log", "text": "hello"}
    ]


def test_an_uncaught_error_is_an_exception_entry(console: Any, site: str) -> None:
    entries = _load(console, f"{site}/throw.html")
    assert [entry["type"] for entry in entries] == ["exception"]
    assert "boom" in entries[0]["text"]


def test_an_unhandled_rejection_is_an_exception_entry(console: Any, site: str) -> None:
    entries = _load(console, f"{site}/rejection.html")
    assert [entry["type"] for entry in entries] == ["exception"]
    assert "later" in entries[0]["text"]


def test_a_page_with_no_script_has_no_entries(console: Any, site: str) -> None:
    assert _load(console, f"{site}/empty.html") == []


def test_a_page_that_leaves_before_its_load_event_has_no_entries(console: Any, site: str) -> None:
    exit_code, report, error = console("--url", f"{site}/leave.html")
    assert (exit_code, error) == (0, "")
    assert report == {
        "url": f"{site}/hello.html",
        "entries": [{"type": "console", "level": "log", "text": "hello"}],
    }


def test_console_levels_and_values_keep_their_order(console: Any, site: str) -> None:
    entries = _load(console, f"{site}/levels.html")
    assert [(entry["level"], entry["text"]) for entry in entries] == [
        ("info", "one"),
        ("warning", "two"),
        ("error", "three"),
        ("debug", "four"),
        ("log", "count 2 NaN true null undefined Object"),
    ]


def test_a_violation_can_come_after_a_later_message(console: Any, site: str) -> None:
    entries = _load(console, f"{site}/order.html")
    assert [entry["type"] for entry in entries] == ["console", "csp"]


def test_the_page_does_not_see_the_recorder(console: Any, site: str) -> None:
    assert _load(console, f"{site}/binding.html") == [
        {"type": "console", "level": "log", "text": "undefined"}
    ]


def test_reload_reads_the_selected_tab(console: Any, site: str, chrome_port: int) -> None:
    port = ["--port", str(chrome_port)]
    assert main(["navigate", "--url", f"{site}/empty.html", "--tab", "0", *port]) == 0
    assert main(["navigate", "--url", f"{site}/csp.html", "--new-tab", *port]) == 0
    try:
        exit_code, report, _ = console("--reload", "--tab", "csp.html")
        assert exit_code == 0
        assert report == {
            "url": f"{site}/csp.html",
            "entries": [{**CSP_ENTRY, "source": f"{site}/csp.html"}],
        }
    finally:
        main(["tab", "close", "--tab", "csp.html", "-q", *port])


@pytest.mark.parametrize("page", ["csp.html", "hello.html"])
def test_entries_from_before_the_command_are_not_printed(
    console: Any, site: str, page: str
) -> None:
    _load(console, f"{site}/{page}")
    for _ in range(2):
        exit_code, report, _ = console("--reload", "--tab", page)
        assert exit_code == 0
        assert report is not None
        assert len(report["entries"]) == 1


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_messages_of_the_previous_page_are_not_printed(console: Any, site: str, host: str) -> None:
    for _ in range(5):
        _load(console, f"{site}/ticker.html")
        assert _load(console, f"{site.replace('127.0.0.1', host)}/empty.html") == []


@pytest.mark.parametrize("options", [[], ["--reload", "--url", "https://example.com"]])
def test_the_url_or_reload_choice_is_required_once(
    options: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["console", *options, "--port", "9"])
    assert exit_info.value.code == 2
    assert "usage: web-view console" in capsys.readouterr().err


def test_a_navigation_timeout_fails_like_perf(console: Any, site: str) -> None:
    exit_code, report, error = console("--url", f"{site}/hang.html", "--timeout", "0.5")
    assert (exit_code, report) == (1, None)
    assert error == "error: navigation timed out after 0.5 seconds\n"


def test_the_help_describes_the_entries(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["console", "-h"])
    text = capsys.readouterr().out
    for word in ("--url", "--reload", "--tab", "--timeout", "csp", "exception", "load event"):
        assert word in text


def test_a_missing_tab_fails_without_output(console: Any) -> None:
    exit_code, report, error = console("--reload", "--tab", "no-such-tab")
    assert (exit_code, report) == (1, None)
    assert "no-such-tab" in error


def test_a_browser_error_fails_with_its_message(
    console: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(page: Any, arguments: Any) -> None:
        raise PlaywrightError("target closed")

    monkeypatch.setattr(_console, "_capture", fail)
    assert console("--reload") == (1, None, "error: console capture failed: target closed\n")
