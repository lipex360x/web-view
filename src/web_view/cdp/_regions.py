"""Viewport metrics and element boxes for clipped screenshots.

Both helpers return coordinates in CSS pixels relative to the top-left of the
document, which is the space `page.screenshot(full_page=True, clip=...)`
expects. Elements outside the viewport are measured without scrolling.
"""

from __future__ import annotations

from typing import Any, cast

from ._shared import locator_by_role

_METRICS_SCRIPT = """() => ({
  viewport_width: window.innerWidth,
  viewport_height: window.innerHeight,
  scroll_x: window.scrollX,
  scroll_y: window.scrollY,
  document_width: document.documentElement.scrollWidth,
  document_height: document.documentElement.scrollHeight,
})"""

_BOXES_SCRIPT = """elements => elements
  .filter(element => getComputedStyle(element).visibility === "visible")
  .map(element => {
    const rectangle = element.getBoundingClientRect();
    return {
      x: rectangle.left + window.scrollX,
      y: rectangle.top + window.scrollY,
      width: rectangle.width,
      height: rectangle.height,
    };
  })"""


def page_metrics(page: Any) -> dict[str, float]:
    """Return viewport size, scroll offset and document size of `page`.

    Keys: `viewport_width`, `viewport_height`, `scroll_x`, `scroll_y`,
    `document_width`, `document_height`.
    """
    return cast(dict[str, float], page.evaluate(_METRICS_SCRIPT))


def element_boxes(root: Any, target: tuple[str, str] | str) -> list[dict[str, float]]:
    """Return document-relative boxes of every visible element matching `target`.

    `target` is a CSS selector or an exact `(role, name)` pair. An element is
    visible when its width and height are above 0 and its computed `visibility`
    is `visible`; `opacity` and the position in the page do not count. The
    others are skipped, so an empty list means no visible match.
    """
    if isinstance(target, str):
        locator = root.locator(target)
    else:
        role, name = target
        locator = locator_by_role(root, role, name, exact=True)
    boxes = cast(list[dict[str, float]], locator.evaluate_all(_BOXES_SCRIPT))
    return [box for box in boxes if box["width"] > 0 and box["height"] > 0]
