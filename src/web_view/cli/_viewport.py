"""The `--viewport` option: a page size that lasts for one command.

Chrome ties the override to the connection that made it, so the page returns
to the window size as soon as the command disconnects.
"""

from __future__ import annotations

import argparse
import contextlib
import re
from typing import Any

from playwright.sync_api import Error as PlaywrightError

from .. import cdp

Viewport = tuple[int, int]

_VIEWPORT = re.compile(r"([1-9][0-9]{0,4})x([1-9][0-9]{0,4})")
_RESIZE_HANDLED = """() => new Promise(resolve => {
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
    setTimeout(resolve, 1000);
})"""


def parse_viewport(value: str) -> Viewport:
    """Parse `<width>x<height>` CSS pixels (argparse type)."""
    match = _VIEWPORT.fullmatch(value)
    if match is None:
        raise argparse.ArgumentTypeError(
            "expected <width>x<height> in whole pixels from 1 to 99999, "
            f"e.g. 360x740; got {value!r}"
        )
    return int(match[1]), int(match[2])


def add_viewport_argument(parser: argparse.ArgumentParser) -> None:
    """Attach `--viewport` to a command that reads or acts on a page."""
    parser.add_argument(
        "--viewport",
        type=parse_viewport,
        default=None,
        metavar="<width>x<height>",
        help="page size in CSS pixels for this command only, e.g. 360x740 (default: window size)",
    )


def apply_viewport(page: Any, viewport: Viewport | None) -> None:
    """Override the page size and let the page handle its `resize` event.

    The event arrives with the next rendered frame. The wait has an upper bound
    for pages that render no frames, and a navigation ends it early because the
    new document already loads with the requested size.
    """
    if viewport is None:
        return
    width, height = viewport
    cdp.set_viewport(page, width=width, height=height)
    with contextlib.suppress(PlaywrightError):
        cdp.evaluate(page, _RESIZE_HANDLED)
