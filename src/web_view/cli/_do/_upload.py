"""`web-view do upload` — attach a file to a file-input element."""

from __future__ import annotations

import argparse
import os
from typing import Any

from ... import cdp
from .._paths import check_readable, using_path
from ._shared import (
    ACTION_TIMEOUT_SECONDS,
    DEFAULT_TIMEOUT_SECONDS,
    SELECTOR_TIMEOUT_HELP,
    add_addressing_arguments,
    add_runtime_arguments,
    apply_default_timeout,
    milliseconds,
    run_addressed_verb,
)


def _perform(page: Any, addressing: tuple[str, str] | str, arguments: argparse.Namespace) -> None:
    if isinstance(addressing, tuple):
        role, name = addressing
        cdp.upload(page, role, name, arguments.file, timeout_s=arguments.timeout)
        return
    page.locator(addressing).set_input_files(
        arguments.file, timeout=milliseconds(arguments.timeout)
    )


def handle(arguments: argparse.Namespace) -> int:
    path = os.path.realpath(arguments.file) if arguments.file else ""
    with using_path("cannot read --file", path):
        check_readable(path)
    apply_default_timeout(
        arguments, role_seconds=DEFAULT_TIMEOUT_SECONDS, selector_seconds=ACTION_TIMEOUT_SECONDS
    )
    return run_addressed_verb(arguments, verb="uploaded", perform_action=_perform)


EPILOG = """\
Examples:
  web-view do upload --role button --name "Choose file" --file ./report.pdf
  web-view do upload --selector "input[type=file]" --file ./avatar.png
  web-view do upload --role button --name "Attach" --file ./a.pdf --frame 1

`--file` is required and must point to a path that can be read. With any other
path, the command prints one line with the reason and exits 1 before it connects
to the browser. For a file that does not exist the line starts with:
  error: cannot read --file '<path>': [Errno 2] No such file or directory

`--frame` targets a frame (index, URL substring, or 'auto'; default 'auto').
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "upload",
        help="attach a file to a file-input element",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_addressing_arguments(parser)
    parser.add_argument(
        "--file",
        required=True,
        help="path to the file to attach",
    )
    add_runtime_arguments(parser, timeout_help=SELECTOR_TIMEOUT_HELP, timeout_default=None)
    parser.set_defaults(func=handle)
