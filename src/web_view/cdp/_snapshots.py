"""Screenshots, ARIA snapshots, HTML inspection.

`dual_snapshot` is the canonical capture: PNG (what the user sees) +
ARIA YAML (what Playwright can query against) under the same numeric
prefix. `next_index` keeps the sequence monotonic per destination
directory.
"""

from __future__ import annotations

import re
from contextlib import suppress
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError

from ._passwords import without_passwords
from ._shared import locator_by_role, same_origin, write_whole

CROSS_ORIGIN_NOTE = "- iframe (cross-origin, not captured)"
UNREADABLE_NOTE = "(could not be read, not captured)"
FRAME_TIMEOUT_MS = 5000


def screenshot(
    page: Any,
    destination: Path,
    *,
    full_page: bool = True,
    clip: dict[str, float] | None = None,
) -> Path:
    """Save a PNG screenshot of `page` to `destination`. Returns `destination`.

    `clip` (`x`, `y`, `width`, `height` in CSS pixels) limits the image to one
    region. With `full_page` the region is relative to the document, so it can
    lie outside the viewport; see `page_metrics` and `element_boxes`.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    options: dict[str, Any] = {"path": str(destination), "full_page": full_page}
    if clip is not None:
        options["clip"] = clip
    page.screenshot(**options)
    return destination


def aria_snapshot(
    page: Any,
    destination: Path | None = None,
    *,
    include_frames: bool = True,
) -> str:
    """Return Playwright's ARIA snapshot (YAML). Optionally write to `destination`.

    With `include_frames` (default), each `- iframe` leaf is expanded in place:
    same-origin frames have their own ARIA tree inlined under the node and
    labelled with the frame URL; cross-origin frames are annotated
    `- iframe (cross-origin, not captured)` so the omission is visible.
    `about:srcdoc` and `about:blank` frames count as their parent's origin. A
    frame that Playwright cannot read is marked
    `- iframe "<url>" (could not be read, not captured)` and the rest is kept.

    The tree holds the text of the fields, except passwords: a filled password
    field has the value `(hidden)`, and an empty one has no value. A password
    field is an `input` with the type `password`, or with `autocomplete` equal
    to `current-password` or `new-password`.
    """
    text = without_passwords(page, lambda: cast(str, page.aria_snapshot()))
    if include_frames:
        text = _inline_child_frames(page, text, getattr(page, "url", ""))
    if destination is not None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        write_whole(destination, text + "\n")
    return text


def _child_frames(root: Any) -> list[Any]:
    main_frame = getattr(root, "main_frame", None)
    source = main_frame if main_frame is not None else root
    return list(getattr(source, "child_frames", []) or [])


def _is_iframe_line(line: str) -> bool:
    stripped = line.strip()
    return (
        stripped == "- iframe"
        or stripped.startswith("- iframe ")
        or stripped.startswith("- iframe:")
    )


def _leading_spaces(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _indent_lines(text: str, spaces: int) -> list[str]:
    pad = " " * spaces
    return [f"{pad}{line}" if line.strip() else line for line in text.splitlines()]


def _origin_url(frame_url: str, parent_url: str) -> str:
    return parent_url if urlsplit(frame_url).scheme == "about" else frame_url


def _frame_snapshot(frame: Any, origin_url: str) -> str:
    document_body = frame.locator("body, frameset").first
    text = without_passwords(
        frame,
        lambda: cast(str, document_body.aria_snapshot(timeout=FRAME_TIMEOUT_MS)),
        timeout_ms=FRAME_TIMEOUT_MS,
    )
    return _inline_child_frames(frame, text, origin_url)


def _render_iframe(line: str, frame: Any, root_url: str) -> list[str]:
    pad = " " * _leading_spaces(line)
    frame_url = getattr(frame, "url", "")
    origin_url = _origin_url(frame_url, root_url)
    if not same_origin(root_url, origin_url):
        return [f"{pad}{CROSS_ORIGIN_NOTE}"]
    label = f'{pad}- iframe "{frame_url}"'
    try:
        child_text = _frame_snapshot(frame, origin_url)
    except PlaywrightError:
        return [f"{label} {UNREADABLE_NOTE}"]
    nested = _indent_lines(child_text, _leading_spaces(line) + 2)
    return [f"{label}:", *nested] if child_text.strip() else [f"{label}:"]


def _inline_child_frames(root: Any, text: str, root_url: str) -> str:
    frames = _child_frames(root)
    if not frames:
        return text
    frame_iterator = iter(frames)
    output: list[str] = []
    for line in text.splitlines():
        if not _is_iframe_line(line):
            output.append(line)
            continue
        frame = next(frame_iterator, None)
        if frame is None:
            output.append(line)
            continue
        output.extend(_render_iframe(line, frame, root_url))
    return "\n".join(output)


def next_index(destination_dir: Path) -> int:
    """Return the next numeric prefix to use for files in `destination_dir`."""
    destination_dir.mkdir(parents=True, exist_ok=True)
    used: list[int] = []
    for entry in destination_dir.iterdir():
        match = re.match(r"^(\d+)-", entry.name)
        if match:
            used.append(int(match.group(1)))
    return (max(used) + 1) if used else 1


def dual_snapshot(
    page: Any,
    slug: str,
    *,
    dest_dir: Path,
    index: int | None = None,
    include_frames: bool = True,
    clip: dict[str, float] | None = None,
) -> tuple[Path, Path]:
    """Canonical snapshot: save NN-<slug>.png + NN-<slug>.aria.yaml.

    The PNG captures what the user sees; the ARIA YAML captures the role/name
    tree Playwright queries against — together they form a reproducible record
    of "where we were", suitable for human review, selector authoring, and
    regression diffing.

    Returns (png_path, aria_path). `index` auto-assigned if None. `clip`
    limits the PNG to one document region (see `screenshot`); the ARIA YAML
    always covers the whole page. When one of the two files cannot be written,
    neither is left.
    """
    safe_slug = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
    if not safe_slug:
        raise ValueError("slug must contain at least one alphanumeric char")
    resolved_index = next_index(dest_dir) if index is None else index
    png_path = dest_dir / f"{resolved_index:02d}-{safe_slug}.png"
    aria_path = dest_dir / f"{resolved_index:02d}-{safe_slug}.aria.yaml"
    is_new = not png_path.exists()
    try:
        screenshot(page, png_path, clip=clip)
        aria_snapshot(page, aria_path, include_frames=include_frames)
    except OSError:
        if is_new:
            with suppress(OSError):
                png_path.unlink()
        raise
    return png_path, aria_path


def get_html(page: Any, *, locator: Any = None) -> str:
    """Return full-page HTML, or the outer HTML of a specific locator."""
    if locator is None:
        return cast(str, page.content())
    return cast(str, locator.evaluate("element => element.outerHTML"))


def inspect_element(
    page: Any,
    role: str,
    name: str,
    *,
    exact: bool = True,
) -> dict[str, Any]:
    """Return a structured snapshot of a single element: html, attrs, bbox."""
    locator = locator_by_role(page, role, name, exact=exact)
    locator.wait_for(state="attached", timeout=5000)
    return {
        "outer_html": locator.evaluate("e => e.outerHTML"),
        "tag": locator.evaluate("e => e.tagName.toLowerCase()"),
        "id": locator.evaluate("e => e.id || null"),
        "classes": locator.evaluate("e => Array.from(e.classList)"),
        "attrs": locator.evaluate(
            "e => Object.fromEntries(Array.from(e.attributes).map(a => [a.name, a.value]))"
        ),
        "bounding_box": locator.bounding_box(),
        "is_visible": locator.is_visible(),
        "is_enabled": locator.is_enabled(),
    }
