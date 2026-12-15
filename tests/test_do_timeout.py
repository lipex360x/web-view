"""`--timeout` of `do scroll-into-view`, and of `do fill` and `do upload` with `--selector`."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from web_view import cdp
from web_view.cli import main

from .conftest import FakeInstance, make_fake_page

MISSING_PAGE = "data:text/html,<p>timeout test</p>"
SELECTOR = "#missing"
MISSING_TARGETS = {
    "scroll-selector": ["scroll-into-view", "--selector", SELECTOR],
    "scroll-role": ["scroll-into-view", "--role", "region", "--name", "Missing"],
    "fill-selector": ["fill", "--selector", SELECTOR, "--value", "x"],
    "upload-selector": ["upload", "--selector", SELECTOR],
}


@pytest.fixture
def attachment(tmp_path: Path) -> str:
    path = tmp_path / "attachment.txt"
    path.write_text("attachment")
    return str(path)


def _verb_arguments(name: str, attachment: str) -> list[str]:
    verb_arguments = list(MISSING_TARGETS[name])
    if verb_arguments[0] == "upload":
        verb_arguments += ["--file", attachment]
    return verb_arguments


@pytest.mark.parametrize("name", sorted(MISSING_TARGETS))
def test_a_missing_element_fails_within_the_given_timeout(
    chrome_port: int, capsys: pytest.CaptureFixture[str], attachment: str, name: str
) -> None:
    port = ["--port", str(chrome_port)]
    assert main(["navigate", "--url", MISSING_PAGE, "--tab", "0", *port]) == 0
    capsys.readouterr()
    started = time.monotonic()
    exit_code = main(["do", *_verb_arguments(name, attachment), "--timeout", "1", *port])
    elapsed = time.monotonic() - started
    error = capsys.readouterr().err
    assert exit_code == 1
    assert elapsed < 5
    assert "configured timeout: 1s" in error
    assert "30000ms" not in error


@pytest.fixture
def present_page(fake_cdp: dict[str, Any]) -> Any:
    page = make_fake_page(
        page_url="https://example.test",
        present_roles=[("region", "Footer"), ("textbox", "Email"), ("button", "Pick")],
        present_selectors=[SELECTOR],
    )
    fake_cdp["instances"] = [FakeInstance(pid=111, port=9501)]
    fake_cdp["pages"] = [page]
    return page


def _locator_action(page: Any) -> tuple[str, Any]:
    actions = [action for locator in page.locator_calls for action in locator.actions]
    assert len(actions) == 1
    return actions[0]


@pytest.mark.parametrize(
    ("verb_arguments", "action"),
    [
        (["scroll-into-view"], "scroll_into_view"),
        (["fill", "--value", "x"], "fill"),
        (["upload"], "upload"),
    ],
)
@pytest.mark.parametrize(("given", "expected"), [([], 30000), (["--timeout", "2"], 2000)])
def test_a_selector_action_gets_the_timeout(
    present_page: Any,
    attachment: str,
    verb_arguments: list[str],
    action: str,
    given: list[str],
    expected: int,
) -> None:
    extra = ["--file", attachment] if verb_arguments[0] == "upload" else []
    command = ["do", *verb_arguments, "--selector", SELECTOR, *extra, *given]
    assert main(command) == 0
    recorded, keywords = _locator_action(present_page)
    assert recorded == action
    assert keywords["timeout"] == expected


@pytest.mark.parametrize(
    ("verb_arguments", "recorder", "default"),
    [
        (["scroll-into-view", "--role", "region", "--name", "Footer"], "scroll_into_view", 30),
        (["fill", "--role", "textbox", "--name", "Email", "--value", "x"], "fill", 15),
        (["upload", "--role", "button", "--name", "Pick"], "upload", 15),
    ],
)
@pytest.mark.parametrize("given", [None, 2.0])
def test_a_role_action_gets_the_timeout(
    present_page: Any,
    fake_cdp: dict[str, Any],
    attachment: str,
    verb_arguments: list[str],
    recorder: str,
    default: float,
    given: float | None,
) -> None:
    extra = ["--file", attachment] if verb_arguments[0] == "upload" else []
    timeout = [] if given is None else ["--timeout", f"{given:g}"]
    assert main(["do", *verb_arguments, *extra, *timeout]) == 0
    call = fake_cdp[f"{recorder}_calls"][0]
    assert call["keyword"]["timeout_s"] == (default if given is None else given)


def test_the_error_gives_the_default_wait_that_was_used(
    present_page: Any, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_positional: Any, **_keywords: Any) -> None:
        raise PlaywrightTimeoutError(
            "Locator.scroll_into_view_if_needed: Timeout 30000ms exceeded."
        )

    monkeypatch.setattr(cdp, "scroll_into_view", fail)
    assert main(["do", "scroll-into-view", "--role", "region", "--name", "Footer"]) == 1
    assert "configured timeout: 30s" in capsys.readouterr().err


@pytest.mark.parametrize("verb", ["scroll-into-view", "fill", "upload"])
def test_the_help_no_longer_says_the_timeout_is_ignored(
    capsys: pytest.CaptureFixture[str], verb: str
) -> None:
    with pytest.raises(SystemExit):
        main(["do", verb, "--help"])
    assert "ignored" not in capsys.readouterr().out


def test_the_library_scroll_takes_a_timeout(browser_page: Any) -> None:
    browser_page.set_content("<p>timeout test</p>")
    started = time.monotonic()
    with pytest.raises(PlaywrightTimeoutError):
        cdp.scroll_into_view(browser_page, "region", "Missing", timeout_s=0.5)
    assert time.monotonic() - started < 5
