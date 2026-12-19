"""`cdp.set_cookie` takes a URL, or a domain with an optional path."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from web_view import cdp

SITE = "https://example.com"
CAFE = "/caf%C3%A9"


def _stored(page: Any, target_url: str = SITE) -> list[tuple[str, str, str]]:
    cookies = cdp.get_cookies(page.context, urls=[target_url])
    return [(cookie["name"], cookie["domain"], cookie["path"]) for cookie in cookies]


@pytest.mark.parametrize(
    ("target_url", "domain", "path", "secure"),
    [
        (SITE, "example.com", "/", True),
        (f"{SITE}/", "example.com", "/", True),
        (f"{SITE}/app", "example.com", "/", True),
        (f"{SITE}/app/", "example.com", "/app", True),
        (f"{SITE}/app/page", "example.com", "/app", True),
        (f"{SITE}/app/page?next=/one/two#/three", "example.com", "/app", True),
        (f"{SITE}/app/../other/page", "example.com", "/other", True),
        ("http://example.com/app/page", "example.com", "/app", False),
        ("https://EXAMPLE.com:8443/app/page", "example.com", "/app", True),
        ("https://b\u00fccher.example/caf\u00e9/page", "xn--bcher-kva.example", CAFE, True),
        ("http://[::1]:8000/app/page", "[::1]", "/app", False),
    ],
    ids=[
        "no-path",
        "root",
        "file",
        "folder",
        "nested",
        "query",
        "dots",
        "http",
        "port",
        "unicode",
        "ipv6",
    ],
)
def test_target_url_alone_gives_the_domain_the_path_and_secure(
    browser_page: Any, target_url: str, domain: str, path: str, secure: bool
) -> None:
    cdp.set_cookie(browser_page.context, name="a", value="1", target_url=target_url)
    (cookie,) = cdp.get_cookies(browser_page.context)
    assert (cookie["domain"], cookie["path"], cookie["secure"]) == (domain, path, secure)


@pytest.mark.parametrize(
    ("given", "domain", "path"),
    [
        ({"path": "/other"}, "example.com", "/other"),
        ({"domain": ".example.com"}, ".example.com", "/app"),
        ({"domain": "example.org", "path": "/other"}, "example.org", "/other"),
    ],
    ids=["path", "domain", "both"],
)
def test_a_given_path_or_domain_wins_over_the_target_url(
    browser_page: Any, given: dict[str, str], domain: str, path: str
) -> None:
    target_url = f"{SITE}/app/page"
    cdp.set_cookie(browser_page.context, name="a", value="1", target_url=target_url, **given)
    (cookie,) = cdp.get_cookies(browser_page.context)
    assert (cookie["domain"], cookie["path"], cookie["secure"]) == (domain, path, True)


def test_secure_is_kept_for_an_http_target_url(browser_page: Any) -> None:
    target_url = "http://example.com"
    cdp.set_cookie(browser_page.context, name="a", value="1", target_url=target_url, secure=True)
    (cookie,) = cdp.get_cookies(browser_page.context)
    assert cookie["secure"] is True


def test_domain_alone_stores_the_root_path(browser_page: Any) -> None:
    cdp.set_cookie(browser_page.context, name="a", value="1", domain="example.com")
    assert _stored(browser_page) == [("a", "example.com", "/")]


def test_domain_with_a_path_stores_that_path(browser_page: Any) -> None:
    cdp.set_cookie(browser_page.context, name="a", value="1", domain="example.com", path="/app")
    assert _stored(browser_page, f"{SITE}/app") == [("a", "example.com", "/app")]


def test_playwright_gets_the_domain_and_the_path_and_no_url() -> None:
    sent: list[dict[str, Any]] = []
    context = SimpleNamespace(add_cookies=sent.extend)
    cdp.set_cookie(context, name="a", value="1", target_url=f"{SITE}/app/page")
    assert sent == [
        {"name": "a", "value": "1", "domain": "example.com", "path": "/app", "secure": True}
    ]


@pytest.mark.parametrize("scope", [{"path": "/app"}, {}], ids=["path-only", "neither"])
def test_a_call_without_a_scope_names_both_options(
    browser_page: Any, scope: dict[str, str]
) -> None:
    with pytest.raises(ValueError, match=r"pass target_url, or domain with an optional path"):
        cdp.set_cookie(browser_page.context, name="a", value="1", **scope)
    assert cdp.get_cookies(browser_page.context) == []


@pytest.mark.parametrize(
    "target_url",
    ["", "about:blank", "data:text/html,x", "file:///page", "ftp://example.com/a", "example.com/a"],
)
def test_a_target_url_that_cannot_have_a_cookie_is_refused(target_url: str) -> None:
    sent: list[dict[str, Any]] = []
    context = SimpleNamespace(add_cookies=sent.extend)
    with pytest.raises(ValueError, match="target_url must be an http or https URL with a host"):
        cdp.set_cookie(context, name="a", value="1", target_url=target_url)
    assert sent == []
