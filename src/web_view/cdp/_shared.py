"""Helpers reused by multiple modules of the `cdp` package.

Centralises small reuse points:

  * `read_version_endpoint` / `poll_localhost_json`: one request to
    `http://localhost:<port>/json/version`. The first returns the answer; the
    second is the probe used by `is_cdp_ready` and `wait_for_chrome_stopped`
    to ask whether Chrome is currently listening.
  * `locator_by_role` / `wait_locator` — the locator + `wait_for(state=…)`
    pair shared by every element-interaction helper (`click`, `fill`,
    `hover`, …) and by `inspect_element`.
  * `ensure_storage_kind` — the `kind in {"local", "session"}` guard used
    by every storage helper.
  * `write_whole` writes a file and leaves no part of it behind on a failure.
"""

from __future__ import annotations

import http.client
import re
from contextlib import suppress
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

STORAGE_KINDS: tuple[str, str] = ("local", "session")


def same_origin(first_url: str, second_url: str) -> bool:
    """Return True when both URLs share scheme + host + port (the web origin).

    Local `file://` URLs have no host or port, so any two of them compare
    equal — which is the behaviour the snapshot recursion wants for a course
    served from disk.
    """
    first = urlsplit(first_url)
    second = urlsplit(second_url)
    return (first.scheme, first.hostname, first.port) == (
        second.scheme,
        second.hostname,
        second.port,
    )


def read_version_endpoint(port: int, *, request_timeout_s: float = 1.0) -> bytes | None:
    """Return the body of `http://localhost:<port>/json/version`, or None on any failure.

    Uses `http.client` directly (no URL parsing) so the connection is locked
    to plain HTTP on localhost. The browser answers without opening a tab or
    attaching to a page.
    """
    connection = http.client.HTTPConnection("localhost", port, timeout=request_timeout_s)
    try:
        connection.request("GET", "/json/version")
        response = connection.getresponse()
        body = response.read()
        return body if response.status == http.client.OK else None
    except (OSError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def poll_localhost_json(port: int, *, request_timeout_s: float = 1.0) -> bool:
    """One probe of `http://localhost:<port>/json/version`.

    Returns True when the endpoint responds with a successful status,
    False on any failure. Callers layer the polling loop on top of this
    primitive.
    """
    return read_version_endpoint(port, request_timeout_s=request_timeout_s) is not None


def write_whole(destination: Path, content: str | bytes) -> None:
    """Write `content` to `destination`. When only a part can be written, remove the file.

    Text is written as UTF-8. A destination that cannot be opened is not touched.
    """
    is_text = isinstance(content, str)
    handle = destination.open("w" if is_text else "wb", encoding="utf-8" if is_text else None)
    try:
        with handle:
            handle.write(content)
    except BaseException:
        if destination.is_file():
            with suppress(OSError):
                destination.unlink()
        raise


def locator_by_role(root: Any, role: str, name: Any, *, exact: bool) -> Any:
    """Resolve a Playwright locator by accessible role + name.

    `name` can be a string (matched literally — `exact` controls the mode)
    or a compiled regex (Playwright handles regex natively; the `exact`
    flag is irrelevant in that branch).
    """
    if isinstance(name, re.Pattern):
        return root.get_by_role(role, name=name)
    return root.get_by_role(role, name=name, exact=exact)


def wait_locator(
    root: Any,
    role: str,
    name: Any,
    *,
    exact: bool,
    timeout_s: float,
    state: str = "visible",
) -> Any:
    """Resolve a locator and wait for it to reach `state`. Returns the locator."""
    locator = locator_by_role(root, role, name, exact=exact)
    locator.wait_for(state=state, timeout=int(timeout_s * 1000))
    return locator


def ensure_storage_kind(kind: str) -> None:
    """Validate the `kind` arg used by `get_storage` / `set_storage_item` / `clear_storage`."""
    if kind not in STORAGE_KINDS:
        raise ValueError(f"kind must be one of {STORAGE_KINDS!r}")
