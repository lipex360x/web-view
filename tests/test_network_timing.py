"""`NetworkEntry.timing_ms` holds the time of a request that ended."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from web_view import cdp

FETCH = "path => fetch(path).then(response => response.text()).catch(() => 'failed')"


def _respond(handler: BaseHTTPRequestHandler) -> None:
    body = b"<h1>page</h1>"
    missing = 100 if handler.path == "/cut" else 0
    handler.send_response(404 if handler.path == "/missing" else 200)
    handler.send_header("Content-Type", "text/html")
    handler.send_header("Content-Length", str(len(body) + missing))
    handler.end_headers()
    handler.wfile.write(body)


_HANDLER = type(
    "Handler",
    (BaseHTTPRequestHandler,),
    {"do_GET": _respond, "log_message": lambda *_: None},
)


@pytest.fixture
def site() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _HANDLER)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("path", ["/data", "/missing"])
@pytest.mark.parametrize("capture_bodies", [True, False])
def test_a_request_that_ended_has_its_time(
    browser_page: Any, site: str, path: str, capture_bodies: bool
) -> None:
    browser_page.goto(site)
    with (
        cdp.network_recorder(browser_page, capture_bodies=capture_bodies) as recorder,
        browser_page.expect_request_finished() as finished,
    ):
        browser_page.evaluate(FETCH, path)
    (entry,) = recorder.entries
    assert entry.error is None
    assert entry.timing_ms is not None and entry.timing_ms > 0
    assert entry.timing_ms == finished.value.timing["responseEnd"]


@pytest.mark.parametrize("path", ["/cut", "http://127.0.0.1:1/"])
def test_a_request_that_failed_has_no_time(browser_page: Any, site: str, path: str) -> None:
    browser_page.goto(site)
    with (
        cdp.network_recorder(browser_page, capture_bodies=False) as recorder,
        browser_page.expect_event("requestfailed"),
    ):
        assert browser_page.evaluate(FETCH, path) == "failed"
    (entry,) = recorder.entries
    assert entry.error
    assert entry.timing_ms is None


class _Page:
    def __init__(self) -> None:
        self.listeners: dict[str, Any] = {}
        self.on = self.add_listener

    def add_listener(self, event: str, listener: Any) -> None:
        self.listeners[event] = listener

    def remove_listener(self, event: str, listener: Any) -> None:
        assert self.listeners.pop(event) == listener


class _Request:
    def __init__(self, name: str, response_end: float) -> None:
        self.url = f"https://example.com/{name}"
        self.method = "GET"
        self.headers: dict[str, str] = {}
        self.post_data = None
        self.timing = {"responseEnd": response_end}


def test_a_time_that_the_browser_does_not_know_stays_none() -> None:
    page = _Page()
    with cdp.network_recorder(
        page, url_predicate=lambda address: "skipped" not in address
    ) as recorder:
        for request in (_Request("unknown", -1), _Request("open", 5), _Request("skipped", 5)):
            page.listeners["request"](request)
            if "open" not in request.url:
                page.listeners["requestfinished"](request)
    assert [(entry.request_url[-7:], entry.timing_ms) for entry in recorder.entries] == [
        ("unknown", None),
        ("om/open", None),
    ]
    assert page.listeners == {}


def test_the_docstring_of_the_entry_says_when_there_is_no_time() -> None:
    text = " ".join((cdp.NetworkEntry.__doc__ or "").split())
    assert "`timing_ms`" in text
    assert "`None` for a request that failed or did not end" in text
