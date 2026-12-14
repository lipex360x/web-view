"""The help texts, the README and the bundled skill describe what the code does."""

from __future__ import annotations

import ast
from importlib import metadata
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest

from web_view import cdp
from web_view.cli import main


def _help(capsys: Any, *command: str) -> str:
    with pytest.raises(SystemExit):
        main([*command, "--help"])
    return " ".join(capsys.readouterr().out.split())


def _skill() -> str:
    return files("web_view.skill").joinpath("SKILL.md").read_text(encoding="utf-8")


def _readme() -> str:
    return (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")


def test_start_help_names_the_page_chrome_opens(capsys: Any) -> None:
    text = _help(capsys, "start")
    assert "New Tab page" in text
    assert "about:blank" not in text


@pytest.mark.parametrize("command", [("navigate",), ("snap",), ("tab",), ("tab", "switch")])
def test_help_says_the_default_is_the_first_tab(capsys: Any, command: tuple[str, ...]) -> None:
    text = _help(capsys, *command)
    assert "first tab" in text
    assert "non-helper" not in text


def test_documents_say_the_default_is_the_first_tab() -> None:
    assert "non-helper" not in _readme()
    assert "non-helper" not in _skill()


def test_do_help_gives_the_limits_of_automatic_frames_and_timeouts(capsys: Any) -> None:
    text = _help(capsys, "do")
    assert "every same-origin frame" not in text
    assert "cross-origin" in text
    assert "fill and upload with --selector" in text


def test_drag_help_points_to_a_call_that_takes_selectors(capsys: Any) -> None:
    assert "page.drag_and_drop" in _help(capsys, "do", "drag")


@pytest.mark.parametrize("scope", ["domain", "target_url"])
def test_readme_cookie_example_adds_the_cookie(browser_page: Any, scope: str) -> None:
    examples = [
        line
        for line in _readme().splitlines()
        if line.startswith("cdp.set_cookie(") and f"{scope}=" in line
    ]
    assert len(examples) == 1
    call = ast.parse(examples[0], mode="eval").body
    assert isinstance(call, ast.Call)
    options = {str(keyword.arg): ast.literal_eval(keyword.value) for keyword in call.keywords}
    cdp.set_cookie(browser_page.context, **options)
    cookies = cdp.get_cookies(browser_page.context, urls=["https://example.com"])
    assert [(cookie["name"], cookie["value"]) for cookie in cookies] == [("session", "abc")]


def test_documents_give_the_eval_result_of_a_dom_node(browser_page: Any, capsys: Any) -> None:
    assert cdp.evaluate(browser_page, "document.body") == "ref: <Node>"
    for text in (_help(capsys, "eval"), _skill(), _readme()):
        assert "ref: <Node>" in text


def test_readme_reference_lists_perf_and_the_eval_argument() -> None:
    reference = _readme().split("## CLI reference")[1].split("## Library reference")[0]
    assert "web-view perf" in reference
    assert "[--argument JSON]" in reference


def test_skill_has_no_personal_path() -> None:
    assert "/Users/" not in _skill()


def test_skill_points_to_the_issue_guide_and_does_not_repeat_it() -> None:
    gaps = _skill().split("## Notice tool gaps")[1].split("\n## ")[0]
    assert "web-view issue guide" in gaps
    assert "gh issue" not in gaps
    assert "Reproduction" not in gaps


def test_documents_name_the_issue_command() -> None:
    reference = _readme().split("## CLI reference")[1].split("## Library reference")[0]
    for verb in ("guide", "facts", "check"):
        assert f"web-view issue {verb}" in reference
    agents = (Path(__file__).parent.parent / "AGENTS.md").read_text(encoding="utf-8")
    assert "web-view issue guide" in agents


def test_skill_states_the_version_of_the_package() -> None:
    assert f"**{metadata.version('web-view')}**" in _skill()
