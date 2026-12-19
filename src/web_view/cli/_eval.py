"""`web-view eval` — run a JS expression in a tab/frame and print the result as JSON."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import cast

from playwright.sync_api import Error as PlaywrightError

from ..cdp._evaluate import ScriptError, evaluate_data
from ._errors import first_line, page_went_away
from ._paths import PathError
from ._shared import (
    connected_tab,
    print_no_frame_found,
    resolve_target_frame,
)
from ._viewport import add_viewport_argument

_SCRIPT_FAILED = "error: the script failed"
_UNUSABLE = "cannot read --js-file"


def _read_script(typed: str) -> str:
    try:
        return Path(typed).expanduser().read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        path = Path(typed).expanduser().resolve()
        raise PathError(_UNUSABLE, path, "the file is not UTF-8 text") from error
    except (OSError, RuntimeError) as error:
        raise PathError(_UNUSABLE, typed, error) from error


def _resolve_expression(arguments: argparse.Namespace) -> str:
    if arguments.javascript_file is not None:
        return _read_script(arguments.javascript_file)
    if arguments.javascript_expression == "-":
        return sys.stdin.read()
    return cast(str, arguments.javascript_expression)


def _print_script_failure(message: str) -> None:
    print(f"{_SCRIPT_FAILED}: {first_line(message)}", file=sys.stderr)


def _failure_without_message(error: ScriptError) -> str:
    return _SCRIPT_FAILED + (f" ({error.error_type})" if error.error_type else "")


def handle(arguments: argparse.Namespace) -> int:
    expression = _resolve_expression(arguments)
    arguments.script = expression
    try:
        argument = json.loads(arguments.argument) if arguments.argument is not None else None
    except json.JSONDecodeError as error:
        print(f"error: invalid --argument JSON: {error}", file=sys.stderr)
        return 1
    with connected_tab(arguments.port, arguments.tab, viewport=arguments.viewport) as page:
        if page is None:
            return 1
        root = resolve_target_frame(page, arguments.frame)
        if root is None:
            print_no_frame_found(arguments.frame)
            return 1
        try:
            rendered = json.dumps(evaluate_data(root, expression, argument), allow_nan=False)
        except ScriptError as error:
            arguments.logged_error = _failure_without_message(error)
            _print_script_failure(str(error))
            return 1
        except PlaywrightError as error:
            if not page_went_away(error):
                raise
            print(
                "error: the page went to another address before the script ended", file=sys.stderr
            )
            return 1
        except (TypeError, ValueError):
            print("error: eval result is not JSON-serialisable", file=sys.stderr)
            return 1
    print(rendered)
    return 0


EPILOG = """\
Examples:
  web-view eval --js "document.title"
  web-view eval --js "[...document.querySelectorAll('video')].map(v => v.currentSrc)"
  web-view eval --js-file ./find-media.js --frame index_lms
  web-view eval --js-file ./inspect.js --argument '{"selector":"button"}'
  web-view eval --js innerWidth --viewport 360x740
  echo "document.title" | web-view eval --js -
  cat ./find-media.js | web-view eval --js - --frame index_lms

The expression comes from exactly one source: `--js "<expr>"` inline,
`--js -` to read it from stdin, or `--js-file <path>` to read it from a
file (`--js` and `--js-file` are mutually exclusive). Multi-line scripts
are easier to keep in a file or pipe in than to quote inline. A file that
cannot be read, or that is not UTF-8 text, prints one line and exits 1:
  error: cannot read --js-file '<path>': <reason>
Use `--argument` to pass a JSON value to a function expression. A tab selector
of `unique:<substring>` requires exactly one URL match.

The result is printed to stdout as JSON. A result that is not plain JSON data
prints an error to stderr, nothing to stdout, and exits 1: a DOM node, NaN,
Infinity, -Infinity or a Date, also inside an object or an array. Return plain
values from a node, such as its textContent. `undefined` prints null. The
content of some objects is lost without an error: a `Map` or a `Set` prints `{}`.
Convert it first, for example with `Array.from(value)`.

A script that throws, does not parse, or returns a rejected promise prints one
line to stderr, nothing to stdout, and exits 1:
  error: the script failed: <first line of the message, at most 300 characters>
To read the stack, catch the error in the script and return `error.stack`.
A page that loads again or goes away before the script ends gives, in the same way:
  error: the page went to another address before the script ended
The usage log, when it is on, keeps only the type of the error
of a script, not the message.

`--frame` targets a frame (index, URL substring, or 'auto'; default 'auto',
the top frame).
`--viewport` sets the page size for this command only.
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "eval",
        help="run a JS expression in a tab/frame and print the result as JSON",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--js",
        dest="javascript_expression",
        help="JavaScript expression to evaluate; pass '-' to read it from stdin",
    )
    source.add_argument(
        "--js-file",
        dest="javascript_file",
        help="read the JavaScript expression from a file (mutually exclusive with --js)",
    )
    parser.add_argument(
        "--argument",
        default=None,
        help="JSON argument passed to a JavaScript function expression",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="CDP port (optional when exactly one CDP Chrome is running)",
    )
    parser.add_argument(
        "--tab",
        default=None,
        help="target tab: index (0-based, negatives allowed), URL substring, or unique:<substring>",
    )
    parser.add_argument(
        "--frame",
        default="auto",
        help="target frame: index (0 is the top frame), URL substring, or 'auto' (default)",
    )
    add_viewport_argument(parser)
    parser.set_defaults(func=handle)
