from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from web_view import cdp
from web_view.cli import main

from .conftest import FakeInstance, make_fake_page

METRICS = {
    "viewport_width": 1280,
    "viewport_height": 800,
    "scroll_x": 0,
    "scroll_y": 0,
    "document_width": 1280,
    "document_height": 2000,
}

PANEL = {"x": 100, "y": 208, "width": 320, "height": 150}


def prepare(
    fake_cdp: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    boxes: dict[Any, list[dict[str, float]]],
    metrics: dict[str, float] | None = None,
) -> list[Any]:
    fake_cdp["instances"] = [FakeInstance(pid=111, port=9222)]
    fake_cdp["pages"] = [make_fake_page(page_url="https://example.test")]
    requested: list[Any] = []

    def fake_element_boxes(root: Any, target: Any) -> list[dict[str, float]]:
        requested.append(target)
        return boxes.get(target, [])

    monkeypatch.setattr(cdp, "element_boxes", fake_element_boxes, raising=False)
    monkeypatch.setattr(cdp, "page_metrics", lambda page: dict(metrics or METRICS), raising=False)
    return requested


def snap(tmp_path: Path, *extra: str) -> int:
    return main(["snap", "region", "--destination-dir", str(tmp_path), *extra])


def captured_clip(fake_cdp: dict[str, Any]) -> Any:
    return fake_cdp["dual_snapshot_calls"][-1].get("clip")


