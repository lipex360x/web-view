"""`web-view issue facts` prints the versions that an issue needs."""

from __future__ import annotations

import json
import platform
import re
import socket
import threading
import time
from collections.abc import Iterator
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib import metadata
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import sync_playwright

from tests.conftest import browser_executable
from web_view import cdp
from web_view.cli import main

VISIBLE_AGENT = "Mozilla/5.0 (X11) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


@pytest.fixture
def serve() -> Iterator[Any]:
    servers: list[HTTPServer] = []

    def start(answer: bytes, status: int = 200) -> int:
        def respond(handler: BaseHTTPRequestHandler) -> None:
            handler.send_response(status)
            handler.end_headers()
            handler.wfile.write(answer)

        members = {"do_GET": respond, "log_message": lambda *_: None}
        server = HTTPServer(("127.0.0.1", 0), type("Handler", (BaseHTTPRequestHandler,), members))
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return int(server.server_address[1])

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture(scope="module")
def chrome_port(tmp_path_factory: pytest.TempPathFactory) -> Iterator[int]:
    with sync_playwright() as playwright:
        executable = browser_executable(playwright.chromium.executable_path)
    if not Path(executable).is_file():
        pytest.skip("Chrome is unavailable; set WEB_VIEW_TEST_CHROME to its executable")
    port = _free_port()
    process = cdp.start_chrome(
        port=port,
        user_data_dir=tmp_path_factory.mktemp("profile"),
        headless=True,
        binary=executable,
    )
    try:
        yield port
    finally:
        cdp.stop_chrome(process=process)
        process.wait(timeout=15)


def _tabs(port: int) -> list[tuple[str, str]]:
    return [(tab["id"], tab["url"]) for tab in _read(port, "/json/list") if tab["type"] == "page"]


def _read(port: int, path: str) -> Any:
    connection = HTTPConnection("localhost", port, timeout=5)
    try:
        connection.request("GET", path)
        return json.loads(connection.getresponse().read())
    finally:
        connection.close()


def test_facts_without_a_port(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("the command used the network")

    monkeypatch.setattr(socket, "create_connection", refuse)
    assert main(["issue", "facts"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == [
        f"- web-view: {metadata.version('web-view')}",
        f"- Python: {platform.python_version()}",
    ]
    assert re.fullmatch(r"- System: \S+ \S+ \(\w+\)", lines[2])
    assert len(lines) == 3


@pytest.mark.parametrize(
    ("system", "expected"),
    [("Darwin", "macOS 15.2 (arm64)"), ("Linux", "Linux 6.8.0 (arm64)")],
)
def test_system_line(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    system: str,
    expected: str,
) -> None:
    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr(platform, "release", lambda: "6.8.0")
    monkeypatch.setattr(platform, "mac_ver", lambda: ("15.2", ("", "", ""), "arm64"))
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    assert main(["issue", "facts"]) == 0
    assert capsys.readouterr().out.splitlines()[2] == f"- System: {expected}"


def test_facts_of_a_real_headless_chrome_keep_its_tabs(
    chrome_port: int, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _tabs(chrome_port)
    assert main(["issue", "facts", "--port", str(chrome_port)]) == 0
    lines = capsys.readouterr().out.splitlines()
    version = _read(chrome_port, "/json/version")["Browser"].split("/")[1]
    assert lines[3:] == [f"- Chrome on port {chrome_port}: {version}, headless"]
    assert before
    assert _tabs(chrome_port) == before


@pytest.mark.parametrize(
    ("agent", "mode"),
    [
        (VISIBLE_AGENT, "visible"),
        (VISIBLE_AGENT.replace("Chrome/", "HeadlessChrome/"), "headless"),
        (VISIBLE_AGENT.replace("131", "120"), "unknown"),
        ("custom agent", "unknown"),
        (None, "unknown"),
    ],
)
def test_mode_comes_from_the_user_agent(
    serve: Any, capsys: pytest.CaptureFixture[str], agent: str | None, mode: str
) -> None:
    port = serve(json.dumps({"Browser": "Chrome/131.0.6778.86", "User-Agent": agent}).encode())
    assert main(["issue", "facts", "--port", str(port)]) == 0
    assert capsys.readouterr().out.splitlines()[3] == (
        f"- Chrome on port {port}: 131.0.6778.86, {mode}"
    )


def _assert_refused(port: int, capsys: pytest.CaptureFixture[str]) -> None:
    started = time.monotonic()
    assert main(["issue", "facts", "--port", str(port)]) == 1
    assert time.monotonic() - started < 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert f"No CDP Chrome instance on port {port}." in captured.err


def test_port_where_nothing_listens(capsys: pytest.CaptureFixture[str]) -> None:
    _assert_refused(_free_port(), capsys)


def test_port_that_accepts_and_never_answers(capsys: pytest.CaptureFixture[str]) -> None:
    with socket.create_server(("127.0.0.1", 0)) as listener:
        _assert_refused(int(listener.getsockname()[1]), capsys)


def test_port_number_out_of_range(capsys: pytest.CaptureFixture[str]) -> None:
    _assert_refused(99999, capsys)


@pytest.mark.parametrize(
    ("answer", "status"),
    [(b"<html>", 200), (b"[]", 200), (b"{}", 200), (b'{"Browser": 5}', 200), (b"{}", 404)],
)
def test_server_that_is_not_chrome(
    serve: Any, capsys: pytest.CaptureFixture[str], answer: bytes, status: int
) -> None:
    _assert_refused(serve(answer, status), capsys)
