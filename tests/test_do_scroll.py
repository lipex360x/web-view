"""`web-view do scroll-into-view` on elements that the page does not show."""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

PAGE = '<p id="unseen" style="visibility: hidden">a</p><p id="absent" style="display: none">b</p>'


def test_scroll_needs_a_layout_box_but_not_visibility(browser_page: Any) -> None:
    browser_page.set_content(PAGE)
    browser_page.locator("#unseen").scroll_into_view_if_needed(timeout=5000)
    with pytest.raises(PlaywrightTimeoutError):
        browser_page.locator("#absent").scroll_into_view_if_needed(timeout=300)
