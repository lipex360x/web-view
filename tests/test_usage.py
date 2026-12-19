"""`web-view usage` sums the runs of the usage log."""

from __future__ import annotations

import json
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


def _usage(capsys: Any, *options: str) -> str:
    assert main(["usage", *options]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    return str(captured.out)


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
    assert json.loads(_usage(capsys, "--json")) == {"commands": [], "scripts": []}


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
    with pytest.raises(SystemExit) as stop:
        main(["usage", "--since", "yesterday"])
    assert stop.value.code == 2
    assert "must be a date as YYYY-MM-DD" in capsys.readouterr().err


def test_json_gives_the_same_rows(log: Path, capsys: Any) -> None:
    _write(log, *MADE_UP_LOG)
    report = json.loads(_usage(capsys, "--json", "--since", "2026-12-18"))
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
    assert len(json.loads(_usage(capsys, "--json"))["scripts"]) == 20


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
    assert json.loads(_usage(capsys, "--json"))["commands"][0]["command"] == ""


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
    assert json.loads(captured.out) == {"commands": [], "scripts": []}
    assert captured.err == "1 lines of the log were not read\n"
    assert _usage(capsys).splitlines() == [
        "no run in the usage log",
        "1 lines of the log were not read",
    ]
