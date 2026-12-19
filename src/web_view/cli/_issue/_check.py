"""`web-view issue check`: judge the form of an issue body, without changing it."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

from ._sections import DONE_WHEN, KINDS, REQUIRED, SECTIONS, UNUSED

_FENCE = re.compile(r"\s*(?:(?:[-*+]|\d{1,9}[.)])\s+)?(?P<mark>`{3,}(?=[^`]*$)|~{3,})")
_HEADING = re.compile(r" {0,3}##(?:[ \t]+(?P<title>.*?))??(?:[ \t]+#+)?[ \t]*")
_ITEM = re.compile(r"(?P<indent>\s*)(?P<mark>[-*+]|\d{1,9}[.)])(?:\s+(?P<text>.*)|$)")
_CHECKBOX = re.compile(r"\[[ xX]\]\s+\S")
_MAX_INDENT = 3
_HOME_PATH = re.compile(
    r"/Users/\w[^/\s]*/"
    r"|(?<![\w.-])(?:/var)?/home/\w[^/\s]*/"
    r"|(?i:[a-z]:[\\/]+users[\\/]+\w[^\\/:]*[\\/])"
)


@dataclass
class _Line:
    number: int
    text: str
    is_code: bool


@dataclass
class _Block:
    """A level-2 heading of the body, with the visible lines below it."""

    title: str
    number: int
    lines: list[_Line] = field(default_factory=list)


def _closes_fence(text: str, opening: re.Match[str]) -> bool:
    mark = opening["mark"]
    stripped = text.strip()
    indent = len(text) - len(text.lstrip())
    return (
        len(stripped) >= len(mark)
        and set(stripped) == {mark[0]}
        and indent <= opening.start("mark") + _MAX_INDENT
    )


def _visible_lines(text: str) -> Iterator[_Line]:
    """Yield the lines a reader sees: no HTML comment, and code marked as code."""
    opening: re.Match[str] | None = None
    in_comment = False
    for number, line in enumerate(text.expandtabs(4).split("\n"), start=1):
        if opening is not None:
            yield _Line(number, line, is_code=True)
            if _closes_fence(line, opening):
                opening = None
            continue
        if in_comment or line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
            continue
        opening = _FENCE.match(line)
        yield _Line(number, line, is_code=opening is not None)


def _split_blocks(text: str) -> list[_Block]:
    blocks: list[_Block] = []
    for line in _visible_lines(text):
        heading = None if line.is_code else _HEADING.fullmatch(line.text)
        if heading:
            blocks.append(_Block(heading["title"] or "", line.number))
        elif blocks and line.text.strip():
            blocks[-1].lines.append(line)
    return blocks


def _heading_problems(blocks: list[_Block], kind: str) -> Iterator[str]:
    present = {block.title for block in blocks}
    needs = {section.title: section.need(kind) for section in SECTIONS}
    for title, need in needs.items():
        if need == REQUIRED and title not in present:
            yield f"the section `{title}` is missing"
    seen: set[str] = set()
    for block in blocks:
        if block.title not in needs:
            yield f"line {block.number}: the table of sections does not have `{block.title}`"
        elif needs[block.title] == UNUSED:
            yield (
                f"line {block.number}: the type `{kind}` does not use the section `{block.title}`"
            )
        elif block.title in seen:
            yield f"line {block.number}: the section `{block.title}` is repeated"
        seen.add(block.title)


def _order_problems(blocks: list[_Block]) -> Iterator[str]:
    order = [section.title for section in SECTIONS]
    known = [block for block in blocks if block.title in order]
    for previous, block in pairwise(known):
        if order.index(block.title) < order.index(previous.title):
            yield (
                f"line {block.number}: the section `{block.title}` "
                f"must come before `{previous.title}`"
            )


def _top_level_items(block: _Block) -> Iterator[tuple[int, str]]:
    """Yield the number and the text of each list item that is not inside another one."""
    content_indent = _MAX_INDENT + 1
    previous_number = block.number
    for line in block.lines:
        item = None if line.is_code else _ITEM.match(line.text)
        follows_blank = line.number > previous_number + 1
        previous_number = line.number
        if follows_blank and not line.text.startswith(" ") and not item:
            content_indent = _MAX_INDENT + 1
        if item and len(item["indent"]) < content_indent:
            content_indent = len(item["indent"]) + len(item["mark"]) + 1
            yield line.number, item["text"] or ""


def _done_when_problems(block: _Block) -> Iterator[str]:
    items = list(_top_level_items(block))
    if not items:
        yield f"line {block.number}: the section `{DONE_WHEN}` has no checkbox (`- [ ] text`)"
    for number, text in items:
        if not _CHECKBOX.match(text):
            yield f"line {number}: an item of `{DONE_WHEN}` is not a checkbox (`- [ ] text`)"


def _content_problems(blocks: list[_Block]) -> Iterator[str]:
    for block in blocks:
        if not block.lines:
            yield f"line {block.number}: the section `{block.title}` is empty"
        elif block.title == DONE_WHEN:
            yield from _done_when_problems(block)


def _path_problems(text: str) -> Iterator[str]:
    for number, line in enumerate(text.split("\n"), start=1):
        if _HOME_PATH.search(line):
            yield f"line {number}: there is a path of a personal home directory"


def find_problems(text: str, kind: str) -> list[str]:
    """Return one sentence for each problem in the form of `text`, without any home path."""
    blocks = _split_blocks(text)
    problems = [
        *_heading_problems(blocks, kind),
        *_order_problems(blocks),
        *_content_problems(blocks),
        *_path_problems(text),
    ]
    return [_HOME_PATH.sub("<home path>", problem) for problem in problems]


def handle(arguments: argparse.Namespace) -> int:
    path: Path = arguments.file
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        print(f"Could not read {path.name}: {error.strerror}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Could not read {path.name}: it is not UTF-8 text", file=sys.stderr)
        return 1
    problems = find_problems(text, arguments.type)
    for problem in problems:
        print(f"{path.name}: {problem}")
    if problems:
        return 1
    print(f"{path.name}: no problems found in the form ({arguments.type})")
    return 0


EPILOG = """\
Examples:
  web-view issue check body.md --type defect
  web-view issue check body.md --type capability

It reports:
  - a required section that is missing
  - a section that is repeated, empty or out of order
  - a level-2 heading (`## Title`) that the type does not have in the table
  - an item of `Done when` that is not a checkbox, or no item at all
  - a path of a home directory, such as /Users/<name>/ or /home/<name>/
A heading inside a code block does not count. Nested items do not count.

Prints one line for each problem and exits with status 1. Without a problem it
prints one line and exits with status 0. It judges only the form: the rules for
the content and the table of sections are in `web-view issue guide`.
The command does not change the file and uses no network.
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "check",
        help="check the form of an issue body before you open it",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("file", type=Path, help="Markdown file with the body of the issue")
    parser.add_argument(
        "--type", choices=KINDS, required=True, help="defect, or capability for a new feature"
    )
    parser.set_defaults(func=handle)
