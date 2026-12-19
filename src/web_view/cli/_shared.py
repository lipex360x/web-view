"""Helpers shared by multiple `web-view` subcommands."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from .. import cdp
from ._viewport import Viewport, apply_viewport


def _parse_tab_index(selector: str) -> int | None:
    candidate = selector[1:] if selector.startswith("-") else selector
    if candidate.isdigit():
        return int(selector)
    return None


def resolve_target_tab(context: Any, selector: str | None) -> Any:
    """Pick the tab a tab-bound command should target.

    Selector forms (matching `web-view navigate --tab`):
      - `None` (default)   → first tab
      - integer string     → 0-based index (negatives count from the end)
      - `unique:<text>`    → require exactly one URL substring match
      - any other string   → URL substring; first match wins

    Returns `None` if the selector cannot be resolved against the open tabs.
    """
    if selector is None:
        page = cdp.find_page(context, url_contains="")
        if page is not None:
            return page
        return context.pages[0] if context.pages else None
    if selector.startswith("unique:"):
        if not selector[7:]:
            print("A unique tab selector requires a nonempty URL substring.", file=sys.stderr)
            return None
        matching = [
            (index, page) for index, page in enumerate(context.pages) if selector[7:] in page.url
        ]
        if len(matching) > 1:
            print(
                f"Ambiguous tab selector {selector!r}; matching indices: "
                + ", ".join(str(index) for index, _ in matching),
                file=sys.stderr,
            )
        return matching[0][1] if len(matching) == 1 else None
    index = _parse_tab_index(selector)
    if index is not None:
        if not context.pages:
            return None
        try:
            return context.pages[index]
        except IndexError:
            return None
    return cdp.find_page(context, url_contains=selector)


def _parse_frame_index(selector: str) -> int | None:
    candidate = selector[1:] if selector.startswith("-") else selector
    return int(selector) if candidate.isdigit() else None


def _auto_frame(page: Any, probe: Any) -> Any:
    frames = list(getattr(page, "frames", []))
    if not frames or probe is None:
        return page
    for root in [page, *frames]:
        if probe(root):
            return root
    return page


def resolve_target_frame(page: Any, selector: str | None, *, probe: Any = None) -> Any:
    """Pick the frame a frame-bound `do` verb should act on.

    Selector forms (mirroring `--tab`):
      - `None` / `"auto"`   → cheap-probe the page and every frame; first hit
        wins, falling back to the page when nothing matches.
      - integer string      → 0-based index into `page.frames` (0 is the top
        frame); negatives count from the end.
      - any other string    → URL substring; the first matching frame wins.

    Returns `None` when an explicit index or substring cannot be resolved, so
    the caller can print a structured error.
    """
    if selector is None or selector == "auto":
        return _auto_frame(page, probe)
    index = _parse_frame_index(selector)
    if index is not None:
        frames = list(getattr(page, "frames", []))
        try:
            return frames[index]
        except IndexError:
            return None
    for frame in getattr(page, "frames", []):
        if selector in frame.url:
            return frame
    return None


def print_no_frame_found(selector: str) -> None:
    print(
        f"No frame matched {selector!r}.\n"
        "Use an index (0-based, 0 is the top frame), a URL substring, or 'auto'.\n"
        "See the frame tree: web-view snap (iframes are inlined by default)",
        file=sys.stderr,
    )


def print_no_instance_on_port(port: int) -> None:
    print(
        f"No CDP Chrome instance on port {port}.\n"
        f"Start one with: web-view start --port {port}\n"
        "Check running instances: web-view list",
        file=sys.stderr,
    )


def print_no_instances() -> None:
    print(
        "No CDP Chrome instances running.\nStart one with: web-view start",
        file=sys.stderr,
    )


def print_ambiguous_instances(ports: list[int], *, full_command: str | None = None) -> None:
    """Ask for `--port`, with one line for each port that can be selected.

    With `full_command`, each line is that command, ready to copy.
    """
    prefix = f"{full_command} " if full_command else ""
    lines = [f"error: {len(ports)} CDP Chrome instances are running; add --port <port>:"]
    lines.extend(f"  {prefix}--port {port}" for port in sorted(ports))
    if not full_command:
        lines.append("web-view list shows what each one has open.")
    print("\n".join(lines), file=sys.stderr)


def print_no_tab_found(selector: str) -> None:
    if selector.startswith("unique:"):
        print(
            "Could not resolve the unique tab selector. See open tabs: web-view list",
            file=sys.stderr,
        )
        return
    print(
        f"No tab matched {selector!r}.\nSee open tabs: web-view list",
        file=sys.stderr,
    )


def resolve_single_port(
    explicit_port: int | None, *, full_command: str | None = None
) -> int | None:
    """Pick the port a port-bound command should target.

    If `explicit_port` is given, verify a CDP Chrome listens there and
    return it (or print a structured error and return None). With no
    explicit port: auto-resolve when exactly one instance can be selected;
    error out with guidance when zero or 2+ can. An instance listed with
    port 0 has an unknown port, so it cannot be selected and does not count.
    `full_command` goes before each port in the guidance for 2+.
    """
    if explicit_port is not None:
        instances = [
            instance for instance in cdp.list_cdp_instances() if instance.port == explicit_port
        ]
        if not instances:
            print_no_instance_on_port(explicit_port)
            return None
        return explicit_port

    ports = [instance.port for instance in cdp.list_cdp_instances() if instance.port > 0]
    if not ports:
        print_no_instances()
        return None
    if len(ports) > 1:
        print_ambiguous_instances(ports, full_command=full_command)
        return None
    return ports[0]


@contextmanager
def connected_tab(
    port: int | None, selector: str | None, *, viewport: Viewport | None = None
) -> Iterator[Any]:
    """Connect to a selected tab, yielding None after structured resolution errors.

    `viewport` sets the page size until the connection closes.
    """
    target_port = resolve_single_port(port)
    if target_port is None:
        yield None
        return
    with cdp.connect(port=target_port) as (_, context):
        page = resolve_target_tab(context, selector)
        if page is None:
            print_no_tab_found(selector or "")
        else:
            apply_viewport(page, viewport)
        yield page


def positive_timeout(value: str) -> float:
    """Parse a `--timeout` value in seconds that must be a positive, finite number."""
    try:
        timeout = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("timeout must be a positive number") from error
    if not 0 < timeout < float("inf"):
        raise argparse.ArgumentTypeError("timeout must be a positive number")
    return timeout
