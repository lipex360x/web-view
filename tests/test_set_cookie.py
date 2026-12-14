"""`cdp.set_cookie` takes a URL alone, or a domain with an optional path."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from web_view import cdp

SITE = "https://example.com"


def _stored(page: Any, target_url: str = SITE) -> list[tuple[str, str, str]]:
    cookies = cdp.get_cookies(page.context, urls=[target_url])
    return [(cookie["name"], cookie["domain"], cookie["path"]) for cookie in cookies]


@pytest.mark.parametrize(
    ("target_url", "path"), [(SITE, "/"), (f"{SITE}/app/page", "/app")], ids=["root", "nested"]
)
def test_target_url_alone_takes_the_path_of_the_url(
    browser_page: Any, target_url: str, path: str
) -> None:
    cdp.set_cookie(browser_page.context, name="a", value="1", target_url=target_url)
    assert _stored(browser_page, target_url) == [("a", "example.com", path)]


def test_domain_alone_stores_the_root_path(browser_page: Any) -> None:
    cdp.set_cookie(browser_page.context, name="a", value="1", domain="example.com")
    assert _stored(browser_page) == [("a", "example.com", "/")]


def test_domain_with_a_path_stores_that_path(browser_page: Any) -> None:
    cdp.set_cookie(browser_page.context, name="a", value="1", domain="example.com", path="/app")
    assert _stored(browser_page, f"{SITE}/app") == [("a", "example.com", "/app")]


def test_target_url_sends_no_path_to_playwright() -> None:
    sent: list[dict[str, Any]] = []
    context = SimpleNamespace(add_cookies=sent.extend)
    cdp.set_cookie(context, name="a", value="1", target_url=SITE)
    assert sent == [{"name": "a", "value": "1", "url": SITE}]


@pytest.mark.parametrize(
    "scope",
    [
        {"target_url": SITE, "path": "/"},
        {"target_url": SITE, "domain": "example.com"},
        {"path": "/app"},
        {},
    ],
    ids=["url-and-path", "url-and-domain", "path-only", "neither"],
)
def test_an_invalid_scope_names_both_options(browser_page: Any, scope: dict[str, str]) -> None:
    with pytest.raises(ValueError, match=r"target_url alone.*domain with an optional path"):
        cdp.set_cookie(browser_page.context, name="a", value="1", **scope)
    assert cdp.get_cookies(browser_page.context) == []
