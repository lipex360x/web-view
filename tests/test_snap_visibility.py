"""`web-view snap --image` captures only the elements that the page shows."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from web_view.cli import main

PAGE = """<!doctype html>
<title>Visibility</title>
<style>
  body { margin: 0 }
  button, span, i { position: absolute; left: 10px; width: 80px; height: 20px; padding: 0 }
</style>
<button id="shown" class="pair mixed" style="top: 10px">Shown</button>
<button id="hidden" class="pair gone" style="top: 100px; visibility: hidden">Hidden</button>
<div style="visibility: hidden">
  <button id="child" class="gone" style="top: 150px">Child</button>
  <button id="restored" style="top: 200px; visibility: visible">Restored</button>
</div>
<button id="none" class="mixed" style="display: none">None</button>
<button id="clear" style="top: 250px; opacity: 0">Clear</button>
<span id="collapsed" style="top: 300px; visibility: collapse">Collapsed</span>
<i id="flat" class="mixed" style="top: 350px; height: 0"></i>
<i id="thin" style="top: 350px; width: 0"></i>
<button id="below" style="top: 3000px">Below</button>
"""
BUTTON_SIZE = (80, 20)


@pytest.fixture
def snap(chrome_port: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Any:
    document = tmp_path / "page.html"
    document.write_text(PAGE, encoding="utf-8")
    port = ["--port", str(chrome_port)]
    assert main(["navigate", "--url", document.as_uri(), *port]) == 0
    capsys.readouterr()

    def run_snap(*options: str) -> tuple[int, str, str]:
        destination = ["--destination-dir", str(tmp_path / "captures")]
        exit_code = main(["snap", "target", *options, *destination, *port])
        output = capsys.readouterr()
        return exit_code, output.out, output.err

    return run_snap


def _image_size(path: str) -> tuple[int, int]:
    header = Path(path).read_bytes()[16:24]
    return int.from_bytes(header[:4], "big"), int.from_bytes(header[4:], "big")


@pytest.mark.parametrize(
    "selector", ["#hidden", "#child", "#none", "#collapsed", "#flat", "#thin", ".gone"]
)
def test_a_selector_without_a_visible_match_writes_no_file(
    snap: Any, tmp_path: Path, selector: str
) -> None:
    exit_code, output, error = snap("--image", "--selector", selector, "--padding", "8")
    assert (exit_code, output) == (1, "")
    assert error == f"error: no visible element matches selector '{selector}' in the top frame\n"
    assert not (tmp_path / "captures").exists()


@pytest.mark.parametrize("name", ["Hidden", "Child", "None"])
def test_a_role_without_a_visible_match_writes_no_file(
    snap: Any, tmp_path: Path, name: str
) -> None:
    exit_code, output, error = snap("--image", "--role", "button", "--name", name)
    assert (exit_code, output) == (1, "")
    assert error == f'error: no visible element matches button "{name}" in the top frame\n'
    assert not (tmp_path / "captures").exists()


@pytest.mark.parametrize("selector", ["#shown", "#restored", "#clear", "#below", ".pair", ".mixed"])
def test_the_image_covers_only_the_visible_matches(snap: Any, selector: str) -> None:
    exit_code, output, _ = snap("--image", "--selector", selector)
    assert exit_code == 0
    assert _image_size(output.splitlines()[0]) == BUTTON_SIZE


def test_a_visible_target_does_not_hide_the_error_of_another_target(
    snap: Any, tmp_path: Path
) -> None:
    exit_code, _, error = snap("--image", "--selector", "#shown", "--selector", "#hidden")
    assert exit_code == 1
    assert "'#hidden'" in error
    assert not (tmp_path / "captures").exists()


def test_snap_without_an_image_still_reads_the_whole_page(snap: Any) -> None:
    exit_code, output, _ = snap("--stdout")
    assert exit_code == 0
    for name in ("Shown", "Clear", "Below"):
        assert f'- button "{name}"' in output
    assert "Hidden" not in output


def test_the_tree_leaves_out_a_visible_element_of_a_hidden_parent(snap: Any) -> None:
    exit_code, output, _ = snap("--stdout")
    assert exit_code == 0
    assert "Restored" not in output
    assert snap("--image", "--selector", "#restored")[0] == 0
