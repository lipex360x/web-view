"""`web-view do press` — send keyboard key(s) to the active tab."""

from __future__ import annotations

import argparse
import sys

from ... import cdp
from .._shared import connected_tab
from .._viewport import add_viewport_argument


def _parse_keys(raw: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def handle(arguments: argparse.Namespace) -> int:
    keys = _parse_keys(arguments.keys)
    if not keys:
        print("error: --keys must list at least one key", file=sys.stderr)
        return 1
    with connected_tab(arguments.port, arguments.tab, viewport=arguments.viewport) as page:
        if page is None:
            return 1
        cdp.press(page, *keys)
        if not arguments.quiet:
            print(f"pressed: {', '.join(keys)}")
    return 0


EPILOG = """\
Examples:
  web-view do press --keys "Enter"
  web-view do press --keys "Control+a,Backspace"
  web-view do press --keys "Meta+v" --tab github.com

`--keys` accepts a comma-separated chord list. Each segment is one
keystroke; chords use `+` (`Control+a`, `Meta+Shift+p`). Whitespace
around commas is stripped.

Tab selection (defaults to the first tab when omitted):
  --tab N                    by index (0-based; negatives count from the end)
  --tab <substring>          by URL substring (first match wins)
  --tab unique:<substring>   require exactly one URL match
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "press",
        help="send keyboard key(s) to the tab",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--keys",
        required=True,
        help="comma-separated key chord list (e.g. 'Control+a,Backspace')",
    )
    parser.add_argument("--port", type=int, default=None, help="CDP port (optional)")
    parser.add_argument(
        "--tab",
        default=None,
        help="target tab: index, URL substring (first match wins), or unique:<substring>",
    )
    parser.add_argument("--quiet", "-q", action="store_true", help="suppress success ack on stdout")
    add_viewport_argument(parser)
    parser.set_defaults(func=handle)
