"""`web-view usage` sums the runs of the usage log, shows its size and clears it."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from web_view.cli import main


def _run(command: str, started: str = "2026-12-19T10:00:00Z", **changes: Any) -> dict[str, Any]:
    line = {
        "started": started,
        "seconds": 0.3,
        "command": command,
        "arguments": [],
        "exit": 0,
        "error": "",
        "version": "0.23.0",
    }
    return {**line, **changes}


def _script(name: str, **changes: Any) -> dict[str, Any]:
    fields = {"script_sha": name * 12, "script_characters": 14, "script_start": f"script {name}"}
    return _run("eval", **{**fields, **changes})


@pytest.fixture
def log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    destination = tmp_path / "usage.jsonl"
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", str(destination))
    return destination


def _write(log: Path, *lines: Any) -> None:
    log.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")


def _output(capsys: Any, *options: str) -> str:
    assert main(["usage", *options]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    return str(captured.out)


def _usage(capsys: Any, *options: str) -> str:
    """Return the report without its last line, which names the log."""
    report, start, state = _output(capsys, *options).rpartition("log: ")
    assert start
    assert state.count("\n") == 1
    return report


def _usage_error(capsys: Any, *options: str) -> str:
    with pytest.raises(SystemExit) as stop:
        main(["usage", *options])
    assert stop.value.code == 2
    return str(capsys.readouterr().err)


MADE_UP_LOG = [
    _run("state", "2026-12-17T23:59:59Z"),
    _script("b", started="2026-12-18T00:00:00Z"),
    _script("c"),
    _script("a"),
    _script("a", exit=1),
    _run("do click", seconds=2.0, exit=1, error="timeout: click"),
]


@pytest.mark.parametrize("value", [None, ""])
def test_without_the_variable_it_is_an_error(
    monkeypatch: pytest.MonkeyPatch, capsys: Any, value: str | None
) -> None:
    if value is not None:
        monkeypatch.setenv("WEB_VIEW_USAGE_LOG", value)
    assert main(["usage"]) == 1
    assert capsys.readouterr() == ("", "error: WEB_VIEW_USAGE_LOG is not set\n")


def test_a_missing_or_empty_file_has_no_run(log: Path, capsys: Any) -> None:
    assert _usage(capsys) == "no run in the usage log\n"
    assert not log.exists()
    log.touch()
    assert _usage(capsys) == "no run in the usage log\n"
    assert json.loads(_output(capsys, "--json")) == {
        "commands": [],
        "scripts": [],
        "log": {"path": str(log), "bytes": 0},
    }


def test_a_log_that_cannot_be_read_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", str(tmp_path))
    assert main(["usage"]) == 1
    assert capsys.readouterr().err.startswith("error: cannot read the usage log: ")


def test_it_prints_the_commands_the_scripts_and_the_count(log: Path, capsys: Any) -> None:
    _write(log, *MADE_UP_LOG)
    assert _usage(capsys).splitlines() == [
        "do click: 1 run, 1 failed, 2.0 s in all",
        "eval: 4 runs, 1 failed, 1.2 s in all",
        "state: 1 run, 0 failed, 0.3 s in all",
        "scripts of eval, most used first:",
        f"  2 runs  14 characters  {'a' * 12}  script a",
        f"  1 run  14 characters  {'b' * 12}  script b",
        f"  1 run  14 characters  {'c' * 12}  script c",
        "6 runs since 2026-12-17",
    ]


def test_since_reads_only_that_day_and_later(log: Path, capsys: Any) -> None:
    _write(log, *MADE_UP_LOG)
    lines = _usage(capsys, "--since", "2026-12-18").splitlines()
    assert not any(line.startswith("state") for line in lines)
    assert lines[1] == "eval: 4 runs, 1 failed, 1.2 s in all"
    assert lines[-1] == "5 runs since 2026-12-18"
    assert _usage(capsys, "--since", "2027-01-01") == "no run in the usage log since 2027-01-01\n"


def test_since_uses_the_day_in_utc(log: Path, capsys: Any) -> None:
    _write(log, _run("list", "2026-12-18T23:30:00-03:00"), _run("stop", "2026-12-18T12:00:00"))
    assert _usage(capsys, "--since", "2026-12-19").splitlines() == [
        "list: 1 run, 0 failed, 0.3 s in all",
        "1 run since 2026-12-19",
    ]


def test_since_takes_only_a_date(log: Path, capsys: Any) -> None:
    assert "must be a date as YYYY-MM-DD" in _usage_error(capsys, "--since", "yesterday")


def test_json_gives_the_same_rows(log: Path, capsys: Any) -> None:
    _write(log, *MADE_UP_LOG)
    report = json.loads(_output(capsys, "--json", "--since", "2026-12-18"))
    assert report == {
        "commands": [
            {"command": "do click", "runs": 1, "failed": 1, "seconds": 2.0},
            {"command": "eval", "runs": 4, "failed": 1, "seconds": 1.2},
        ],
        "scripts": [
            {
                "runs": runs,
                "script_characters": 14,
                "script_sha": name * 12,
                "script_start": f"script {name}",
            }
            for runs, name in ((2, "a"), (1, "b"), (1, "c"))
        ],
        "log": {"path": str(log), "bytes": log.stat().st_size},
    }


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        ([59.9], "59.9 s"),
        ([59.9, 0.1], "1 min 00 s"),
        ([125.2], "2 min 05 s"),
        ([119.6], "2 min 00 s"),
        ([3600], "60 min 00 s"),
    ],
)
def test_times_from_a_minute_have_minutes(
    log: Path, capsys: Any, seconds: list[float], text: str
) -> None:
    _write(log, *[_run("wait", seconds=value) for value in seconds])
    assert _usage(capsys).splitlines()[0].endswith(f", 0 failed, {text} in all")


def test_it_prints_at_most_20_scripts(log: Path, capsys: Any) -> None:
    _write(log, *[_script(chr(ord("a") + i)) for i in range(25)])
    rows = [line for line in _usage(capsys).splitlines() if line.startswith("  ")]
    assert [row[-1] for row in rows] == list("abcdefghijklmnopqrst")
    assert len(json.loads(_output(capsys, "--json"))["scripts"]) == 20


def test_a_run_of_eval_without_a_script_is_counted(log: Path, capsys: Any) -> None:
    _write(log, _run("eval", exit=2))
    assert _usage(capsys).splitlines() == [
        "eval: 1 run, 1 failed, 0.3 s in all",
        "scripts of eval, most used first:",
        "1 run since 2026-12-19",
    ]


def test_a_usage_error_before_a_command_has_a_name_in_the_text(log: Path, capsys: Any) -> None:
    _write(log, _run("", exit=2), _run("list"))
    assert _usage(capsys).splitlines()[0] == "(no command): 1 run, 1 failed, 0.3 s in all"
    assert json.loads(_output(capsys, "--json"))["commands"][0]["command"] == ""


BAD_LINES = [
    b"not json",
    b"",
    b"[1]",
    b"\xff\xfe",
    b"[" * 200_000,
    json.dumps({"command": "eval"}).encode(),
    json.dumps(_run("eval", started="today")).encode(),
    json.dumps(_run("eval", started="0001-01-01T00:00:00+10:00")).encode(),
    json.dumps(_run("eval", seconds="0.3")).encode(),
    json.dumps(_run("eval", seconds=float("nan"))).encode(),
    json.dumps(_run("eval", exit=True)).encode(),
    json.dumps(_script("a", script_sha=1)).encode(),
    json.dumps(_run("eval", script_sha="a")).encode(),
]


def test_lines_of_another_form_are_skipped_and_counted(log: Path, capsys: Any) -> None:
    log.write_bytes(b"\n".join([*BAD_LINES, json.dumps(_run("list")).encode()]) + b"\n")
    assert _usage(capsys).splitlines() == [
        "list: 1 run, 0 failed, 0.3 s in all",
        "1 run since 2026-12-19",
        f"{len(BAD_LINES)} lines of the log were not read",
    ]


def test_json_keeps_the_skipped_lines_out_of_the_object(log: Path, capsys: Any) -> None:
    log.write_bytes(b"not json\n")
    assert main(["usage", "--json"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["commands"] == []
    assert captured.err == "1 lines of the log were not read\n"
    assert _usage(capsys).splitlines() == [
        "no run in the usage log",
        "1 lines of the log were not read",
    ]


def _sparse(log: Path, size: int) -> None:
    with log.open("wb") as file:
        file.truncate(size)


@pytest.mark.parametrize(
    ("size", "text"),
    [
        (999, "999 B"),
        (1000, "1.0 kB"),
        (84_123, "84.1 kB"),
        (999_949, "999.9 kB"),
        (999_999, "1.0 MB"),
        (5_000_000, "5.0 MB"),
    ],
)
def test_the_last_line_names_the_log_and_its_size(
    log: Path, capsys: Any, size: int, text: str
) -> None:
    _sparse(log, size)
    assert _output(capsys).splitlines()[-1] == f"log: {log}, {text}"


def test_the_log_is_named_when_there_is_no_run(log: Path, capsys: Any) -> None:
    assert _output(capsys) == f"no run in the usage log\nlog: {log}, 0 B\n"
    _write(log, _run("list"))
    assert _output(capsys, "--since", "2027-01-01").splitlines() == [
        "no run in the usage log since 2027-01-01",
        f"log: {log}, {log.stat().st_size} B",
    ]


def test_a_relative_path_is_printed_as_an_absolute_one(
    log: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.chdir(log.parent)
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", log.name)
    expected = Path.cwd() / log.name
    assert _output(capsys).splitlines()[-1] == f"log: {expected}, 0 B"
    assert json.loads(_output(capsys, "--json"))["log"]["path"] == str(expected)


@pytest.mark.parametrize(
    ("today", "first_day"),
    [
        (date(2026, 12, 19), "2026-11-01"),
        (date(2027, 1, 1), "2026-12-01"),
        (date(2027, 3, 31), "2027-02-01"),
    ],
)
def test_a_log_over_5_mb_prints_the_command_that_cleans_it(
    log: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any, today: date, first_day: str
) -> None:
    monkeypatch.setattr("web_view.cli._usage._today", lambda: today)
    _sparse(log, 6_000_000)
    assert _output(capsys).splitlines()[-2:] == [
        f"log: {log}, 6.0 MB",
        f"the log is over 5 MB: web-view usage --clear --before {first_day}",
    ]


def _help(capsys: Any) -> str:
    with pytest.raises(SystemExit) as stop:
        main(["usage", "-h"])
    assert stop.value.code == 0
    return str(capsys.readouterr().out)


def test_the_help_ends_with_the_state_of_the_log(log: Path, capsys: Any) -> None:
    assert _help(capsys).endswith(f"\n\nlog: {log}, 0 B\n")
    _sparse(log, 6_000_000)
    assert _help(capsys).endswith(f"\n\nlog: {log}, 6.0 MB\n")


def test_the_help_says_that_the_log_is_off(capsys: Any) -> None:
    text = _help(capsys)
    assert text.endswith("\n\nlog: off (WEB_VIEW_USAGE_LOG is not set)\n")
    assert "never empties" not in text
    assert "--clear" in text


def test_the_help_works_when_the_size_cannot_be_read(
    log: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setenv("WEB_VIEW_USAGE_LOG", str(log.parent / ("long" * 100)))
    assert "cannot read the usage log: " in _help(capsys).splitlines()[-1]


TWO_MONTHS = [
    _run("list", "2026-11-02T10:00:00Z"),
    _run("state", "2026-12-01T00:00:00Z"),
    _run("stop", "2026-11-30T23:59:59Z"),
    _run("start", "2026-12-19T10:00:00Z"),
    _run("snap", "2026-12-18T10:00:00Z"),
]


def test_clear_before_a_day_keeps_the_other_runs_in_order(log: Path, capsys: Any) -> None:
    _write(log, *TWO_MONTHS)
    log.chmod(0o640)
    lines = log.read_bytes().splitlines(keepends=True)
    output = _output(capsys, "--clear", "--before", "2026-12-01")
    assert output == f"removed 2 runs, kept 3: {log}\n"
    assert log.read_bytes() == lines[1] + lines[3] + lines[4]
    assert log.stat().st_mode & 0o777 == 0o640
    assert list(log.parent.iterdir()) == [log]


def test_clear_uses_the_day_in_utc(log: Path, capsys: Any) -> None:
    _write(log, _run("list", "2026-11-30T23:30:00-03:00"), _run("stop", "2026-11-30T12:00:00"))
    output = _output(capsys, "--clear", "--before", "2026-12-01")
    assert output == f"removed 1 runs, kept 1: {log}\n"


@pytest.mark.parametrize("options", [[], ["--before", "2027-01-01"]])
def test_clear_deletes_the_file_when_no_run_is_left(
    log: Path, capsys: Any, options: list[str]
) -> None:
    _write(log, *TWO_MONTHS)
    assert _output(capsys, "--clear", *options) == f"removed 5 runs, kept 0: {log}\n"
    assert list(log.parent.iterdir()) == []


def test_clear_before_a_day_keeps_the_lines_it_cannot_read(log: Path, capsys: Any) -> None:
    unread = b"\n".join(BAD_LINES)
    log.write_bytes(json.dumps(_run("list")).encode() + b"\n" + unread)
    output = _output(capsys, "--clear", "--before", "2030-01-01")
    assert output == f"removed 1 runs, kept {len(BAD_LINES)}: {log}\n"
    assert log.read_bytes() == unread


def test_clear_alone_keeps_a_log_with_no_run_to_remove(log: Path, capsys: Any) -> None:
    log.write_bytes(b"not json\n")
    assert _output(capsys, "--clear") == "no run in the usage log\n"
    assert log.read_bytes() == b"not json\n"


def test_clear_alone_also_deletes_the_lines_it_cannot_read(log: Path, capsys: Any) -> None:
    log.write_bytes(json.dumps(_run("list")).encode() + b"\nnot json\n")
    assert _output(capsys, "--clear") == f"removed 1 runs, kept 0: {log}\n"
    assert not log.exists()


def test_clear_with_nothing_to_remove_changes_no_file(log: Path, capsys: Any) -> None:
    before = ("--clear", "--before", "2026-11-02")
    assert _output(capsys, "--clear") == "no run in the usage log\n"
    assert _output(capsys, *before) == "no run before 2026-11-02 in the usage log\n"
    assert not log.exists()
    log.touch()
    assert _output(capsys, "--clear") == "no run in the usage log\n"
    assert log.read_bytes() == b""
    _write(log, *TWO_MONTHS)
    file = log.stat()
    assert _output(capsys, *before) == "no run before 2026-11-02 in the usage log\n"
    assert (log.stat().st_ino, log.stat().st_mtime_ns) == (file.st_ino, file.st_mtime_ns)


def test_clear_deletes_no_file_that_holds_no_run(log: Path, capsys: Any) -> None:
    log.write_text("export EDITOR=vi\n")
    assert _output(capsys, "--clear") == "no run in the usage log\n"
    assert log.read_text() == "export EDITOR=vi\n"


def test_clear_keeps_a_symlink(log: Path, capsys: Any) -> None:
    target = log.parent / "target.jsonl"
    log.symlink_to(target)
    _write(target, *TWO_MONTHS)
    _output(capsys, "--clear", "--before", "2026-12-01")
    assert log.is_symlink()
    assert len(target.read_bytes().splitlines()) == 3
    assert _output(capsys, "--clear") == f"removed 3 runs, kept 0: {log}\n"
    assert log.is_symlink()
    assert not target.exists()


@pytest.mark.parametrize("step", ["fsync", "replace"])
def test_a_failure_while_the_kept_lines_are_written_leaves_the_log(
    log: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any, step: str
) -> None:
    def fail(*_: object) -> None:
        raise OSError("No space left on device")

    _write(log, *TWO_MONTHS)
    content = log.read_bytes()
    monkeypatch.setattr(os, step, fail)
    assert main(["usage", "--clear", "--before", "2026-12-01"]) == 1
    error = "error: cannot clear the usage log: No space left on device\n"
    assert capsys.readouterr() == ("", error)
    assert log.read_bytes() == content
    assert list(log.parent.iterdir()) == [log]


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (["--before", "2026-12-01"], "--before needs --clear"),
        (["--clear", "--json"], "--clear does not go with --since or --json"),
        (["--clear", "--since", "2026-12-01"], "--clear does not go with --since or --json"),
        (["--clear", "--before", "today"], "must be a date as YYYY-MM-DD"),
    ],
)
@pytest.mark.parametrize("is_on", [True, False])
def test_options_that_do_not_go_together_are_a_usage_error(
    log: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
    options: list[str],
    message: str,
    is_on: bool,
) -> None:
    _write(log, *TWO_MONTHS)
    content = log.read_bytes()
    if not is_on:
        monkeypatch.delenv("WEB_VIEW_USAGE_LOG")
    assert message in _usage_error(capsys, *options)
    assert log.read_bytes() == content


def test_clear_without_the_variable_is_an_error(capsys: Any) -> None:
    assert main(["usage", "--clear"]) == 1
    assert capsys.readouterr() == ("", "error: WEB_VIEW_USAGE_LOG is not set\n")
