"""Keep the text of password fields out of an ARIA snapshot.

Playwright reads the fields of a page from its own JavaScript world, which
shares the document with the page and not its objects. While a snapshot is
taken, the `value` of an input answers `(hidden)` in that world when the input
is a filled password field. The page and its scripts see no change. The text is
hidden where it is read, so the name of a table row that has the field in it
does not hold the password either.

A document that arrives during the snapshot has a world of its own, without
this rule. The snapshot is then thrown away and taken again.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from playwright.sync_api import Error as PlaywrightError

HIDDEN_VALUE = "(hidden)"
HIDDEN_FIELDS = (
    "input:is([type='password' i],"
    " [autocomplete='current-password' i], [autocomplete='new-password' i])"
)
CANNOT_HIDE = "cannot hide the passwords of this page, so the snapshot is not shown"
SETTLE_TIMEOUT_S = 5.0
WORLD_PREFIX = "__playwright_utility_world_"

_HIDE = f"""(() => {{
  const prototype = HTMLInputElement.prototype;
  if (!globalThis.webViewInputValue) {{
    const original = Object.getOwnPropertyDescriptor(prototype, "value");
    globalThis.webViewInputValue = original;
    Object.defineProperty(prototype, "value", {{
      ...original,
      get() {{
        const text = original.get.call(this);
        const isHidden = text && this.matches({json.dumps(HIDDEN_FIELDS)});
        return isHidden ? {json.dumps(HIDDEN_VALUE)} : text;
      }},
    }});
  }}
}})()"""
_RESTORE = """(() => {
  if (globalThis.webViewInputValue) {
    Object.defineProperty(HTMLInputElement.prototype, "value", globalThis.webViewInputValue);
    delete globalThis.webViewInputValue;
  }
})()"""


def _open_session(root: Any, page: Any) -> Any:
    """Return a CDP session for `root`. Most frames share the one of their page."""
    if root is not page:
        with suppress(PlaywrightError):
            return page.context.new_cdp_session(root)
    return page.context.new_cdp_session(page)


def _watch_worlds(session: Any, name: str) -> dict[int, str]:
    """Return the worlds called `name`, kept up to date while the session is open."""
    worlds: dict[int, str] = {}

    def add(event: dict[str, Any]) -> None:
        context = event["context"]
        if context["name"] == name:
            worlds[context["id"]] = context["uniqueId"]

    session.on("Runtime.executionContextCreated", add)
    session.on(
        "Runtime.executionContextDestroyed",
        lambda event: worlds.pop(event["executionContextId"], None),
    )
    session.on("Runtime.executionContextsCleared", lambda _: worlds.clear())
    session.send("Runtime.enable")
    return worlds


def _run_in_worlds(session: Any, worlds: dict[int, str], script: str) -> bool:
    """Run `script` in each world. Return False when one of them did not run it."""
    done = True
    for unique_id in worlds.values():
        try:
            answer = session.send(
                "Runtime.evaluate", {"expression": script, "uniqueContextId": unique_id}
            )
        except PlaywrightError:
            done = False
        else:
            done = done and "exceptionDetails" not in answer
    return done


def _take_hidden(session: Any, worlds: dict[int, str], take: Callable[[], str]) -> str | None:
    """Return the snapshot, or None when a document was not covered by the rule."""
    covered = dict(worlds)
    try:
        is_hidden = _run_in_worlds(session, covered, _HIDE)
        text = take()
    finally:
        _run_in_worlds(session, covered, _RESTORE)
    return text if is_hidden and covered and covered == worlds else None


def without_passwords(root: Any, take: Callable[[], str], *, timeout_ms: int | None = None) -> str:
    """Return the text of `take`, a snapshot of `root`, with no password in it.

    `root` is a Page or a Frame. `timeout_ms` limits the wait for a document
    that answers; None is the default timeout of the page. When the passwords
    cannot be hidden and the document has a password field, raise the error of
    Playwright instead of returning them.
    """
    page = getattr(root, "page", root)
    root.locator(":root").first.wait_for(state="attached", timeout=timeout_ms)
    implementation = getattr(page, "_impl_obj", None)
    world_name = f"{WORLD_PREFIX}{getattr(implementation, '_guid', '')}"
    session = _open_session(root, page)
    try:
        worlds = _watch_worlds(session, world_name)
        has_world = bool(worlds)
        deadline = time.monotonic() + SETTLE_TIMEOUT_S
        while has_world and time.monotonic() < deadline:
            text = _take_hidden(session, worlds, take)
            if text is not None:
                return text
    finally:
        with suppress(PlaywrightError):
            session.detach()
    fields = root.locator(HIDDEN_FIELDS)
    had_field = fields.count() > 0
    text = take()
    if had_field or fields.count():
        raise PlaywrightError(CANNOT_HIDE)
    return text
