"""One line on stderr for an error of the browser library.

A traceback is for a defect of web-view. A mistake of use, or a refusal of the
browser, is an answer to the person who typed the command.
"""

from __future__ import annotations

import argparse
import re
import sys

from playwright.sync_api import Error as PlaywrightError

_MAX_MESSAGE = 300
_METHOD = re.compile(r"\A[A-Z]\w*\.\w+: ")
_MATCHES = re.compile(r"strict mode violation: .* resolved to (\d+) elements:")
_PAGE_WENT_AWAY = "Execution context was destroyed"


def first_line(message: str) -> str:
    """Return the first line of `message`, with at most 300 characters."""
    return next(iter(message.splitlines()), "")[:_MAX_MESSAGE]


def print_browser_error(
    error: PlaywrightError, arguments: argparse.Namespace, *, words: str = ""
) -> None:
    """Print the first line of `error` without the method of the library that raised it.

    `words` are the words of the command, as in `console capture failed: `.
    The message can hold text of the page, so the usage log keeps only the class.
    """
    arguments.logged_error = f"error: the browser refused the operation ({type(error).__name__})"
    print(f"error: {words}{first_line(_METHOD.sub('', str(error), count=1))}", file=sys.stderr)


def matched_elements(error: PlaywrightError) -> int | None:
    """Return how many elements the target matched, when that is why the action failed."""
    match = _MATCHES.search(next(iter(str(error).splitlines()), ""))
    return int(match[1]) if match else None


def page_went_away(error: PlaywrightError) -> bool:
    """Return True when a navigation ended the script before its result."""
    return _PAGE_WENT_AWAY in str(error)


def refuses_selector(error: PlaywrightError) -> bool:
    """Return True when the error is about the text of a selector."""
    return "selector" in first_line(str(error))
