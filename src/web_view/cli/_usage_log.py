"""The usage log: one JSON line for each run, in the file that the user names.

The log is off while `WEB_VIEW_USAGE_LOG` is unset or empty. A line holds what
was typed and how the run ended. It never holds the output of a command, the
content of a page, or more than the first 80 characters of a script. A command
whose error line can quote the page sets `logged_error` in its arguments, and the
log keeps that text in place of the line on stderr.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections.abc import Callable, Sequence
from contextlib import redirect_stderr
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, NoReturn, TextIO, cast

from ._version import resolve_version

VARIABLE = "WEB_VIEW_USAGE_LOG"

_MAX_ERROR = 200
_MAX_SCRIPT_START = 80
_HIDDEN = "<script>"
_SCRIPT_OPTIONS = ("--js", "--j")
_OPTION = re.compile(r"(--?[A-Za-z][\w-]*)(?:=(.*))?", re.DOTALL)
_UNEXPECTED = "Traceback (most recent call last):"
_USAGE_STATUS = 2
_INTERRUPT_STATUS = 130


class UsageError(SystemExit):
    """The exit of the parser on a usage error, with the error line it printed."""

    def __init__(self, line: str) -> None:
        super().__init__(_USAGE_STATUS)
        self.line = line


class CommandParser(argparse.ArgumentParser):
    """A parser that exits as `ArgumentParser` does and keeps its error line."""

    def error(self, message: str) -> NoReturn:
        try:
            super().error(message)
        except SystemExit:
            raise UsageError(f"{self.prog}: error: {message}") from None


class _ErrorStream:
    """Passes everything to the real stderr and keeps the first line."""

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream
        self._text = ""

    def write(self, text: str) -> int:
        if "\n" not in self._text:
            self._text += text
        return self._stream.write(text)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._stream, name)

    def first_line(self) -> str:
        return self._text.partition("\n")[0]


@dataclass
class _CommandLine:
    """The typed tokens, without the names of the command and without scripts."""

    names: list[str] = field(default_factory=list)
    typed: list[str] = field(default_factory=list)
    arguments: list[str] = field(default_factory=list)
    script: str | None = None

    def hide_scripts(self, message: str) -> str:
        """Hide in a parser message every token that is hidden in the arguments."""
        hidden = {
            typed: safe
            for typed, safe in zip(self.typed, self.arguments, strict=True)
            if typed and typed != safe
        }
        for typed in sorted(hidden, key=len, reverse=True):
            safe = hidden[typed].replace("\\", r"\\")
            message = re.sub(rf"(?<!\S){re.escape(typed)}(?!\S)", safe, message)
        return message


def log_path() -> Path | None:
    """Return the file of the usage log, or None when the log is off."""
    value = os.environ.get(VARIABLE)
    return Path(os.path.expanduser(value)) if value else None


def _subcommands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def _option_names(parser: argparse.ArgumentParser) -> list[str]:
    return [name for action in parser._actions for name in action.option_strings]


def _hide_stray(line: _CommandLine, token: str, options: list[str]) -> str:
    """Handle a token of `eval` that is not a script option. Return the option it opens.

    `eval` takes no positional argument, so a stray token is in practice a
    script with a missing or a misspelled option.
    """
    match = _OPTION.fullmatch(token)
    if match is None:
        line.arguments.append(_HIDDEN)
        return ""
    name, value = match.groups()
    if any(option.startswith(name) for option in options):
        line.arguments.append(token)
        return name if value is None else ""
    line.arguments.append(name if value is None else f"{name}={_HIDDEN}")
    return ""


def _hide_scripts(line: _CommandLine, options: list[str]) -> None:
    is_eval = line.names == ["eval"]
    opened = ""
    for token in line.typed:
        if opened in _SCRIPT_OPTIONS and token not in options:
            line.script = token
            line.arguments.append(_HIDDEN)
            opened = ""
            continue
        if opened and opened not in _SCRIPT_OPTIONS:
            line.arguments.append(token)
            opened = ""
            continue
        name, equals, value = token.partition("=")
        if name in _SCRIPT_OPTIONS:
            line.arguments.append(f"{name}={_HIDDEN}" if equals else name)
            line.script = value if equals else line.script
            opened = "" if equals else name
        elif is_eval:
            opened = _hide_stray(line, token, options)
        else:
            line.arguments.append(token)
            opened = ""


def _read_command_line(parser: argparse.ArgumentParser, tokens: Sequence[str]) -> _CommandLine:
    line = _CommandLine()
    commands = _subcommands(parser)
    for token in tokens:
        if not token.startswith("-") and token in commands:
            line.names.append(token)
            parser = commands[token]
            commands = _subcommands(parser)
            continue
        if not token.startswith("-"):
            commands = {}
        line.typed.append(token)
    _hide_scripts(line, _option_names(parser))
    return line


def _script_fields(script: str) -> dict[str, object]:
    start = re.sub(r"\s+", " ", script)[:_MAX_SCRIPT_START]
    return {
        "script_sha": sha256(script.encode("utf-8", "surrogatepass")).hexdigest()[:12],
        "script_characters": len(script),
        "script_start": start.encode("utf-8", "replace").decode("utf-8"),
    }


def _append(destination: Path, entry: dict[str, object]) -> None:
    """Add the line with one write, so that runs at the same time do not mix their lines."""
    text = json.dumps(entry) + "\n"
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(destination, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(descriptor, text.encode("ascii"))
        finally:
            os.close(descriptor)
    except OSError as error:
        print(f"warning: the usage log was not written: {error}", file=sys.stderr)


@dataclass
class _Run:
    parser: argparse.ArgumentParser
    tokens: Sequence[str]
    destination: Path
    arguments: argparse.Namespace = field(default_factory=argparse.Namespace)
    started: datetime = field(default_factory=lambda: datetime.now(UTC))
    clock: float = field(default_factory=time.monotonic)

    def record(self, status: int, error: str) -> None:
        seconds = round(time.monotonic() - self.clock, 1)
        line = _read_command_line(self.parser, self.tokens)
        if line.names == ["usage"]:
            return
        if status == _USAGE_STATUS:
            error = line.hide_scripts(error)
        error = getattr(self.arguments, "logged_error", error)
        entry: dict[str, object] = {
            "started": self.started.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "seconds": seconds,
            "command": " ".join(line.names),
            "arguments": line.arguments,
            "exit": status,
            "error": error.partition("\n")[0][:_MAX_ERROR] if status else "",
            "version": resolve_version(),
        }
        script = getattr(self.arguments, "script", None)
        if script is None and line.script != "-":
            script = line.script
        if line.names == ["eval"] and script is not None:
            entry.update(_script_fields(script))
        _append(self.destination, entry)


def run_logged(
    parser: argparse.ArgumentParser,
    tokens: Sequence[str],
    handle: Callable[[argparse.Namespace], int],
    destination: Path,
) -> int:
    """Parse and handle the command, then add its line. Help and version add none."""
    run = _Run(parser, tokens, destination)
    stream = _ErrorStream(sys.stderr)
    try:
        with redirect_stderr(cast(TextIO, stream)):
            status = handle(parser.parse_args(tokens, run.arguments))
    except UsageError as stop:
        run.record(_USAGE_STATUS, stop.line)
        raise
    except SystemExit:
        raise
    except BaseException as failure:
        status = _INTERRUPT_STATUS if isinstance(failure, KeyboardInterrupt) else 1
        run.record(status, stream.first_line() or _UNEXPECTED)
        raise
    run.record(status, stream.first_line())
    return status
