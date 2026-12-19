"""`web-view usage`: sum the runs of the usage log."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from math import isfinite
from pathlib import Path
from typing import Any

from ._usage_log import VARIABLE, log_path

_MAX_SCRIPTS = 20
_MINUTE = 60
_RUN_FIELDS: dict[str, tuple[type, ...]] = {
    "started": (str,),
    "seconds": (int, float),
    "command": (str,),
    "arguments": (list,),
    "exit": (int,),
    "error": (str,),
    "version": (str,),
}
_SCRIPT_FIELDS: dict[str, tuple[type, ...]] = {
    "script_sha": (str,),
    "script_characters": (int,),
    "script_start": (str,),
}


@dataclass
class _Log:
    runs: list[dict[str, Any]] = field(default_factory=list)
    first_day: date | None = None
    unread: int = 0


def _has_fields(entry: dict[str, Any], fields: dict[str, tuple[type, ...]]) -> bool:
    return all(type(entry.get(name)) in types for name, types in fields.items())


def _parse_run(line: bytes) -> tuple[date, dict[str, Any]] | None:
    """Return the day in UTC and the fields of a run, or None for a line of another form."""
    try:
        entry = json.loads(line)
        if not isinstance(entry, dict) or not _has_fields(entry, _RUN_FIELDS):
            return None
        started = datetime.fromisoformat(entry["started"])
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        day = started.astimezone(UTC).date()
    except (ValueError, OverflowError, RecursionError):
        return None
    has_script = any(name in entry for name in _SCRIPT_FIELDS)
    if not isfinite(entry["seconds"]) or (has_script and not _has_fields(entry, _SCRIPT_FIELDS)):
        return None
    return day, entry


def _read_log(source: Path, since: date | None) -> _Log:
    log = _Log()
    if not source.exists():
        return log
    with source.open("rb") as lines:
        for line in lines:
            parsed = _parse_run(line)
            if parsed is None:
                log.unread += 1
                continue
            day, run = parsed
            if since is not None and day < since:
                continue
            log.first_day = log.first_day or day
            log.runs.append(run)
    return log


def _command_rows(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for run in runs:
        name = run["command"]
        row = rows.setdefault(name, {"command": name, "runs": 0, "failed": 0, "seconds": 0})
        row["runs"] += 1
        row["failed"] += run["exit"] != 0
        row["seconds"] = round(row["seconds"] + run["seconds"], 1)
    return [rows[name] for name in sorted(rows)]


def _script_rows(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for run in runs:
        if run["command"] == "eval" and "script_sha" in run:
            first_use = {
                "runs": 0,
                "script_characters": run["script_characters"],
                "script_sha": run["script_sha"],
                "script_start": run["script_start"],
            }
            rows.setdefault(run["script_sha"], first_use)["runs"] += 1
    return sorted(rows.values(), key=lambda row: -row["runs"])[:_MAX_SCRIPTS]


def _count(runs: int) -> str:
    return f"{runs} run" if runs == 1 else f"{runs} runs"


def _duration(seconds: float) -> str:
    if seconds < _MINUTE:
        return f"{seconds:.1f} s"
    minutes, rest = divmod(round(seconds), _MINUTE)
    return f"{minutes} min {rest:02d} s"


def _print_report(log: _Log, since: date | None) -> None:
    if not log.runs:
        print("no run in the usage log" + (f" since {since}" if since else ""))
        return
    commands = _command_rows(log.runs)
    for row in commands:
        print(
            f"{row['command'] or '(no command)'}: {_count(row['runs'])}, "
            f"{row['failed']} failed, {_duration(row['seconds'])} in all"
        )
    if any(row["command"] == "eval" for row in commands):
        print("scripts of eval, most used first:")
    for row in _script_rows(log.runs):
        print(
            f"  {_count(row['runs'])}  {row['script_characters']} characters  "
            f"{row['script_sha']}  {row['script_start']}"
        )
    print(f"{_count(len(log.runs))} since {log.first_day}")


def handle(arguments: argparse.Namespace) -> int:
    source = log_path()
    if source is None:
        print(f"error: {VARIABLE} is not set", file=sys.stderr)
        return 1
    try:
        log = _read_log(source, arguments.since)
    except OSError as error:
        print(f"error: cannot read the usage log: {error}", file=sys.stderr)
        return 1
    if arguments.json:
        rows = {"commands": _command_rows(log.runs), "scripts": _script_rows(log.runs)}
        print(json.dumps(rows))
    else:
        _print_report(log, arguments.since)
    if log.unread:
        stream = sys.stderr if arguments.json else sys.stdout
        print(f"{log.unread} lines of the log were not read", file=stream)
    return 0


def _day(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a date as YYYY-MM-DD") from error


EPILOG = """\
Examples:
  export WEB_VIEW_USAGE_LOG=~/web-view-usage.jsonl   # turn the log on
  web-view usage
  web-view usage --since 2026-12-01
  web-view usage --json

The log is off by default. While WEB_VIEW_USAGE_LOG holds a file path, each run
of web-view adds one JSON line to that file: the start, the duration, the
command, its arguments, the exit status, the first error line and the version.
The script of `eval` is kept as a digest, its length and its first 80
characters. A script counts as the same only when its whole text is the same,
with the line break at its end. Help, --version and `web-view usage` add no line.

The file holds what was typed: addresses, selectors, the text of `do fill
--value` and the start of scripts. It also holds the message of a script that
failed, which can quote the page. Keep it out of a repository. web-view never
sends it anywhere and never empties it: delete or move the file to start again.

The report has one line for each command, then the 20 most used scripts of
`eval`. A script that comes back many times can be a command that web-view lacks.
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "usage",
        help="sum the runs of the usage log (off until WEB_VIEW_USAGE_LOG is set)",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--since",
        type=_day,
        default=None,
        metavar="YYYY-MM-DD",
        help="read only the runs that started on this day or later, in UTC",
    )
    parser.add_argument(
        "--json", action="store_true", help="print one object with `commands` and `scripts`"
    )
    parser.set_defaults(func=handle)
