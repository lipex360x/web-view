from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from web_view import cdp
from web_view.cli import main

from .conftest import FakeInstance, make_fake_page


def _run(arguments: list[str]) -> int:
    return main(arguments)


def _seed_single(fake_cdp: dict[str, Any], *, page_url: str = "https://x.test") -> SimpleNamespace:
    page = make_fake_page(page_url=page_url)
    fake_cdp["instances"] = [FakeInstance(pid=111, port=9222)]
    fake_cdp["pages"] = [page]
    return page


def test_evaluate_runs_expression_on_root() -> None:
    calls: list[str] = []
    root = SimpleNamespace(evaluate=lambda expression: calls.append(expression) or ["a", "b"])
    result = cdp.evaluate(root, "document.title")
    assert result == ["a", "b"]
    assert calls == ["document.title"]


def _fake_context(status: int, body: bytes, urls: list[str]) -> SimpleNamespace:
    response = SimpleNamespace(status=status, body=lambda: body)

    def get(source_url: str) -> SimpleNamespace:
        urls.append(source_url)
        return response

    return SimpleNamespace(request=SimpleNamespace(get=get))


@pytest.mark.parametrize("status,body", [(200, b"binary\x00data"), (404, b"not found")])
def test_fetch_resource_returns_response_without_writing(
    status: int, body: bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    sentinel = tmp_path / "existing"
    sentinel.write_bytes(b"unchanged")
    urls: list[str] = []
    context = _fake_context(status, body, urls)

    assert cdp.fetch_resource(context, "https://host/resource") == (status, body)
    assert urls == ["https://host/resource"]
    assert list(tmp_path.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"unchanged"
    assert "fetch_resource" in cdp.__all__


def test_download_resource_writes_body_and_reports(tmp_path: Path) -> None:
    urls: list[str] = []
    context = _fake_context(200, b"video-bytes", urls)
    destination = tmp_path / "nested" / "clip.mp4"
    result = cdp.download_resource(context, "https://host/clip.mp4", destination)
    assert urls == ["https://host/clip.mp4"]
    assert destination.read_bytes() == b"video-bytes"
    assert result == {"status": 200, "bytes": len(b"video-bytes")}


@pytest.mark.parametrize("status", [199, 300, 404, 500])
def test_download_resource_writes_nothing_for_an_error_answer(status: int, tmp_path: Path) -> None:
    existing = tmp_path / "report.pdf"
    existing.write_bytes(b"good file")
    context = _fake_context(status, b"error page", [])
    for destination in (existing, tmp_path / "nested" / "new.pdf"):
        result = cdp.download_resource(context, "https://host/missing", destination)
        assert result == {"status": status, "bytes": 0}
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_bytes() == b"good file"


@pytest.mark.parametrize("status", [200, 299])
def test_download_resource_replaces_the_file_for_a_good_answer(status: int, tmp_path: Path) -> None:
    existing = tmp_path / "report.pdf"
    existing.write_bytes(b"the longer text of the old file")
    result = cdp.download_resource(_fake_context(status, b"new", []), "https://host/", existing)
    assert result == {"status": status, "bytes": 3}
    assert existing.read_bytes() == b"new"


def test_evaluate_and_download_resource_exported() -> None:
    assert "evaluate" in cdp.__all__
    assert "download_resource" in cdp.__all__


def test_eval_prints_json_result(
    fake_cdp: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _seed_single(fake_cdp)
    fake_cdp["evaluate_result"] = ["https://host/a.mp4", "https://host/b.mp4"]
    exit_code = _run(["eval", "--js", "[...document.querySelectorAll('video')].map(v=>v.src)"])
    assert exit_code == 0
    assert capsys.readouterr().out.strip() == json.dumps(
        ["https://host/a.mp4", "https://host/b.mp4"]
    )


def test_eval_honours_frame(fake_cdp: dict[str, Any]) -> None:
    outer = make_fake_page(page_url="file:///course/index.html")
    inner = make_fake_page(page_url="file:///course/index_lms.html")
    outer.frames = [outer, inner]
    fake_cdp["instances"] = [FakeInstance(pid=111, port=9222)]
    fake_cdp["pages"] = [outer]
    fake_cdp["evaluate_result"] = 42
    exit_code = _run(["eval", "--js", "1+1", "--frame", "index_lms"])
    assert exit_code == 0
    assert fake_cdp["evaluate_calls"][0]["root"] is inner


def test_eval_non_serialisable_result_errors(
    fake_cdp: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _seed_single(fake_cdp)
    fake_cdp["evaluate_result"] = object()
    exit_code = _run(["eval", "--js", "window"])
    assert exit_code == 1
    assert capsys.readouterr().err.strip() != ""


def test_download_reports_status_and_bytes(
    fake_cdp: dict[str, Any],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _seed_single(fake_cdp)
    fake_cdp["download_result"] = {"status": 200, "bytes": 2048}
    exit_code = _run(
        ["download", "--url", "https://host/clip.mp4", "--out", str(tmp_path / "clip.mp4")]
    )
    assert exit_code == 0
    output = capsys.readouterr().out
    assert "200" in output
    assert "2048" in output
    call = fake_cdp["download_resource_calls"][0]
    assert call["source_url"] == "https://host/clip.mp4"


def test_download_non_2xx_exits_1(
    fake_cdp: dict[str, Any],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _seed_single(fake_cdp)
    fake_cdp["download_result"] = {"status": 404, "bytes": 12}
    exit_code = _run(["download", "--url", "https://host/missing", "--out", str(tmp_path / "x")])
    assert exit_code == 1
    captured = capsys.readouterr()
    assert "404" in captured.out + captured.err


def test_eval_help_documents_usage(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        _run(["eval", "--help"])
    output = capsys.readouterr().out
    assert "--js" in output
    assert "--frame" in output


def test_download_help_documents_usage(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        _run(["download", "--help"])
    output = capsys.readouterr().out
    assert "--url" in output
    assert "--out" in output


def test_root_help_lists_eval_and_download(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        _run(["--help"])
    output = capsys.readouterr().out
    assert "eval" in output
    assert "download" in output


def test_eval_js_file_reads_expression(
    fake_cdp: dict[str, Any],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _seed_single(fake_cdp)
    fake_cdp["evaluate_result"] = ["clip.mp4"]
    script = tmp_path / "find-media.js"
    script.write_text("[...document.querySelectorAll('video')].map(v => v.src)")
    exit_code = _run(["eval", "--js-file", str(script)])
    assert exit_code == 0
    assert (
        fake_cdp["evaluate_calls"][0]["expression"]
        == "[...document.querySelectorAll('video')].map(v => v.src)"
    )
    assert capsys.readouterr().out.strip() == json.dumps(["clip.mp4"])


def test_eval_js_stdin_reads_expression(
    fake_cdp: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_single(fake_cdp)
    fake_cdp["evaluate_result"] = "Home"
    monkeypatch.setattr("sys.stdin", io.StringIO("document.title"))
    exit_code = _run(["eval", "--js", "-"])
    assert exit_code == 0
    assert fake_cdp["evaluate_calls"][0]["expression"] == "document.title"


def test_eval_js_and_js_file_are_mutually_exclusive(
    fake_cdp: dict[str, Any],
    tmp_path: Path,
) -> None:
    script = tmp_path / "x.js"
    script.write_text("1+1")
    with pytest.raises(SystemExit) as exit_information:
        _run(["eval", "--js", "1+1", "--js-file", str(script)])
    assert exit_information.value.code != 0
    assert fake_cdp["evaluate_calls"] == []


def test_eval_requires_a_js_source(fake_cdp: dict[str, Any]) -> None:
    with pytest.raises(SystemExit) as exit_information:
        _run(["eval"])
    assert exit_information.value.code != 0
    assert fake_cdp["evaluate_calls"] == []


def test_eval_js_file_missing_path_errors(
    fake_cdp: dict[str, Any],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _seed_single(fake_cdp)
    exit_code = _run(["eval", "--js-file", str(tmp_path / "nope.js")])
    assert exit_code == 1
    assert capsys.readouterr().err.strip() != ""
    assert fake_cdp["evaluate_calls"] == []


def test_eval_help_documents_js_file_and_stdin(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        _run(["eval", "--help"])
    output = capsys.readouterr().out
    assert "--js-file" in output
    assert "--js -" in output
