"""`web-view download` — fetch a URL through the browser and save it to disk."""

from __future__ import annotations

import argparse
import sys

from .. import cdp
from ..cdp._files import is_success
from ._paths import resolve_path, using_path
from ._shared import resolve_single_port

_UNUSABLE = "cannot write --out"


def handle(arguments: argparse.Namespace) -> int:
    target_port = resolve_single_port(arguments.port)
    if target_port is None:
        return 1
    destination = resolve_path(_UNUSABLE, arguments.output_path)
    with cdp.connect(port=target_port) as (_, context), using_path(_UNUSABLE, destination):
        result = cdp.download_resource(context, arguments.source_url, destination)
    print(f"status: {result['status']}")
    print(f"bytes: {result['bytes']}")
    if not is_success(result["status"]):
        print(f"error: download failed with HTTP status {result['status']}", file=sys.stderr)
        return 1
    return 0


EPILOG = """\
Examples:
  web-view download --url "https://host/path/clip.mp4" --out /tmp/clip.mp4
  web-view download --url "https://host/report.pdf" --out ./report.pdf

The request goes through the browser context, so the logged-in session's
cookies are reused and a resource behind a login is reachable. The HTTP
status and saved byte count are printed to stdout. A file that exists is
replaced.

A status that is not from 200 to 299 writes nothing: a file that exists keeps
its content, and no file or directory is created. It prints the status and
`bytes: 0` to stdout, an error to stderr, and exits 1.

A file that cannot be written prints one line, leaves no part of the file, and
exits 1:
  error: cannot write --out '<path>': <reason>
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "download",
        help="fetch a URL through the browser (reusing cookies) and save it",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--url",
        dest="source_url",
        required=True,
        help="URL of the resource to download",
    )
    parser.add_argument(
        "--out",
        dest="output_path",
        required=True,
        help="path to save the downloaded resource; a file that exists is replaced",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="CDP port (optional when exactly one CDP Chrome is running)",
    )
    parser.set_defaults(func=handle)
