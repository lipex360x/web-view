"""Clip computation for `web-view snap --image` targets, padding and regions.

Targets (`--selector`, `--role` + `--name`) give a document box; `--padding`
grows it; each `--region` key replaces one edge with a position measured
against the visible window. Keys left out stay loose: they follow the targets,
or the viewport edge when there are no targets.
"""

from __future__ import annotations

import argparse
import re
from typing import Any

from playwright.sync_api import Error as PlaywrightError

from .. import cdp
from ._errors import refuses_selector

Box = dict[str, float]
Target = tuple[str, str] | str

REGION_KEYS = ("x", "y", "width", "height")
_LENGTH = re.compile(r"^\d+(?:\.\d+)?%?$")
_AXES = (
    ("x", "width", "viewport_width", "scroll_x", "document_width"),
    ("y", "height", "viewport_height", "scroll_y", "document_height"),
)

_SELECTOR_PROBLEM = """selector => {
    try { document.querySelector(selector); return ""; }
    catch (error) { return `Invalid CSS selector: ${error.message}`; }
}"""


class CaptureError(Exception):
    """A user-facing problem with the requested capture area."""


def parse_padding(value: str) -> tuple[float, float]:
    """Parse `N` or `horizontal,vertical` CSS pixels (argparse type)."""
    parts = [part.strip() for part in value.split(",")]
    if len(parts) > len(_AXES) or not all(_is_pixels(part) for part in parts):
        raise argparse.ArgumentTypeError(
            "padding must be N or horizontal,vertical non-negative pixels, e.g. 16 or 8,24"
        )
    return float(parts[0]), float(parts[-1])


def parse_region(value: str) -> dict[str, str]:
    """Parse `key=length` pairs; keys x, y, width, height (argparse type)."""
    region: dict[str, str] = {}
    for pair in value.split(","):
        key, separator, length = (part.strip() for part in pair.partition("="))
        if not separator or key not in REGION_KEYS or key in region or not _LENGTH.match(length):
            raise argparse.ArgumentTypeError(
                f"invalid region item {pair!r}: use x, y, width or height set to pixels "
                "or a viewport percentage, e.g. y=120,height=50%"
            )
        region[key] = length
    return region


def capture_targets(arguments: argparse.Namespace) -> list[Target]:
    """Validate crop flags and return the targets in command-line order."""
    roles = arguments.role or []
    names = arguments.name or []
    if len(roles) != len(names):
        raise CaptureError("each --role needs a matching --name")
    targets: list[Target] = [*(arguments.selector or []), *zip(roles, names, strict=True)]
    wants_crop = bool(targets) or arguments.region is not None or arguments.padding is not None
    if wants_crop and not arguments.image:
        raise CaptureError("--selector, --role/--name, --region and --padding require --image")
    if arguments.padding is not None and not targets:
        raise CaptureError("--padding requires --selector or --role/--name")
    return targets


def resolve_clip(page: Any, arguments: argparse.Namespace, targets: list[Target]) -> Box | None:
    """Return the document clip for the capture, or None for an unclipped image."""
    if not targets and arguments.region is None:
        return None
    boxes: list[Box] = []
    for target in targets:
        found = _target_boxes(page, target)
        if not found:
            raise CaptureError(
                f"no visible element matches {describe_target(target)} in the top frame"
            )
        boxes.extend(found)
    padding = arguments.padding or (0.0, 0.0)
    return build_clip(cdp.page_metrics(page), arguments.region or {}, boxes, padding)


def _target_boxes(page: Any, target: Target) -> list[Box]:
    """Return the boxes of `target`, and refuse a bad selector as `inspect` does.

    The page checks the selector only after a failure, because Playwright also
    accepts selectors that are not CSS, such as `text=Save`.
    """
    try:
        return cdp.element_boxes(page, target)
    except PlaywrightError as error:
        if not isinstance(target, str) or not refuses_selector(error):
            raise
        problem = cdp.evaluate(page, _SELECTOR_PROBLEM, target)
        if not problem:
            raise
        raise CaptureError(problem) from error


def describe_target(target: Target) -> str:
    """Render a target the way error messages name it."""
    if isinstance(target, str):
        return f"selector {target!r}"
    role, name = target
    return f'{role} "{name}"'


def build_clip(
    metrics: dict[str, float],
    region: dict[str, str],
    boxes: list[Box],
    padding: tuple[float, float],
) -> Box:
    """Combine target boxes, padding and region keys into one clamped clip."""
    union = _union(boxes) if boxes else None
    spans = []
    for axis, axis_padding in zip(_AXES, padding, strict=True):
        start_key, size_key = axis[0], axis[1]
        target_span = None
        if union is not None:
            start = union[start_key] - axis_padding
            target_span = (start, union[start_key] + union[size_key] + axis_padding)
        spans.append(_axis_span(axis, region, metrics, target_span))
    (left, right), (top, bottom) = spans
    if right <= left or bottom <= top:
        raise CaptureError("capture area is empty; check --region against the viewport size")
    return {"x": left, "y": top, "width": right - left, "height": bottom - top}


def _is_pixels(value: str) -> bool:
    return bool(_LENGTH.match(value)) and not value.endswith("%")


def _length(raw: str, extent: float) -> float:
    if raw.endswith("%"):
        return float(raw[:-1]) * extent / 100
    return float(raw)


def _union(boxes: list[Box]) -> Box:
    left = min(box["x"] for box in boxes)
    top = min(box["y"] for box in boxes)
    right = max(box["x"] + box["width"] for box in boxes)
    bottom = max(box["y"] + box["height"] for box in boxes)
    return {"x": left, "y": top, "width": right - left, "height": bottom - top}


def _axis_span(
    axis: tuple[str, str, str, str, str],
    region: dict[str, str],
    metrics: dict[str, float],
    target_span: tuple[float, float] | None,
) -> tuple[float, float]:
    start_key, size_key, viewport_key, scroll_key, document_key = axis
    extent = metrics[viewport_key]
    origin = metrics[scroll_key]
    start, end = target_span if target_span is not None else (origin, origin + extent)
    if start_key in region:
        start = origin + _length(region[start_key], extent)
    if size_key in region:
        end = start + _length(region[size_key], extent)
    return max(start, 0.0), min(end, metrics[document_key])
