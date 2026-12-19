"""One error for a file or a directory that an option names and that cannot be used.

The command raises `PathError`, and `web-view` prints it as one line on stderr.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class PathError(Exception):
    """A path given in an option cannot be read or written."""

    def __init__(self, problem: str, path: str | Path, reason: object) -> None:
        super().__init__(f"{problem} {str(path)!r}: {reason}")


def resolve_path(problem: str, typed: str | Path) -> Path:
    """Return the absolute path of `typed`. `problem` starts the line when there is none."""
    try:
        return Path(typed).expanduser().resolve()
    except (OSError, RuntimeError) as error:
        raise PathError(problem, typed, error) from error


@contextmanager
def using_path(problem: str, path: str | Path) -> Iterator[None]:
    """Turn an error of the file system into the line of the option that names `path`.

    `problem` is what the command cannot do, with the option: `cannot write --out`.
    """
    try:
        yield
    except OSError as error:
        raise PathError(problem, path, error) from error


def check_readable(path: str) -> None:
    """Raise the `OSError` of the system when `path` cannot be read.

    A pipe is not opened, because that would take its content.
    """
    os.stat(path)
    if os.path.isfile(path):
        with open(path, "rb"):
            return
    if os.path.isdir(path):
        os.scandir(path).close()
