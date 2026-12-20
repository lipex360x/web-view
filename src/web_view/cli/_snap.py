"""`web-view snap` — ARIA YAML snapshot with optional PNG of a tab."""

from __future__ import annotations

import argparse
import re
import sys
from typing import Any

from .. import cdp
from ._paths import resolve_path, using_path
from ._shared import resolve_single_port, resolve_target_tab
from ._snap_region import (
    CaptureError,
    Target,
    capture_targets,
    parse_padding,
    parse_region,
    resolve_clip,
)
from ._viewport import add_viewport_argument, apply_viewport

_DEFAULT_MAX_CHARS = 16000
_UNUSABLE = "cannot write to --destination-dir"


def _nonnegative(value: str) -> int:
    try:
        limit = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("max-chars must be a non-negative integer") from error
    if limit < 0:
        raise argparse.ArgumentTypeError("max-chars must be a non-negative integer")
    return limit


def _print_snapshot(snapshot: str, limit: int) -> None:
    if limit and len(snapshot) > limit:
        print(snapshot[:limit])
        print("# Snapshot truncated; use --max-chars 0 or capture to a file for the complete tree.")
        print("warning: snapshot truncated; output is incomplete", file=sys.stderr)
        return
    print(snapshot)


def _save_capture(
    page: Any, arguments: argparse.Namespace, safe_slug: str, targets: list[Target]
) -> int:
    destination_dir = resolve_path(_UNUSABLE, arguments.destination_dir)
    if not arguments.image:
        with using_path(_UNUSABLE, destination_dir):
            index = cdp.next_index(destination_dir)
            aria_path = destination_dir / f"{index:02d}-{safe_slug}.aria.yaml"
            cdp.aria_snapshot(page, aria_path, include_frames=arguments.include_frames)
        print(str(aria_path.resolve()))
        return 0
    try:
        clip = resolve_clip(page, arguments, targets)
    except CaptureError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    with using_path(_UNUSABLE, destination_dir):
        destination_dir.mkdir(parents=True, exist_ok=True)
        image_path, aria_path = cdp.dual_snapshot(
            page,
            safe_slug,
            dest_dir=destination_dir,
            include_frames=arguments.include_frames,
            clip=clip,
        )
    print(str(image_path.resolve()))
    print(str(aria_path.resolve()))
    return 0


def _validated_targets(arguments: argparse.Namespace) -> list[Target] | None:
    if arguments.max_chars is not None and not arguments.stdout:
        print("error: --max-chars requires --stdout", file=sys.stderr)
        return None
    try:
        return capture_targets(arguments)
    except CaptureError as error:
        print(f"error: {error}", file=sys.stderr)
        return None


def handle(arguments: argparse.Namespace) -> int:
    targets = _validated_targets(arguments)
    if targets is None:
        return 1
    target_port = resolve_single_port(arguments.port)
    if target_port is None:
        return 1
    safe_slug = re.sub(r"[^a-z0-9-]+", "-", arguments.slug.lower()).strip("-")
    if not safe_slug:
        print("slug must contain at least one alphanumeric char", file=sys.stderr)
        return 1
    with cdp.connect(port=target_port) as (_, context):
        page = (
            resolve_target_tab(context, arguments.tab)
            if arguments.tab is not None
            else cdp.find_page(context, url_contains=arguments.url_contains)
        )
        if page is None:
            print(
                f"no matching tab for {arguments.tab or arguments.url_contains!r}", file=sys.stderr
            )
            return 1
        apply_viewport(page, arguments.viewport)
        if arguments.stdout:
            snapshot = cdp.aria_snapshot(page, include_frames=arguments.include_frames)
            limit = arguments.max_chars if arguments.max_chars is not None else _DEFAULT_MAX_CHARS
            _print_snapshot(snapshot, limit)
            return 0
        return _save_capture(page, arguments, safe_slug, targets)


