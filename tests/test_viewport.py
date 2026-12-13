from __future__ import annotations

import json
import socket
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from web_view import cdp
from web_view.cli import main
from web_view.cli._shared import connected_tab

from .conftest import FakeInstance, browser_executable, make_fake_page

NARROW = ["--viewport", "360x740"]
PAGE = """<!doctype html>
<title>Responsive</title>
<style>
  #narrow { display: none }
  @media (max-width: 500px) { #narrow { display: block } #wide { display: none } }
</style>
<nav id="wide">Wide layout</nav>
<main id="narrow">
  <p>Narrow layout</p>
  <button>Menu</button><button>Target</button>
  <input aria-label="Email"><input type="checkbox" aria-label="Agree">
  <input type="file" aria-label="Report">
</main>
<script>
  window.resizes = [];
  window.keys = [];
  addEventListener("resize", () => resizes.push(innerWidth));
  addEventListener("keydown", () => keys.push(innerWidth));
</script>
"""
MENU = ["--role", "button", "--name", "Menu"]
ELEMENT_VERBS = [
    ["click", *MENU],
    ["dblclick", *MENU],
    ["right-click", *MENU],
    ["hover", *MENU],
    ["scroll-into-view", *MENU],
    ["fill", "--role", "textbox", "--name", "Email", "--value", "user@example.com"],
    ["check", "--role", "checkbox", "--name", "Agree"],
    ["upload", "--selector", "input[type=file]", "--file", __file__],
    ["drag", "--from", "button:Menu", "--to", "button:Target"],
]
COMMANDS = [
    ["snap"],
    ["eval", "--js", "innerWidth"],
    ["inspect"],
    ["state"],
    ["wait", "--text", "Ready"],
    ["do", "press", "--keys", "Enter"],
    *(["do", *verb] for verb in ELEMENT_VERBS),
]


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


@pytest.fixture(scope="module")
def chrome_port(tmp_path_factory: pytest.TempPathFactory) -> Iterator[int]:
    with sync_playwright() as playwright:
        executable = browser_executable(playwright.chromium.executable_path)
    if not Path(executable).is_file():
        pytest.skip("Chrome is unavailable; set WEB_VIEW_TEST_CHROME to its executable")
    port = _free_port()
    process = cdp.start_chrome(
        port=port,
        user_data_dir=tmp_path_factory.mktemp("profile"),
        headless=True,
        window_size=(1200, 800),
        binary=executable,
    )
    try:
        yield port
    finally:
        cdp.stop_chrome(process=process)
        process.wait(timeout=15)


@pytest.fixture
def run(chrome_port: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Any:
    document = tmp_path / "page.html"
    document.write_text(PAGE, encoding="utf-8")

    def run_command(*command: str) -> str:
        assert main([*command, "--port", str(chrome_port)]) == 0
        return capsys.readouterr().out

    run_command("navigate", "--url", document.as_uri())
    return run_command


def test_eval_reads_the_requested_viewport_and_the_next_command_does_not(run: Any) -> None:
    size = ["eval", "--js", "[innerWidth, innerHeight]"]
    original = json.loads(run(*size))
    assert original[0] == 1200
    assert json.loads(run(*size, *NARROW)) == [360, 740]
    assert json.loads(run(*size)) == original


def test_page_handles_the_resize_before_the_command_reads(run: Any) -> None:
    assert json.loads(run("eval", "--js", "resizes", *NARROW)) == [360]


def test_snap_image_has_the_requested_width(run: Any, tmp_path: Path) -> None:
    output = run("snap", "narrow", "--image", *NARROW, "--destination-dir", str(tmp_path))
    image, tree = (Path(line) for line in output.splitlines())
    assert int.from_bytes(image.read_bytes()[16:20], "big") == 360
    assert "Narrow layout" in tree.read_text(encoding="utf-8")


def test_read_commands_see_the_narrow_layout(run: Any) -> None:
    for command in (
        ["snap", "--stdout"],
        ["inspect", "--text"],
        ["state", "--text-limit", "200"],
    ):
        output = run(*command, *NARROW)
        assert "Narrow layout" in output
        assert "Wide layout" not in output


def test_wait_checks_the_condition_in_the_requested_viewport(run: Any) -> None:
    assert "satisfied" in run("wait", "--text", "Narrow layout", "--timeout", "3", *NARROW)


@pytest.mark.parametrize("verb", ELEMENT_VERBS, ids=lambda verb: verb[0])
def test_do_verbs_reach_elements_of_the_narrow_layout(run: Any, verb: list[str]) -> None:
    assert run("do", *verb, "--timeout", "3", *NARROW)


def test_do_press_sends_keys_in_the_requested_viewport(run: Any) -> None:
    run("do", "press", "--keys", "a", *NARROW)
    assert json.loads(run("eval", "--js", "keys")) == [360]


@pytest.mark.parametrize("command", COMMANDS, ids=lambda command: " ".join(command[:2]))
def test_invalid_viewport_is_rejected_by_every_command(
    command: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as failure:
        main([*command, "--viewport", "360"])
    assert failure.value.code == 2
    message = capsys.readouterr().err
    assert "argument --viewport: expected <width>x<height>" in message
    assert "'360'" in message


@pytest.mark.parametrize("value", ["", "x", "360x", "x740", "0x740", "-1x740", "3.5x7", "1x2x3"])
def test_viewport_needs_two_positive_whole_numbers(
    value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        main(["state", f"--viewport={value}"])
    assert "expected <width>x<height>" in capsys.readouterr().err


def test_viewport_survives_a_navigation_while_it_is_applied(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_evaluate(*_: Any) -> None:
        raise PlaywrightError("Execution context was destroyed")

    monkeypatch.setattr(cdp, "evaluate", fail_evaluate)
    fake_cdp["instances"] = [FakeInstance(pid=111, port=9500)]
    fake_cdp["pages"] = [make_fake_page(page_url="https://example.com")]
    with connected_tab(9500, None, viewport=(360, 740)) as page:
        assert page is fake_cdp["pages"][0]
    assert fake_cdp["set_viewport_calls"][0]["keyword"] == {"width": 360, "height": 740}


@pytest.mark.parametrize("extra", [[], ["360x740"]])
def test_resize_viewport_fails_and_names_the_new_option(
    fake_cdp: dict[str, Any], capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    with pytest.raises(SystemExit) as failure:
        main(["resize", "--width", "360", "--height", "740", "--viewport", *extra])
    assert failure.value.code == 2
    message = capsys.readouterr().err
    assert "resize --viewport was removed" in message
    assert "--viewport <width>x<height>" in message
    assert fake_cdp["set_viewport_calls"] == fake_cdp["set_window_size_calls"] == []
