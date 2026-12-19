"""`web-view usage`: sum the runs of the usage log, or clear it."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import partial
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from ._usage_log import VARIABLE, log_path

_MAX_SCRIPTS = 20
_MINUTE = 60
_SIZE_STEP = 1000
_MAX_BYTES = 5_000_000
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


def _size(source: Path) -> int:
    try:
        return source.stat().st_size
    except (FileNotFoundError, NotADirectoryError):
        return 0


def _size_text(size: int) -> str:
    if size < _SIZE_STEP:
        return f"{size} B"
    kilobytes = round(size / _SIZE_STEP, 1)
    if kilobytes < _SIZE_STEP:
        return f"{kilobytes:.1f} kB"
    return f"{size / _SIZE_STEP**2:.1f} MB"


def _log_line(source: Path, size: int) -> str:
    return f"log: {source.absolute()}, {_size_text(size)}"


def _log_state() -> str:
    source = log_path()
    if source is None:
        return f"log: off ({VARIABLE} is not set)"
    try:
        return _log_line(source, _size(source))
    except OSError as error:
        return f"log: cannot read the usage log: {error}"


def _today() -> date:
    return datetime.now(UTC).date()


def _first_day_of_last_month() -> date:
    return (_today().replace(day=1) - timedelta(days=1)).replace(day=1)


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


def _replace_log(source: Path, lines: Iterable[bytes]) -> None:
    """Put a new file in the place of the log, which stays as it was on a failure."""
    with NamedTemporaryFile(dir=source.parent, prefix=f"{source.name}.", delete=False) as file:
        temporary = Path(file.name)
        try:
            file.writelines(lines)
            file.flush()
            os.fsync(file.fileno())
            shutil.copymode(source, temporary)
            os.replace(temporary, source)
        finally:
            temporary.unlink(missing_ok=True)


def _clear(source: Path, before: date | None) -> tuple[int, int]:
    """Remove the runs that started before the day, or all. Return the removed and the kept."""
    if _size(source) == 0:
        return 0, 0
    removed = 0
    kept: list[bytes] = []
    with source.open("rb") as lines:
        for line in lines:
            parsed = _parse_run(line)
            if parsed is not None and (before is None or parsed[0] < before):
                removed += 1
            else:
                kept.append(line)
    if removed == 0:
        return 0, len(kept)
    if before is None or not kept:
        source.unlink()
        return removed, 0
    _replace_log(source, kept)
    return removed, len(kept)


def _handle_clear(source: Path, before: date | None) -> int:
    try:
        removed, kept = _clear(source.resolve(), before)
    except OSError as error:
        print(f"error: cannot clear the usage log: {error}", file=sys.stderr)
        return 1
    if removed:
        print(f"removed {removed} runs, kept {kept}: {source.absolute()}")
    else:
        print("no run " + (f"before {before} " if before else "") + "in the usage log")
    return 0


def _check_options(parser: argparse.ArgumentParser, arguments: argparse.Namespace) -> None:
    if arguments.before is not None and not arguments.clear:
        parser.error("--before needs --clear")
    if arguments.clear and (arguments.json or arguments.since is not None):
        parser.error("--clear does not go with --since or --json")


def handle(parser: argparse.ArgumentParser, arguments: argparse.Namespace) -> int:
    _check_options(parser, arguments)
    source = log_path()
    if source is None:
        print(f"error: {VARIABLE} is not set", file=sys.stderr)
        return 1
    if arguments.clear:
        return _handle_clear(source, arguments.before)
    try:
        log = _read_log(source, arguments.since)
        size = _size(source)
    except OSError as error:
        print(f"error: cannot read the usage log: {error}", file=sys.stderr)
        return 1
    if arguments.json:
        report = {
            "commands": _command_rows(log.runs),
            "scripts": _script_rows(log.runs),
            "log": {"path": str(source.absolute()), "bytes": size},
        }
        print(json.dumps(report))
    else:
        _print_report(log, arguments.since)
    if log.unread:
        stream = sys.stderr if arguments.json else sys.stdout
        print(f"{log.unread} lines of the log were not read", file=stream)
    if not arguments.json:
        print(_log_line(source, size))
        if size > _MAX_BYTES:
            command = f"web-view usage --clear --before {_first_day_of_last_month()}"
            print(f"the log is over 5 MB: {command}")
    return 0


class _Help(argparse.Action):
    """Prints the help, then the state of the log at that moment."""

    def __call__(self, parser: argparse.ArgumentParser, *_: object) -> None:
        parser.print_help()
        print(f"\n{_log_state()}")
        parser.exit()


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
  web-view usage --clear                        # remove every run
  web-view usage --clear --before 2026-12-01    # keep the runs from that day on

The log is off by default. While WEB_VIEW_USAGE_LOG holds a file path, each run
of web-view adds one JSON line to that file: the start, the duration, the
command, its arguments, the exit status, the first error line and the version.
The script of `eval` is kept as a digest, its length and its first 80
characters. A script counts as the same only when its whole text is the same,
with the line break at its end. Help, --version and `web-view usage` add no line.

The file holds what was typed: addresses, selectors, the text of `do fill
--value`, the JSON of `eval --argument` and the start of scripts. A line holds no
content of a page: of the error of a script, it keeps the type only, as in
`error: the script failed (TypeError)`, and of a refusal of the browser, the
class only, as in `error: the browser refused the operation (TimeoutError)`.
Keep the file out of a repository. web-view never sends it anywhere.

The report has one line for each command, then the 20 most used scripts of
`eval`. A script that comes back many times can be a command that web-view lacks.
The last line has the path of the file and its size. Over 5 MB, one more line
has the command that removes the runs from before last month.

Only --clear removes runs. Alone, it removes all of them and deletes the file,
with the lines that cannot be read. With --before, it keeps the runs from that
day on, in UTC, and the lines that cannot be read, and deletes the file when
nothing is left. With no run to remove, it changes no file. A failure leaves the
log as it was. Another command that ends at the same moment as --clear can lose
its line.
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "usage",
        help="sum or clear the usage log (off until WEB_VIEW_USAGE_LOG is set)",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
    )
    parser.add_argument(
        "-h", "--help", action=_Help, nargs=0, help="show this help message and exit"
    )
    parser.add_argument(
        "--since",
        type=_day,
        default=None,
        metavar="YYYY-MM-DD",
        help="read only the runs that started on this day or later, in UTC",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print one object with `commands`, `scripts` and `log`",
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="remove the runs from the log instead of summing them",
    )
    parser.add_argument(
        "--before",
        type=_day,
        default=None,
        metavar="YYYY-MM-DD",
        help="with --clear, remove only the runs that started before this day, in UTC",
    )
    parser.set_defaults(func=partial(handle, parser))
