"""web-view — thin CLI around the `cdp` toolkit.

Exposes the most common operations (start a Chrome with CDP, list running
instances, stop them, load a URL in a tab, snapshot a page). Each subcommand
lives in its own module under this package; this module wires them together
into a single `argparse` parser.
"""

from __future__ import annotations

import argparse
import sys

from . import (
    _console,
    _do,
    _download,
    _eval,
    _inspect,
    _install,
    _issue,
    _list,
    _navigate,
    _page_state,
    _perf,
    _resize,
    _snap,
    _start,
    _stop,
    _tab,
    _usage,
    _wait,
)
from ._usage_log import CommandParser, log_path, run_logged
from ._version import resolve_version

DESCRIPTION = "Drive Chrome over CDP. Run 'web-view <command> -h' for details."


EPILOG = """\
Usage log (off by default):
  Set WEB_VIEW_USAGE_LOG to a file path to add one line to it for each run.
  `web-view usage` sums the runs and `web-view usage --clear` removes them;
  `web-view usage -h` says what a line holds.

Library mode (programmatic use):
  from web_view import cdp
  `uv tool install` is CLI-only. For the library, install with:
    uv add git+https://github.com/lipex360x/web-view
    uv run --with git+https://github.com/lipex360x/web-view python my_script.py
"""


def _build_parser() -> argparse.ArgumentParser:
    parser: argparse.ArgumentParser = CommandParser(
        prog="web-view",
        description=DESCRIPTION,
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        "-v",
        action="version",
        version=f"web-view {resolve_version()}",
        help="print the installed web-view version and exit",
    )
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="<command>")
    _start.register(subparsers)
    _list.register(subparsers)
    _stop.register(subparsers)
    _navigate.register(subparsers)
    _snap.register(subparsers)
    _do.register(subparsers)
    _resize.register(subparsers)
    _tab.register(subparsers)
    _eval.register(subparsers)
    _inspect.register(subparsers)
    _page_state.register(subparsers)
    _perf.register(subparsers)
    _console.register(subparsers)
    _wait.register(subparsers)
    _download.register(subparsers)
    _install.register(subparsers)
    _issue.register(subparsers)
    _usage.register(subparsers)
    return parser


def _handle(arguments: argparse.Namespace) -> int:
    if arguments.command == "do":
        return _do.run(arguments)
    return int(arguments.func(arguments))


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    tokens = sys.argv[1:] if argv is None else argv
    destination = log_path()
    if destination is None:
        return _handle(parser.parse_args(tokens))
    return run_logged(parser, tokens, _handle, destination)


if __name__ == "__main__":
    sys.exit(main())
