"""`resize` says when the page of the tab did not follow the window."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from web_view.cli import main

from .conftest import RUN_CLI, FakeInstance, make_fake_page

SIZE = ["eval", "--tab", "form.html", "--js", "[innerWidth, outerWidth]"]


@pytest.fixture
def run(chrome_port: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Any:
    def run_command(*command: str) -> tuple[str, str]:
        assert main([*command, "--port", str(chrome_port)]) == 0
        printed = capsys.readouterr()
        return printed.out, printed.err

    for name in ("form", "page"):
        (tmp_path / f"{name}.html").write_text(f"<h1>{name}</h1>", encoding="utf-8")
    run_command("navigate", "--tab", "0", "--url", (tmp_path / "form.html").as_uri())
    return run_command


@pytest.fixture
def run_behind(run: Any, tmp_path: Path) -> Any:
    run("resize", "--tab", "form.html", "--width", "1200", "--height", "800")
    run("tab", "new", "--url", (tmp_path / "page.html").as_uri())
    yield run
    run("tab", "close", "--tab", "page.html")


def _resize(width: int, *extra: str) -> list[str]:
    return ["resize", "--tab", "form.html", "--width", str(width), "--height", "600", *extra]


def test_resize_of_the_tab_in_front_prints_no_warning(run: Any) -> None:
    assert run(*_resize(900)) == ("resized: 900x600\n", "")
    assert json.loads(run(*SIZE)[0]) == [900, 900]


def test_resize_to_the_size_the_window_has_prints_no_warning(run: Any) -> None:
    run(*_resize(900))
    assert run(*_resize(900)) == ("resized: 900x600\n", "")


def test_resize_below_the_minimum_width_prints_no_warning_in_front(run: Any) -> None:
    assert run(*_resize(300)) == ("resized: 300x600\n", "")


def test_resize_behind_another_tab_warns_until_the_tab_is_in_front(
    run_behind: Any, chrome_port: int
) -> None:
    output, message = run_behind(*_resize(900))
    assert output == "resized: 900x600\n"
    assert message.startswith("warning: ")
    assert len(message.splitlines()) == 1
    assert "keeps its size until the tab is in front" in message
    switch = f"web-view tab switch --tab form.html --port {chrome_port}"
    assert message.endswith(f"{switch}\n")
    assert json.loads(run_behind(*SIZE)[0]) == [1200, 1200]
    run_behind("tab", "switch", "--tab", "form.html")
    assert json.loads(run_behind(*SIZE)[0]) == [900, 900]


def test_resize_behind_another_tab_warns_again_for_the_same_size(run_behind: Any) -> None:
    run_behind(*_resize(900))
    assert run_behind(*_resize(900))[1].startswith("warning: ")


def test_quiet_resize_behind_another_tab_still_warns(run_behind: Any) -> None:
    output, message = run_behind(*_resize(900, "--quiet"))
    assert output == ""
    assert message.startswith("warning: ")


def test_warning_comes_after_the_ack_when_both_go_to_one_place(
    run_behind: Any, chrome_port: int
) -> None:
    result = subprocess.run(
        [sys.executable, "-c", RUN_CLI, *_resize(900), "--port", str(chrome_port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=60,
    )
    first, second = result.stdout.splitlines()
    assert first == "resized: 900x600"
    assert second.startswith("warning: ")


def test_warning_gives_a_command_that_can_be_copied(
    fake_cdp: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    fake_cdp["instances"] = [FakeInstance(pid=111, port=9222)]
    fake_cdp["pages"] = [make_fake_page(page_url="https://example.com/a b")]
    fake_cdp["page_has_window_size"] = False
    size = ["--width", "900", "--height", "600"]
    assert main(["resize", *size]) == 0
    assert capsys.readouterr().err.endswith(": web-view tab switch\n")
    assert main(["resize", *size, "--tab", "a b"]) == 0
    assert capsys.readouterr().err.endswith(": web-view tab switch --tab 'a b'\n")
    assert main(["resize", *size, "--tab", "-1"]) == 0
    assert capsys.readouterr().err.endswith(": web-view tab switch --tab -1\n")
