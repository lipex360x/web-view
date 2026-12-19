"""`web-view stop` — stop a running CDP Chrome instance."""

from __future__ import annotations

import argparse
import sys

from .. import cdp
from ..cdp._lifecycle import find_port_problem
from ._shared import resolve_single_port


def handle(arguments: argparse.Namespace) -> int:
    problem = None if arguments.port is None else find_port_problem(arguments.port)
    if problem is not None:
        print(f"error: {problem}; web-view stop needs a real port", file=sys.stderr)
        return 1
    target_port = resolve_single_port(arguments.port, full_command="web-view stop")
    if target_port is None:
        return 1
    killed = cdp.stop_chrome(port=target_port)
    print(f"stopped {killed} process(es) on port {target_port}")
    return 0


EPILOG = """\
Examples:
  web-view stop                  # stops the single running instance
  web-view stop --port 9333      # stops the instance on a specific port

`--port` is optional when exactly one CDP Chrome is running. With zero
instances, prints a hint pointing at `web-view start`. With two or more,
prints one `web-view stop --port <port>` line for each and exits with a
non-zero status. An instance that `web-view list` shows with port 0 does not
count: its port is not known. `--port 0` is refused with exit status 1 and
stops nothing, as is any number that is not between 1 and 65535.
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "stop",
        help="stop a CDP Chrome instance",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--port", type=int, default=None)
    parser.set_defaults(func=handle)
