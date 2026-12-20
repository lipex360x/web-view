from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from .conftest import run_cli

ANSWERS = {"/report.pdf": 200, "/missing.pdf": 404, "/broken.pdf": 500}


def _respond(handler: BaseHTTPRequestHandler) -> None:
    body = f"answer of {handler.path}".encode()
    handler.send_response(ANSWERS[handler.path])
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
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _download(port: int, address: str, out: Path) -> tuple[int, str, str]:
    result = run_cli("download", "--port", str(port), "--url", address, "--out", str(out))
    return result.returncode, result.stdout, result.stderr


def _refused(status: int) -> tuple[int, str, str]:
    error = f"error: download failed with HTTP status {status}\n"
    return 1, f"status: {status}\nbytes: 0\n", error


def test_an_error_answer_keeps_the_file(chrome_port: int, site: str, tmp_path: Path) -> None:
    out = tmp_path / "report.pdf"
    out.write_bytes(b"good file\n")
    assert _download(chrome_port, f"{site}/missing.pdf", out) == _refused(404)
    assert out.read_bytes() == b"good file\n"


def test_an_error_answer_creates_no_file_and_no_directory(
    chrome_port: int, site: str, tmp_path: Path
) -> None:
    out = tmp_path / "new" / "report.pdf"
    assert _download(chrome_port, f"{site}/broken.pdf", out) == _refused(500)
    assert list(tmp_path.iterdir()) == []


def test_a_good_answer_replaces_the_file(chrome_port: int, site: str, tmp_path: Path) -> None:
    out = tmp_path / "report.pdf"
    out.write_bytes(b"the longer text of the old file\n")
    body = b"answer of /report.pdf"
    printed = f"status: 200\nbytes: {len(body)}\n"
    assert _download(chrome_port, f"{site}/report.pdf", out) == (0, printed, "")
    assert out.read_bytes() == body