def test_selector_clip_covers_element_plus_padding(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prepare(fake_cdp, monkeypatch, {"#panel": [PANEL]})
    assert snap(tmp_path, "--image", "--selector", "#panel", "--padding", "16") == 0
    assert captured_clip(fake_cdp) == {"x": 84, "y": 192, "width": 352, "height": 182}


def test_several_targets_produce_their_union(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    heading = {"x": 100, "y": 224, "width": 300, "height": 30}
    alert = {"x": 120, "y": 270, "width": 280, "height": 20}
    prepare(fake_cdp, monkeypatch, {"h2": [heading], "[role=alert]": [alert]})
    assert snap(tmp_path, "--image", "--selector", "h2", "--selector", "[role=alert]") == 0
    assert captured_clip(fake_cdp) == {"x": 100, "y": 224, "width": 300, "height": 66}


def test_all_matches_of_one_selector_are_covered(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    first = {"x": 10, "y": 10, "width": 50, "height": 20}
    second = {"x": 40, "y": 50, "width": 60, "height": 20}
    prepare(fake_cdp, monkeypatch, {"li": [first, second]})
    assert snap(tmp_path, "--image", "--selector", "li") == 0
    assert captured_clip(fake_cdp) == {"x": 10, "y": 10, "width": 90, "height": 60}


def test_target_below_the_fold_needs_no_scrolling(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    footer_box = {"x": 0, "y": 1500, "width": 1280, "height": 300}
    prepare(fake_cdp, monkeypatch, {"footer": [footer_box]})
    assert snap(tmp_path, "--image", "--selector", "footer") == 0
    assert captured_clip(fake_cdp) == footer_box
    assert fake_cdp["scroll_into_view_calls"] == []


def test_image_without_target_keeps_unclipped_capture(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prepare(fake_cdp, monkeypatch, {})
    assert snap(tmp_path, "--image") == 0
    assert captured_clip(fake_cdp) is None


def test_role_and_name_pairs_are_targets(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    requested = prepare(fake_cdp, monkeypatch, {("alert", "Heads up"): [PANEL]})
    assert snap(tmp_path, "--image", "--role", "alert", "--name", "Heads up") == 0
    assert requested == [("alert", "Heads up")]
    assert captured_clip(fake_cdp) == PANEL


def test_missing_target_gives_concise_error(
    fake_cdp: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    prepare(fake_cdp, monkeypatch, {})
    assert snap(tmp_path, "--image", "--selector", "#missing") == 1
    error = capsys.readouterr().err
    assert "no visible element" in error and "#missing" in error
    assert "Traceback" not in error
    assert fake_cdp["dual_snapshot_calls"] == []


def test_missing_role_target_names_role_and_name(
    fake_cdp: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    prepare(fake_cdp, monkeypatch, {})
    assert snap(tmp_path, "--image", "--role", "button", "--name", "Save") == 1
    assert 'button "Save"' in capsys.readouterr().err


def test_region_height_percentage_takes_top_half_of_window(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prepare(fake_cdp, monkeypatch, {})
    assert snap(tmp_path, "--image", "--region", "height=50%") == 0
    assert captured_clip(fake_cdp) == {"x": 0, "y": 0, "width": 1280, "height": 400}


def test_region_is_relative_to_the_visible_window(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prepare(fake_cdp, monkeypatch, {}, metrics={**METRICS, "scroll_y": 300})
    assert snap(tmp_path, "--image", "--region", "y=120,height=400") == 0
    assert captured_clip(fake_cdp) == {"x": 0, "y": 420, "width": 1280, "height": 400}


def test_region_without_size_extends_to_viewport_edge(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prepare(fake_cdp, monkeypatch, {})
    assert snap(tmp_path, "--image", "--region", "x=25%,y=200") == 0
    assert captured_clip(fake_cdp) == {"x": 320, "y": 200, "width": 960, "height": 600}


def test_region_overrides_one_axis_of_targets(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prepare(fake_cdp, monkeypatch, {"#panel": [PANEL]})
    arguments = ("--image", "--selector", "#panel", "--region", "x=0,width=100%")
    assert snap(tmp_path, *arguments) == 0
    assert captured_clip(fake_cdp) == {"x": 0, "y": 208, "width": 1280, "height": 150}


def test_region_start_alone_keeps_target_far_edge(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prepare(fake_cdp, monkeypatch, {"#panel": [PANEL]})
    assert snap(tmp_path, "--image", "--selector", "#panel", "--region", "x=0") == 0
    assert captured_clip(fake_cdp) == {"x": 0, "y": 208, "width": 420, "height": 150}


def test_padding_accepts_horizontal_and_vertical_values(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prepare(fake_cdp, monkeypatch, {"#panel": [PANEL]})
    assert snap(tmp_path, "--image", "--selector", "#panel", "--padding", "8,24") == 0
    assert captured_clip(fake_cdp) == {"x": 92, "y": 184, "width": 336, "height": 198}


def test_clip_is_clamped_to_the_document(
    fake_cdp: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    corner = {"x": 4, "y": 1990, "width": 1270, "height": 10}
    prepare(fake_cdp, monkeypatch, {"#corner": [corner]})
    assert snap(tmp_path, "--image", "--selector", "#corner", "--padding", "16") == 0
    assert captured_clip(fake_cdp) == {"x": 0, "y": 1974, "width": 1280, "height": 26}


def test_empty_region_is_rejected(
    fake_cdp: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    prepare(fake_cdp, monkeypatch, {})
    assert snap(tmp_path, "--image", "--region", "x=100%") == 1
    assert "empty" in capsys.readouterr().err
    assert fake_cdp["dual_snapshot_calls"] == []


@pytest.mark.parametrize(
    "region",
    ["depth=3", "height=abc", "height=-5", "height", "x=1,x=2", ""],
)
def test_invalid_region_is_rejected(region: str, tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        snap(tmp_path, "--image", "--region", region)


@pytest.mark.parametrize("padding", ["-1", "a", "1,2,3"])
def test_invalid_padding_is_rejected(padding: str, tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        snap(tmp_path, "--image", "--selector", "#panel", "--padding", padding)


@pytest.mark.parametrize(
    "flags",
    [("--selector", "#panel"), ("--region", "height=50%"), ("--role", "alert", "--name", "x")],
)
def test_crop_flags_require_image(
    flags: tuple[str, ...], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert snap(tmp_path, *flags) == 1
    assert "require --image" in capsys.readouterr().err


def test_padding_requires_targets(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert snap(tmp_path, "--image", "--padding", "8") == 1
    assert "--padding requires" in capsys.readouterr().err


def test_each_role_needs_a_name(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert snap(tmp_path, "--image", "--role", "alert") == 1
    assert "--role" in capsys.readouterr().err


def test_help_documents_region_capture(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["snap", "--help"])
    output = capsys.readouterr().out
    for flag in ("--selector", "--role", "--name", "--padding", "--region"):
        assert flag in output
    assert "viewport" in output


class RecordingLocator:
    def __init__(self, boxes: list[dict[str, float]]) -> None:
        self.boxes = boxes
        self.scripts: list[str] = []

    def evaluate_all(self, script: str) -> list[dict[str, float]]:
        self.scripts.append(script)
        return self.boxes


def test_page_metrics_reads_viewport_scroll_and_document() -> None:
    scripts: list[str] = []

    def evaluate(script: str) -> dict[str, float]:
        scripts.append(script)
        return dict(METRICS)

    assert cdp.page_metrics(SimpleNamespace(evaluate=evaluate)) == METRICS
    assert "innerWidth" in scripts[0] and "scrollY" in scripts[0]


def test_element_boxes_skips_elements_without_size() -> None:
    hidden = {"x": 0, "y": 0, "width": 0, "height": 0}
    locator = RecordingLocator([PANEL, hidden])
    root = SimpleNamespace(locator=lambda selector: locator)
    assert cdp.element_boxes(root, "#panel") == [PANEL]
    assert "getBoundingClientRect" in locator.scripts[0]


def test_element_boxes_resolves_role_and_name_exactly() -> None:
    calls: list[tuple[str, Any, bool]] = []
    locator = RecordingLocator([PANEL])

    def get_by_role(role: str, name: Any = None, exact: bool = False) -> RecordingLocator:
        calls.append((role, name, exact))
        return locator

    root = SimpleNamespace(get_by_role=get_by_role)
    assert cdp.element_boxes(root, ("alert", "Heads up")) == [PANEL]
    assert calls == [("alert", "Heads up", True)]


def test_screenshot_passes_clip_only_when_given(tmp_path: Path) -> None:
    calls: list[dict[str, Any]] = []
    page = SimpleNamespace(screenshot=lambda **options: calls.append(options))
    cdp.screenshot(page, tmp_path / "full.png")
    cdp.screenshot(page, tmp_path / "part.png", clip=PANEL)
    assert "clip" not in calls[0]
    assert calls[1]["clip"] == PANEL and calls[1]["full_page"] is True


def test_dual_snapshot_forwards_clip(tmp_path: Path) -> None:
    calls: list[dict[str, Any]] = []
    page = SimpleNamespace(
        screenshot=lambda **options: calls.append(options),
        aria_snapshot=lambda: "- button",
        child_frames=[],
    )
    cdp.dual_snapshot(page, "panel", dest_dir=tmp_path, clip=PANEL)
    assert calls[0]["clip"] == PANEL
