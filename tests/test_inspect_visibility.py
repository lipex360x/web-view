from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import sync_playwright

from web_view.cli import main

from .conftest import FakeInstance, make_fake_page


def test_visibility_targets_selected_tab_and_bounded_matches(
    fake_cdp: dict[str, Any], capsys: Any
) -> None:
    fake_cdp["instances"] = [FakeInstance(pid=111, port=9222)]
    fake_cdp["pages"] = [make_fake_page(page_url="https://example.test")]
    expected = {"visibility": [{"tag": "button", "text": "Hidden"}], "total": 2, "truncated": True}
    fake_cdp["evaluate_result"] = expected
    assert main(["inspect", "--selector", "button", "--visibility", "--limit", "1"]) == 0
    assert json.loads(capsys.readouterr().out) == expected
    assert fake_cdp["evaluate_calls"][0]["argument"] == {
        "selector": "button",
        "kinds": ["visibility"],
        "limit": 1,
    }


@pytest.mark.parametrize("limit", ["0", "-1", "101", "invalid"])
def test_visibility_rejects_invalid_limit(limit: str) -> None:
    with pytest.raises(SystemExit):
        main(["inspect", "--visibility", "--limit", limit])


def test_visibility_evidence_in_real_browser() -> None:
    from web_view.cli._inspect import _SCRIPT

    with sync_playwright() as playwright:
        executable = os.environ.get("WEB_VIEW_TEST_CHROME", playwright.chromium.executable_path)
        if not Path(executable).is_file():
            pytest.skip("Chrome is unavailable; set WEB_VIEW_TEST_CHROME to its executable")
        browser = playwright.chromium.launch(executable_path=executable, headless=True)
        try:
            page = browser.new_page()
            page.set_content(
                "<button>Visible</button><button hidden>Hidden</button>"
                "<div style='display:none'><button>Ancestor</button></div>"
                "<button style='visibility:hidden'>CSS</button>"
            )
            result: Any = page.evaluate(
                _SCRIPT, {"selector": "button", "kinds": ["visibility"], "limit": 4}
            )
            assert result["total"] == 4 and not result["truncated"]
            visible, hidden, ancestor, css = result["visibility"]
            assert visible["text"] == "Visible" and visible["rendered"]
            assert not hidden["rendered"] and hidden["hidden_attribute"]
            assert not ancestor["rendered"] and any(
                item["display"] == "none" for item in ancestor["ancestors"]
            )
            assert not css["rendered"] and css["visibility"] == "hidden"
            limited: Any = page.evaluate(
                _SCRIPT, {"selector": "button", "kinds": ["visibility"], "limit": 1}
            )
            assert (
                limited["total"] == 4 and limited["truncated"] and len(limited["visibility"]) == 1
            )
            missing: Any = page.evaluate(
                _SCRIPT, {"selector": ".missing", "kinds": ["visibility"], "limit": 1}
            )
            assert "error" in missing
            page.set_content("<textarea>private value</textarea>")
            field: Any = page.evaluate(
                _SCRIPT, {"selector": "textarea", "kinds": ["visibility"], "limit": 1}
            )
            assert field["visibility"][0]["text"] is None
        finally:
            browser.close()


FORM = """<!doctype html>
<div id="box"><h1>Edit note</h1>
<form><label>Kind <select name="kind"><option>alpha</option><option selected>beta</option></select>
</label><label>Note <textarea name="note">saved private note</textarea></label>
<label>Name <input name="name" value="saved name"></label></form></div>
<div id="closed" hidden><h2>Closed</h2> <a href="#next">Next
<textarea>saved private note</textarea></a>
<label>Note <textarea name="other">saved private note</textarea></label></div>
<textarea id="alone" hidden>saved private note</textarea>
<svg id="drawing"><foreignObject><p>Drawn</p><textarea>saved private note</textarea>
</foreignObject></svg>
<textarea id="holder"></textarea>
<script>
  const child = document.createElement("b");
  child.id = "child";
  child.textContent = "saved private note";
  document.getElementById("holder").append(child);
</script>
"""
KINDS = ["--text", "--links", "--fields", "--visibility"]


@pytest.fixture
def inspect(chrome_port: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Any:
    document = tmp_path / "form.html"
    document.write_text(FORM, encoding="utf-8")
    port = ["--port", str(chrome_port)]
    assert main(["navigate", "--url", document.as_uri(), *port]) == 0

    def run_inspect(selector: str, *kinds: str) -> str:
        capsys.readouterr()
        assert main(["inspect", "--selector", selector, *kinds, *port]) == 0
        return capsys.readouterr().out

    return run_inspect


@pytest.mark.parametrize("kinds", [*([kind] for kind in KINDS), KINDS, []])
@pytest.mark.parametrize(
    "selector", ["#box", "#closed", "#closed a", "#alone", "#drawing", "#child", "textarea", "html"]
)
def test_no_option_prints_the_text_of_a_textarea(
    inspect: Any, selector: str, kinds: list[str]
) -> None:
    output = inspect(selector, *kinds)
    assert "private note" not in output
    assert "saved name" not in output


def test_text_around_a_textarea_keeps_the_rest(inspect: Any) -> None:
    result = json.loads(inspect("#box", "--visibility", "--text"))
    assert result["visibility"][0]["text"].split() == [
        "Edit",
        "note",
        "Kind",
        "alphabeta",
        "Note",
        "Name",
    ]
    assert result["text"] == "Edit note\nKind \nalpha\nbeta\n Note  Name "
    closed = json.loads(inspect("#closed"))
    assert closed["text"].split() == ["Closed", "Next", "Note"]
    assert closed["links"][0]["text"] == "Next"
    assert [field["label"] for field in closed["fields"]] == [None, "Note"]
    drawing = json.loads(inspect("#drawing", "--visibility", "--text"))
    assert drawing["visibility"][0]["text"] == drawing["text"].strip() == "Drawn"


def test_text_typed_in_a_textarea_is_not_printed(inspect: Any, chrome_port: int) -> None:
    fill = ["do", "fill", "--selector", "[name=note]", "--value", "typed text"]
    assert main([*fill, "--port", str(chrome_port)]) == 0
    output = inspect("#box", *KINDS)
    assert "Edit note" in output
    assert "typed text" not in output
    assert "private note" not in output
