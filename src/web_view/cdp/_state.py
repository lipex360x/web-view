"""Browser-side state: cookies, web storage, clipboard."""

from __future__ import annotations

from typing import Any, cast
from urllib.parse import urlsplit

from ._shared import ensure_storage_kind


def get_cookies(context: Any, *, urls: list[str] | None = None) -> list[dict[str, Any]]:
    """Return the context's cookies, optionally filtered to `urls`."""
    if urls:
        return list(context.cookies(urls))
    return list(context.cookies())


def _url_scope(target_url: str) -> tuple[str, str, bool]:
    """Return the host, the default path of RFC 6265 (section 5.1.4) and if it is https."""
    parts = urlsplit(target_url)
    host = parts.hostname
    if parts.scheme not in ("http", "https") or not host:
        raise ValueError("target_url must be an http or https URL with a host")
    folder = parts.path.rpartition("/")[0]
    return f"[{host}]" if ":" in host else host, folder or "/", parts.scheme == "https"


def set_cookie(
    context: Any,
    *,
    name: str,
    value: str,
    target_url: str | None = None,
    domain: str | None = None,
    path: str | None = None,
    expires: float | None = None,
    http_only: bool = False,
    secure: bool = False,
    same_site: str | None = None,
) -> None:
    """Add a single cookie, scoped by `target_url` or by `domain`.

    With `target_url`, the cookie gets the host of that URL, its default path
    (`/app` for `/app/page` and for `/app/`, `/` for no path), and `secure` when
    the URL is https. A `domain` or a `path` that is also given wins. With
    `domain` and no `target_url`, `path` defaults to `/`. A call with neither of
    the two, or a `target_url` that is not http or https, raises `ValueError`.
    """
    default_domain, default_path = domain, "/"
    if target_url is not None:
        default_domain, default_path, is_https = _url_scope(target_url)
        secure = secure or is_https
    elif domain is None:
        raise ValueError("pass target_url, or domain with an optional path")
    cookie: dict[str, Any] = {
        "name": name,
        "value": value,
        "domain": default_domain if domain is None else domain,
        "path": default_path if path is None else path,
    }
    if expires is not None:
        cookie["expires"] = expires
    if http_only:
        cookie["httpOnly"] = True
    if secure:
        cookie["secure"] = True
    if same_site is not None:
        cookie["sameSite"] = same_site
    context.add_cookies([cookie])


def clear_cookies(context: Any) -> None:
    context.clear_cookies()


def get_storage(page: Any, *, kind: str = "local") -> dict[str, str]:
    """Dump localStorage (kind='local') or sessionStorage (kind='session')."""
    ensure_storage_kind(kind)
    store = f"{kind}Storage"
    return cast(
        dict[str, str],
        page.evaluate(
            f"() => {{ const out = {{}}; for (let i = 0; i < {store}.length; i++) "
            f"{{ const k = {store}.key(i); out[k] = {store}.getItem(k); }} return out; }}"
        ),
    )


def set_storage_item(page: Any, key: str, value: str, *, kind: str = "local") -> None:
    ensure_storage_kind(kind)
    page.evaluate(
        f"([k, v]) => {kind}Storage.setItem(k, v)",
        [key, value],
    )


def clear_storage(page: Any, *, kind: str = "local") -> None:
    ensure_storage_kind(kind)
    page.evaluate(f"() => {kind}Storage.clear()")


def read_clipboard(page: Any) -> str:
    """Read the OS clipboard from the page context.

    Requires `clipboard-read` permission on the BrowserContext.
    """
    return cast(str, page.evaluate("() => navigator.clipboard.readText()"))


def write_clipboard(page: Any, text: str) -> None:
    """Write `text` to the OS clipboard from the page context."""
    page.evaluate("(t) => navigator.clipboard.writeText(t)", text)
