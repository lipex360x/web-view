"""`web-view resize`: resize the OS window of a running CDP Chrome."""

from __future__ import annotations

import argparse
import shlex
import sys

from .. import cdp
from ..cdp._window import page_has_window_size
from ._shared import connected_tab


class _RemovedViewport(argparse.Action):
    def __call__(self, parser: argparse.ArgumentParser, *_: object) -> None:
        parser.error(
            "resize --viewport was removed, because the page size ends with each command. "
            "Pass --viewport <width>x<height> to the command that reads or acts on the page "
            "(snap, eval, inspect, state, wait or a do verb), "
            "e.g. web-view eval --js innerWidth --viewport 360x740"
        )


def _switch_command(arguments: argparse.Namespace) -> str:
    command = ["web-view", "tab", "switch"]
    if arguments.tab is not None:
        command += ["--tab", arguments.tab]
    if arguments.port is not None:
        command += ["--port", str(arguments.port)]
    return shlex.join(command)


def handle(arguments: argparse.Namespace) -> int:
    with connected_tab(arguments.port, arguments.tab) as page:
        if page is None:
            return 1
        cdp.set_window_size(page, width=arguments.width, height=arguments.height)
        if not arguments.quiet:
            print(f"resized: {arguments.width}x{arguments.height}", flush=True)
        if not page_has_window_size(page):
            print(
                "warning: the page keeps its size until the tab is in front: "
                f"{_switch_command(arguments)}",
                file=sys.stderr,
            )
    return 0


EPILOG = """\
Examples:
  web-view resize --width 1280 --height 720
  web-view resize --width 1920 --height 1080 --port 9333 --quiet
  web-view resize --width 1024 --height 768 --tab example.com

Resizes the OS-level Chrome window via CDP `Browser.setWindowBounds`: the
user sees the window physically change. The size includes the tab strip and
toolbar, so the page is shorter than `--height`. It lasts until the user
resizes the window or Chrome restarts.

Window limits: Chrome does not make the window narrower than 500 pixels,
visible or headless (checked with Chrome 159 on macOS; other systems may
differ). A smaller `--width` gives a 500 pixel window.

The page of a tab behind another tab keeps its size until the tab is in front.
`resize` does not change which tab is in front: it prints a line that starts
with `warning: ` on stderr, also with `--quiet`, and the exit status stays 0.
Bring the tab to the front with `web-view tab switch`.

For a narrower page, or to leave the window alone, pass
`--viewport <width>x<height>` to the command that reads or acts on the page:
`snap`, `eval`, `inspect`, `state`, `wait` or a `do` verb. It lasts for that
command only. `resize --viewport` was removed.

  web-view snap phone --image --viewport 360x740

Port / tab selection follows `web-view navigate` semantics:
  `--port` is optional when exactly one CDP Chrome is running.
  `--tab` accepts a 0-based index (negatives allowed), a URL substring
  (first match wins), or `unique:<substring>` to require exactly one
  URL match.
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "resize",
        help="resize the OS window",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--width",
        type=int,
        required=True,
        help="target window width in pixels (Chrome minimum: 500)",
    )
    parser.add_argument(
        "--height",
        type=int,
        required=True,
        help="target window height in pixels",
    )
    parser.add_argument(
        "--viewport",
        action=_RemovedViewport,
        nargs=0,
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="CDP port (optional when exactly one CDP Chrome is running)",
    )
    parser.add_argument(
        "--tab",
        default=None,
        help="target tab: index (0-based, negatives allowed), URL substring, or unique:<substring>",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="suppress success ack on stdout",
    )
    parser.set_defaults(func=handle)
