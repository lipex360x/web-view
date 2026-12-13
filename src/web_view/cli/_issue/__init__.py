"""`web-view issue`: what an agent needs to open an issue about `web-view`.

`guide` prints the instructions, `facts` the versions, and `check` judges the
form of a body. The sections of an issue are defined once, in `_sections.py`.
No verb opens the issue: the guide gives the `gh` command for that.
"""

from __future__ import annotations

import argparse

from . import _check, _facts, _guide

EPILOG = """\
Examples:
  web-view issue guide                          # read this first
  web-view issue guide --skeleton defect > body.md
  web-view issue facts --port 9333
  web-view issue check body.md --type defect

The issues are in https://github.com/lipex360x/web-view. No verb opens, edits
or searches issues: the guide gives the `gh` commands for that.
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "issue",
        help="prepare an issue about web-view (guide, facts, check)",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    verb_parsers = parser.add_subparsers(dest="verb", required=True, metavar="<verb>")
    _guide.register(verb_parsers)
    _facts.register(verb_parsers)
    _check.register(verb_parsers)
