"""web-view — thin CLI around the `cdp` toolkit.

Exposes the most common operations (start a Chrome with CDP, list running
instances, stop them, load a URL in a tab, snapshot a page). Each subcommand
lives in its own module under this package; this module wires them together
into a single `argparse` parser.
"""

from __future__ import annotations

import argparse
import sys

from playwright.sync_api import Error as PlaywrightError

from ..cdp._lifecycle import find_port_problem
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
from ._errors import print_browser_error
from ._paths import PathError
from ._usage_log import CommandParser, log_path, run_logged
from ._version import resolve_version

DESCRIPTION = "Drive Chrome over CDP. Run 'web-view <command> -h' for details."


EPILOG = """\
Errors:
  A run that fails prints its error on stderr and exits with a status that is
  not 0. `issue check` prints the problems of a body on stdout.
  A refusal of the browser is one line: `error: ` and its message.
  `wait`, `state`, `perf` and `console` put their own words before the message.
  A path in an option that cannot be read or written is one line, with the
  option, the path and the reason, and no capture or part of a file is left:
    error: cannot write --out '<path>': <reason>
  Every command that takes `--port` refuses 0, the port of an instance whose
  port is not known, and any other number that is not from 1 to 65535.
  A traceback is a defect of web-view: `web-view issue guide` says how to report
  it. Only `web-view do --debug` prints one on purpose.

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


def _refuses_port(arguments: argparse.Namespace) -> bool:
    """Print why the command cannot use its `--port`, when the number is not a port."""
    port = getattr(arguments, "port", None)
    if port is None:
        return False
    names = ["web-view", arguments.command, getattr(arguments, "verb", "")]
    problem = find_port_problem(port, caller=" ".join(filter(None, names)))
    if problem is None:
        return False
    print(f"error: {problem}", file=sys.stderr)
    return True


def _handle(arguments: argparse.Namespace) -> int:
    """Run the command. A path or a browser that refuses becomes one line on stderr."""
    if _refuses_port(arguments):
        return 1
    try:
        if arguments.command == "do":
            return _do.run(arguments)
        return int(arguments.func(arguments))
    except PathError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except PlaywrightError as error:
        if getattr(arguments, "debug", False):
            raise
        print_browser_error(error, arguments)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    tokens = sys.argv[1:] if argv is None else argv
    destination = log_path()
    if destination is None:
        return _handle(parser.parse_args(tokens))
    return run_logged(parser, tokens, _handle, destination)


if __name__ == "__main__":
    sys.exit(main())
