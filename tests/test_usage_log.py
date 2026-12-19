"""With `WEB_VIEW_USAGE_LOG` set, each run of `web-view` adds one line to that file."""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
from hashlib import sha256
from importlib import metadata
from pathlib import Path
from typing import Any

import pytest

from web_view.cli import main

from .conftest import FakeInstance, make_fake_page

FIELDS = ["started", "seconds", "command", "arguments", "exit", "error", "version"]
SCRIPT_FIELDS = ["script_sha", "script_characters", "script_start"]
TITLE = "document.title"
LONG_SCRIPT = "document.querySelector('main')  // " + "private " * 40
RUN_CLI = "import sys; from web_view.cli import main; sys.exit(main())"


@pytest.fixture
def log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    destination = tmp_path / "new" / "directory" / "usage.jsonl"
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", str(destination))
    return destination


@pytest.fixture
def one_tab(fake_cdp: dict[str, Any]) -> dict[str, Any]:
    fake_cdp["instances"] = [FakeInstance(pid=1, port=9500)]
    fake_cdp["pages"] = [make_fake_page(page_url="https://example.com/")]
    fake_cdp["evaluate_result"] = "content of the page"
    return fake_cdp


def _lines(log: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def _only_line(log: Path) -> dict[str, Any]:
    lines = _lines(log)
    assert len(lines) == 1
    return lines[0]


def _usage_error(*tokens: str) -> None:
    with pytest.raises(SystemExit) as stop:
        main(list(tokens))
    assert stop.value.code == 2


@pytest.mark.parametrize("value", [None, ""])
def test_no_file_without_the_variable(
    one_tab: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    value: str | None,
) -> None:
    monkeypatch.chdir(tmp_path)
    if value is not None:
        monkeypatch.setenv("WEB_VIEW_USAGE_LOG", value)
    assert main(["eval", "--js", TITLE]) == 0
    assert capsys.readouterr() == ('"content of the page"\n', "")
    assert list(tmp_path.iterdir()) == []


def test_a_run_adds_one_line_with_the_fields_in_order(
    one_tab: dict[str, Any], log: Path, capsys: Any
) -> None:
    assert main(["eval", "--js", TITLE, "--port", "9500"]) == 0
    assert capsys.readouterr() == ('"content of the page"\n', "")
    line = _only_line(log)
    assert list(line) == FIELDS + SCRIPT_FIELDS
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", line["started"])
    assert line["seconds"] == round(line["seconds"], 1)
    assert line["command"] == "eval"
    assert line["arguments"] == ["--js", "<script>", "--port", "9500"]
    assert (line["exit"], line["error"]) == (0, "")
    assert line["version"] == metadata.version("web-view")
    assert line["script_sha"] == sha256(TITLE.encode()).hexdigest()[:12]
    assert (line["script_characters"], line["script_start"]) == (14, TITLE)
    assert "content of the page" not in log.read_text()


def test_runs_only_add_lines(one_tab: dict[str, Any], log: Path) -> None:
    main(["eval", "--js", TITLE])
    first = log.read_bytes()
    main(["eval", "--js", TITLE])
    assert log.read_bytes().startswith(first)
    assert len({line["script_sha"] for line in _lines(log)}) == 1
    assert len(_lines(log)) == 2


def test_the_file_is_readable_only_by_its_owner(one_tab: dict[str, Any], log: Path) -> None:
    main(["eval", "--js", TITLE])
    assert log.stat().st_mode & 0o077 == 0


def test_a_tilde_in_the_variable_is_the_home_directory(
    one_tab: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", "~/usage.jsonl")
    main(["eval", "--js", TITLE])
    assert len(_lines(tmp_path / "usage.jsonl")) == 1


def test_every_source_of_a_script_gives_the_same_digest(
    one_tab: dict[str, Any], log: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script_path = tmp_path / "script.js"
    script_path.write_text(TITLE, encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO(TITLE))
    main(["eval", "--js", TITLE])
    main(["eval", f"--js={TITLE}"])
    main(["eval", "--js", "-"])
    main(["eval", "--js-file", str(script_path)])
    lines = _lines(log)
    scripts = [[line[field] for field in SCRIPT_FIELDS] for line in lines]
    assert scripts == [[sha256(TITLE.encode()).hexdigest()[:12], 14, TITLE]] * 4
    assert [line["arguments"] for line in lines] == [
        ["--js", "<script>"],
        ["--js=<script>"],
        ["--js", "<script>"],
        ["--js-file", str(script_path)],
    ]


def test_a_long_script_keeps_its_first_80_characters_on_one_line(
    one_tab: dict[str, Any], log: Path
) -> None:
    script = ("first();\n\t second();\n" * 30)[:500]
    main(["eval", "--js", script])
    line = _only_line(log)
    assert line["script_characters"] == 500
    assert line["script_start"] == ("first(); second(); " * 10)[:80]


def test_a_script_that_is_not_valid_text_is_logged(one_tab: dict[str, Any], log: Path) -> None:
    main(["eval", "--js", "'\udcff'"])
    assert _only_line(log)["script_start"] == "'?'"


def test_a_failed_command_logs_its_first_error_line(fake_cdp: dict[str, Any], log: Path) -> None:
    assert main(["do", "--debug", "click", "--selector", "#save", "--port", "9501"]) == 1
    line = _only_line(log)
    assert list(line) == FIELDS
    assert line["command"] == "do click"
    assert line["arguments"] == ["--debug", "--selector", "#save", "--port", "9501"]
    assert (line["exit"], line["error"]) == (1, "No CDP Chrome instance on port 9501.")


def test_an_error_line_has_at_most_200_characters(fake_cdp: dict[str, Any], log: Path) -> None:
    main(["eval", "--js-file", "missing" * 50])
    line = _only_line(log)
    assert line["error"].startswith("error: cannot read --js-file 'missing")
    assert len(line["error"]) == 200
    assert list(line) == FIELDS


def test_a_warning_of_a_run_that_worked_is_not_an_error(
    one_tab: dict[str, Any], log: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setattr("web_view.cdp.aria_snapshot", lambda *_, **_options: "- text: long")
    assert main(["snap", "--stdout", "--max-chars", "3"]) == 0
    assert "warning: snapshot truncated" in capsys.readouterr().err
    assert _only_line(log)["error"] == ""


@pytest.mark.parametrize(
    ("failure", "status"), [(RuntimeError("content of the page"), 1), (KeyboardInterrupt(), 130)]
)
def test_an_unexpected_error_is_logged_without_its_message(
    one_tab: dict[str, Any], log: Path, failure: BaseException, status: int
) -> None:
    one_tab["connect_raises"] = failure
    with pytest.raises(type(failure)):
        main(["eval", "--js", TITLE])
    line = _only_line(log)
    assert (line["exit"], line["error"]) == (status, "Traceback (most recent call last):")
    assert line["script_start"] == TITLE


@pytest.mark.parametrize(
    ("tokens", "command", "arguments", "error"),
    [
        (["state", "--bogus"], "state", ["--bogus"], "unrecognized arguments: --bogus"),
        (["tab", "new", "--bogus"], "tab new", ["--bogus"], "unrecognized arguments: --bogus"),
        (["do"], "do", [], "the following arguments are required: <verb>"),
        ([], "", [], "the following arguments are required: <command>"),
        (["bogus", "eval"], "", ["bogus", "eval"], "invalid choice: 'bogus'"),
        (["do", "bogus", "click"], "do", ["bogus", "click"], "invalid choice: 'bogus'"),
    ],
)
def test_a_usage_error_logs_the_message_of_the_parser(
    log: Path, capsys: Any, tokens: list[str], command: str, arguments: list[str], error: str
) -> None:
    _usage_error(*tokens)
    line = _only_line(log)
    assert list(line) == FIELDS
    assert (line["command"], line["arguments"], line["exit"]) == (command, arguments, 2)
    assert error in line["error"]
    assert line["error"] in capsys.readouterr().err


def test_the_tokens_of_the_process_are_logged(log: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["web-view", "state", "--bogus"])
    with pytest.raises(SystemExit):
        main()
    assert _only_line(log)["arguments"] == ["--bogus"]


@pytest.mark.parametrize(
    "tokens",
    [
        ["eval", "--js", LONG_SCRIPT, "--bogus"],
        ["eval", f"--js={LONG_SCRIPT}", "--bogus"],
        ["eval", f"--j={LONG_SCRIPT}"],
        ["eval", "--j", LONG_SCRIPT],
        ["eval", LONG_SCRIPT],
        ["eval", "--", LONG_SCRIPT],
        ["eval", "--js", "main", LONG_SCRIPT, "main"],
        ["eval", "--script", LONG_SCRIPT],
        ["eval", f"--script={LONG_SCRIPT}"],
        ["eval", "--port", "9500", LONG_SCRIPT],
        ["eval", "--port=9500", LONG_SCRIPT],
        ["evaluate", "--js", LONG_SCRIPT],
        ["inspect", "--js", LONG_SCRIPT],
        ["--port", "9500", "eval", "--js", LONG_SCRIPT],
    ],
)
def test_a_usage_error_never_holds_a_whole_script(log: Path, tokens: list[str]) -> None:
    _usage_error(*tokens)
    text = log.read_text()
    assert "private private private private private private" not in text
    line = _only_line(log)
    assert "<script>" in " ".join(line["arguments"])
    assert len(line.get("script_start", "")) <= 80


def test_a_usage_error_keeps_the_options_next_to_the_script(log: Path) -> None:
    _usage_error("eval", "--js", TITLE, "--fra", "0", "--port=9500", "--bogus")
    line = _only_line(log)
    assert line["arguments"] == ["--js", "<script>", "--fra", "0", "--port=9500", "--bogus"]
    assert line["error"] == "web-view: error: unrecognized arguments: --bogus"
    assert line["script_start"] == TITLE


def test_an_option_after_js_is_not_a_script(log: Path) -> None:
    _usage_error("eval", "--js", "--port", "9500")
    line = _only_line(log)
    assert line["arguments"] == ["--js", "--port", "9500"]
    assert list(line) == FIELDS


@pytest.mark.parametrize(
    "tokens",
    [["-h"], ["--version"], ["eval", "-h"], ["do", "click", "--help"], ["usage", "--bogus"]],
)
def test_help_and_version_and_usage_leave_no_line(log: Path, tokens: list[str]) -> None:
    with pytest.raises(SystemExit):
        main(tokens)
    assert not log.exists()


def test_usage_leaves_no_line(log: Path) -> None:
    assert main(["usage"]) == 0
    assert not log.exists()


def test_a_log_that_cannot_be_written_only_adds_a_warning(
    one_tab: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    (tmp_path / "file").write_text("")
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", str(tmp_path / "file" / "usage.jsonl"))
    assert main(["eval", "--js", TITLE]) == 0
    captured = capsys.readouterr()
    assert captured.out == '"content of the page"\n'
    assert re.fullmatch(r"warning: the usage log was not written: .+\n", captured.err)


def test_a_log_that_cannot_be_written_keeps_the_exit_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", str(tmp_path))
    _usage_error("state", "--bogus")
    error_lines = capsys.readouterr().err.splitlines()
    assert "unrecognized arguments: --bogus" in error_lines[-2]
    assert error_lines[-1].startswith("warning: the usage log was not written: ")


def test_runs_at_the_same_time_do_not_mix_their_lines(tmp_path: Path) -> None:
    log = tmp_path / "usage.jsonl"
    environment = {**os.environ, "WEB_VIEW_USAGE_LOG": str(log)}
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", RUN_CLI, "issue", "facts", f"--bogus{number}", "x" * 9000],
            env=environment,
            stderr=subprocess.DEVNULL,
        )
        for number in range(8)
    ]
    assert [process.wait(timeout=60) for process in processes] == [2] * 8
    assert {line["arguments"][0] for line in _lines(log)} == {f"--bogus{i}" for i in range(8)}


def _cli(log: Path | None, *tokens: str, script: str = "") -> subprocess.CompletedProcess[str]:
    environment = {**os.environ}
    if log is not None:
        environment["WEB_VIEW_USAGE_LOG"] = str(log)
    return subprocess.run(
        [sys.executable, "-c", RUN_CLI, *tokens],
        env=environment,
        input=script,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_real_chrome_runs_print_the_same_with_and_without_the_log(
    chrome_port: int, tmp_path: Path
) -> None:
    log = tmp_path / "usage.jsonl"
    port = ("--port", str(chrome_port))
    page = "data:text/html,<title>Secret title</title><button>Save</button>"
    assert _cli(None, "navigate", "--url", page, *port).returncode == 0
    runs = [
        (("state", *port), "", 0),
        (("eval", "--js", "-", *port), TITLE, 0),
        (("eval", "--js", "throw new Error(document.title)", *port), "", 1),
        (("do", "click", "--role", "button", "--name", "No", "--timeout", "1", *port), "", 1),
    ]
    for tokens, script, status in runs:
        plain = _cli(None, *tokens, script=script)
        logged = _cli(log, *tokens, script=script)
        assert (plain.returncode, logged.returncode) == (status, status)
        assert plain.stdout == logged.stdout
        assert plain.stderr.splitlines()[:1] == logged.stderr.splitlines()[:1]
    lines = _lines(log)
    assert [line["command"] for line in lines] == ["state", "eval", "eval", "do click"]
    assert [line["exit"] for line in lines] == [0, 0, 1, 1]
    assert lines[1]["script_start"] == TITLE
    assert lines[2].pop("error") == "error: the script failed: Error: Secret title"
    assert lines[3]["error"].startswith("timeout: click on role 'button', name 'No'")
    assert lines[3]["seconds"] >= 1
    assert "Secret title" not in json.dumps(lines)
