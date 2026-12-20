"""Window-level operations: OS-window resize and page-viewport overrides.

Two helpers, two different mental models:

  set_window_size(page, width=W, height=H)
    Resizes the OS-level Chrome window using CDP `Browser.setWindowBounds`.
    The user sees the window physically shrink/grow on their desktop.
    Persists at the browser instance level until the window is manually
    resized or the browser restarts.

  set_viewport(page, width=W, height=H)
    Overrides the page-rendering viewport via Playwright's
    `page.set_viewport_size`. Does not touch the OS window — only the
    canvas the page draws on. Lasts until the connection closes, also
    across navigations: Chrome drops it when `cdp.connect` exits.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

_FOLLOW_TIMEOUT_MS = 2000
_FOLLOWS_WINDOW = """({width, height}) =>
    Math.abs(outerWidth - width) <= 1 && Math.abs(outerHeight - height) <= 1"""


@contextmanager
def _window_session(page: Any) -> Iterator[tuple[Any, dict[str, Any]]]:
    cdp_session = page.context.new_cdp_session(page)
    try:
        yield cdp_session, cdp_session.send("Browser.getWindowForTarget")
    finally:
        cdp_session.detach()


def set_window_size(page: Any, *, width: int, height: int) -> None:
    """Resize the OS Chrome window the given page lives in.

    Sends `Browser.getWindowForTarget` followed by `Browser.setWindowBounds`
    through a short-lived CDP session attached to `page`.
    """
    with _window_session(page) as (cdp_session, window):
        cdp_session.send(
            "Browser.setWindowBounds",
            {
                "windowId": window["windowId"],
                "bounds": {"width": width, "height": height},
            },
        )


def page_has_window_size(page: Any) -> bool:
    """Say whether `page` was laid out for the size that its window has now.

    Chrome keeps the old size of a page behind another tab, with the old window
    size in `outerWidth` and `outerHeight`. A page in front gets the new size
    shortly after the window, so this waits for it, with an upper bound.
    """
    with _window_session(page) as (_, window):
        bounds = window["bounds"]
    try:
        page.wait_for_function(
            _FOLLOWS_WINDOW,
            arg={"width": bounds["width"], "height": bounds["height"]},
            timeout=_FOLLOW_TIMEOUT_MS,
            polling=50,
        ).dispose()
    except PlaywrightTimeoutError:
        return False
    return True


def set_viewport(page: Any, *, width: int, height: int) -> None:
    """Override the rendering viewport size for `page` (Playwright).

    The override ends with the connection that `page` belongs to.
    """
    page.set_viewport_size({"width": width, "height": height})