EPILOG = """\
Examples:
  web-view snap                              # single instance, auto-slug
  web-view snap homepage                     # YAML only, explicit slug
  web-view snap homepage --image             # YAML plus PNG
  web-view snap login --url-contains login   # pick tab by URL substring
  web-view snap login --tab unique:figma.com # require one matching tab
  web-view snap homepage --destination-dir ./captures
  web-view snap --no-frames                  # top frame only (skip iframes)
  web-view snap --port 9333                  # explicit port
  web-view snap panel --image --selector '#panel' --padding 16
  web-view snap notice --image --selector h2 --selector '[role=alert]'
  web-view snap save --image --role button --name Save
  web-view snap top --image --region height=50%
  web-view snap row --image --selector '#panel' --region x=0,width=100%
  web-view snap phone --image --viewport 360x740  # page 360 pixels wide

Limit of the tree:
  An element with `visibility: visible` inside a parent with
  `visibility: hidden` is on the screen and not in the tree;
  `snap --image` shows it.

Text of the fields:
  A snapshot holds the text of the fields, except passwords: a filled
  password field has the value `(hidden)`, and an empty one has no value. A
  password field is an `input` with the type `password`, or with
  `autocomplete` equal to `current-password` or `new-password`. No option
  shows the password. The PNG of --image is a picture of the page: it has
  the password when the page shows it. When the passwords of a page cannot
  be hidden, no tree is printed or saved, and the command exits 1:
    error: cannot hide the passwords of this page, so the snapshot is not shown

Iframe recursion:
  By default the ARIA YAML inlines the tree of every same-origin child
  frame under its `- iframe` node, labelled with the frame URL. Cross-origin
  frames are annotated `- iframe (cross-origin, not captured)`. Frames
  without a URL of their own (`srcdoc`, `about:blank`) count as same-origin.
  A same-origin frame that cannot be read within 5 seconds is marked
  `- iframe "<url>" (could not be read, not captured)` and the rest of the
  tree is kept. Pass `--no-frames` for the legacy top-frame-only snapshot.

Element and region capture (needs --image):
  --selector (CSS, repeatable) and --role + --name (exact, repeatable in
  pairs) limit the PNG to the box that covers every visible match in the
  top frame, plus --padding (N or horizontal,vertical pixels). Targets
  outside the viewport are captured without scrolling. A match counts as
  visible when its width and height are above 0 and its computed
  `visibility` is `visible`; `opacity: 0` still counts. A target with no
  visible match exits 1 without writing files. So does a selector that is not
  valid CSS, with the same error line as `web-view inspect`. Some roles, such
  as `alert`, take their name from an attribute such as `aria-label` and not
  from their text: use a selector for an element that has no such attribute.
  --region x=..,y=..,width=..,height=.. reads the viewport (window) size:
  values are CSS pixels or a percentage of the viewport width (x, width) or
  height (y, height), measured from the visible top-left corner. Omitted
  keys stay loose: they follow the targets, or reach the viewport edge
  when there are no targets. With targets, each key replaces only that
  edge. The clip is clamped to the document. The ARIA YAML always covers
  the whole page.

Page size:
  --viewport <width>x<height> lays the page out at that size in CSS pixels
  for this command only, in every output mode. The browser window does not
  change. The PNG has 1 image pixel for each CSS pixel, and --region reads
  the new size.

Port selection (same rule as `web-view stop` / `web-view navigate`):
  `--port` is optional when exactly one CDP Chrome is running. With none,
  the command prints how to start one. With two or more, it prints the
  candidate ports. In both cases it exits with a non-zero status. An
  instance that `web-view list` shows with port 0 does not count.

Output:
  Default: write NN-<slug>.aria.yaml and print its absolute path.
  --stdout: print the YAML directly, without creating files. Output is limited
  to 16000 characters by default; truncation is marked. Use --max-chars 0
  for the full tree, or omit --stdout to save it to a file. Truncated output
  is incomplete and may not be valid YAML. Slug and --destination-dir apply
  only to saved captures; --stdout cannot be combined with --image.
  With --image: write both NN-<slug>.png and NN-<slug>.aria.yaml,
  printing the PNG path first, then the YAML path. NN is the next free
  integer in the destination directory across both capture types.
  A directory that cannot be made or written prints one line and exits 1, and
  no capture is left:
    error: cannot write to --destination-dir '<path>': <reason>

    web-view snap --image | head -1 | xargs open

"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "snap",
        help="ARIA YAML snapshot with optional PNG of a tab",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "slug",
        nargs="?",
        default="snap",
        help="snapshot name (kebab-case); defaults to 'snap'",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="CDP port (optional when exactly one CDP Chrome is running)",
    )
    tab_selection = parser.add_mutually_exclusive_group()
    tab_selection.add_argument(
        "--url-contains",
        default="",
        help="substring to pick the tab (defaults to the first tab)",
    )
    tab_selection.add_argument(
        "--tab",
        default=None,
        help="target tab by index, URL substring, or unique:URL-substring",
    )
    parser.add_argument(
        "--destination-dir",
        default="./captures",
        help="where to save numbered ARIA YAML and optional PNG files",
    )
    parser.add_argument(
        "--no-frames",
        dest="include_frames",
        action="store_false",
        help="capture the top frame only (do not recurse into same-origin iframes)",
    )
    output_mode = parser.add_mutually_exclusive_group()
    output_mode.add_argument(
        "--image",
        action="store_true",
        help="also save a PNG screenshot of the full page or of a target/region",
    )
    output_mode.add_argument(
        "--stdout", action="store_true", help="print bounded YAML directly without creating files"
    )
    parser.add_argument(
        "--selector",
        action="append",
        help="CSS selector to capture with --image (repeatable; all matches are covered)",
    )
    parser.add_argument(
        "--role",
        action="append",
        help="ARIA role to capture with --image (repeatable; pairs with --name)",
    )
    parser.add_argument(
        "--name",
        action="append",
        help="exact accessible name for the --role at the same position",
    )
    parser.add_argument(
        "--padding",
        type=parse_padding,
        default=None,
        help="pixels around the targets: N or horizontal,vertical",
    )
    parser.add_argument(
        "--region",
        type=parse_region,
        default=None,
        help="viewport-relative clip: x=,y=,width=,height= in px or %% (omitted keys stay loose)",
    )
    parser.add_argument(
        "--max-chars",
        type=_nonnegative,
        default=None,
        help="stdout character limit (default 16000; 0 means unlimited)",
    )
    add_viewport_argument(parser)
    parser.set_defaults(func=handle, include_frames=True)
