"""`web-view do` — element interaction subcommands.

Each verb (`click`, `fill`, `check`, `press`, `hover`, `dblclick`,
`right-click`, `scroll-into-view`, `upload`, `drag`) lives in its own
module and shares the addressing + runtime helpers in `_shared.py`.
"""

from __future__ import annotations

import argparse
import sys

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from .._errors import matched_elements
from . import (
    _check,
    _click,
    _dblclick,
    _drag,
    _fill,
    _hover,
    _press,
    _right_click,
    _scroll_into_view,
    _upload,
)

EPILOG = """\
Element addressing (every verb except `press` and `drag`):
  --role <role> --name <name>     ARIA-based (matches `web-view snap` YAML)
  --selector <css>                CSS selector escape hatch
                                  (mutually exclusive with --role/--name)

Common options:
  --port <N>      optional when exactly one CDP Chrome is running
  --tab <T>       index, URL substring, or unique:<substring>. The index
                  is 0-based (negatives allowed), a substring uses the first
                  match, and unique: requires exactly one URL match.
  --frame <F>     index (0 is the top frame), URL substring, or 'auto'
  --timeout <s>   seconds to wait for the element (default 15). `press` has no
                  timeout. scroll-into-view, and fill and upload with
                  --selector, default to 30 seconds. With --role/--name,
                  except for scroll-into-view, the action on a visible
                  element that is not ready, such as a disabled button,
                  can take 30 seconds more.
  --quiet / -q    suppress the success ack on stdout
  --viewport <width>x<height>
                  page size in CSS pixels for this command only (e.g. 360x740)
  --debug         show the full traceback of a timeout or of another browser
                  error (before the verb)

Frame targeting (all verbs except `press`):
  --frame auto    search the top frame, then its child frames; first hit
                  wins. This is the default, so an in-frame element is
                  found without naming the frame. The hit can be in a
                  cross-origin frame; pass --frame 0 to stay in the top
                  frame. An iframe from another site may not be found.
  --frame 1       index into the page's frame list (0 is the top frame)
  --frame lms     first frame whose URL contains 'lms'

  web-view do click --role button --name "ENTER"            # auto-find frame
  web-view do click --role radio --name "Option B" --frame index_lms

A target that matches more than one element is refused, and nothing is done:
  error: the target matches 2 elements; give a target that matches 1

Page size:
  The page returns to the window size when the command ends, so pass
  --viewport to each command of a responsive check. A menu opened at a narrow
  size can close when the page gets wider again.

  web-view do click --role button --name "Menu" --viewport 360x740

See `web-view do <verb> -h` for per-verb examples.
"""


def _target(arguments: argparse.Namespace) -> str:
    if getattr(arguments, "selector", None) is not None:
        return f"selector {arguments.selector!r}"
    if getattr(arguments, "role", None) is not None:
        return f"role {arguments.role!r}, name {arguments.name!r}"
    if arguments.verb == "drag":
        return f"from {arguments.from_!r} to {arguments.to!r}"
    return f"keys {getattr(arguments, 'keys', '')!r}"


def run(arguments: argparse.Namespace) -> int:
    """Report a timeout or an ambiguous target without concealing other errors."""
    try:
        return int(arguments.func(arguments))
    except PlaywrightTimeoutError as error:
        if arguments.debug:
            raise
        duration = getattr(arguments, "timeout", None)
        timeout = f"{duration:g}s" if duration is not None else "the configured timeout"
        details = str(error).splitlines()
        reason = details[0] if details else "Action timed out"
        print(
            f"timeout: {arguments.verb} on {_target(arguments)} (configured timeout: {timeout}) "
            f"(tab={arguments.tab or 'default'!r}, frame={getattr(arguments, 'frame', 'top')!r}): "
            f"{reason}\nUse 'web-view do --debug {arguments.verb} ...' for the full traceback.",
            file=sys.stderr,
        )
        return 1
    except PlaywrightError as error:
        count = matched_elements(error)
        if count is None or arguments.debug:
            raise
        print(
            f"error: the target matches {count} elements; give a target that matches 1",
            file=sys.stderr,
        )
        return 1


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "do",
        help="act on elements in a tab (click, fill, press, hover, …)",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="show the full traceback of a timeout or of another browser error",
    )
    verb_parsers = parser.add_subparsers(dest="verb", required=True, metavar="<verb>")
    _click.register(verb_parsers)
    _fill.register(verb_parsers)
    _check.register(verb_parsers)
    _press.register(verb_parsers)
    _hover.register(verb_parsers)
    _dblclick.register(verb_parsers)
    _right_click.register(verb_parsers)
    _scroll_into_view.register(verb_parsers)
    _upload.register(verb_parsers)
    _drag.register(verb_parsers)
