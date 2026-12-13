"""`web-view issue check` judges the form of an issue body."""

from __future__ import annotations

import socket
from pathlib import Path
from typing import Any

import pytest

from web_view.cli import main

DEFECT = """\
## Motivation

A short paragraph.

## Observed

`web-view` 0.18.1, Chrome 159, measured on 2026-12-13.

## Reproduction

1. Start a new Chrome.

Expected: the page opens.

## Decisions

- Keep the option.

## Done when

- [ ] The command prints `360`.
  - A nested item is not a checkbox.
- [x] No file is written.

## Depends on

Nothing.
"""

CAPABILITY = """\
## Motivation

A short paragraph.

## Scope

The command prints one line.

## Decisions

- Keep the option.

## Done when

- [ ] The command prints `360`.

## Out of scope

- Other commands.

## Depends on

#12
"""


@pytest.fixture
def check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Any:
    def run_check(body: str, kind: str = "defect") -> tuple[int, list[str]]:
        path = tmp_path / "body.md"
        path.write_text(body, encoding="utf-8")
        status = main(["issue", "check", str(path), "--type", kind])
        captured = capsys.readouterr()
        assert captured.err == ""
        assert path.read_text(encoding="utf-8") == body
        return status, captured.out.splitlines()

    return run_check


@pytest.mark.parametrize(("body", "kind"), [(DEFECT, "defect"), (CAPABILITY, "capability")])
def test_complete_body_passes_with_one_line(check: Any, body: str, kind: str) -> None:
    assert check(body, kind) == (0, [f"body.md: no problems found in the form ({kind})"])


def test_optional_and_conditional_sections_are_accepted(check: Any) -> None:
    body = CAPABILITY.replace(
        "## Scope", "## Observed\n\nToday.\n\n## Example\n\n`web-view new`\n\n## Scope"
    ).replace("## Done when", "## Cases\n\nOne.\n\n## Workaround used\n\nNone.\n\n## Done when")
    assert check(body, "capability")[0] == 0


def test_missing_required_section(check: Any) -> None:
    body = DEFECT.replace("## Reproduction\n", "")
    assert check(body) == (1, ["body.md: the section `Reproduction` is missing"])


def test_each_problem_has_one_line(check: Any) -> None:
    body = DEFECT.replace("## Reproduction\n", "").replace("## Decisions", "## Choices")
    assert check(body) == (
        1,
        [
            "body.md: the section `Reproduction` is missing",
            "body.md: the section `Decisions` is missing",
            "body.md: line 14: the table of sections does not have `Choices`",
        ],
    )


def test_section_out_of_order(check: Any) -> None:
    motivation = "## Motivation\n\nA short paragraph.\n\n"
    body = DEFECT.replace(motivation, "") + "\n" + motivation
    assert check(body) == (
        1,
        ["body.md: line 25: the section `Motivation` must come before `Depends on`"],
    )


def test_repeated_section(check: Any) -> None:
    body = DEFECT + "\n## Depends on\n\n#4\n"
    assert check(body) == (1, ["body.md: line 29: the section `Depends on` is repeated"])


def test_section_that_the_type_does_not_use(check: Any) -> None:
    body = CAPABILITY.replace("## Scope", "## Reproduction\n\n1. Start.\n\n## Scope")
    assert check(body, "capability") == (
        1,
        ["body.md: line 5: the type `capability` does not use the section `Reproduction`"],
    )


@pytest.mark.parametrize("content", ["", "<!-- nothing\nhere -->\n\n"])
def test_empty_section(check: Any, content: str) -> None:
    body = DEFECT.replace("- Keep the option.\n\n", content)
    assert check(body) == (1, ["body.md: line 15: the section `Decisions` is empty"])


def test_last_section_empty(check: Any) -> None:
    body = DEFECT.replace("\nNothing.\n", "")
    assert check(body) == (1, ["body.md: line 25: the section `Depends on` is empty"])


@pytest.mark.parametrize(
    "item", ["- It works.", "* It works.", "1. It works.", "- [] No.", "- [ ]"]
)
def test_done_when_item_that_is_not_a_checkbox(check: Any, item: str) -> None:
    body = DEFECT.replace("- [x] No file is written.", f"- [x] No file is written.\n{item}")
    assert check(body) == (
        1,
        ["body.md: line 24: an item of `Done when` is not a checkbox (`- [ ] text`)"],
    )


def test_done_when_without_any_checkbox(check: Any) -> None:
    body = CAPABILITY.replace("- [ ] The command prints `360`.", "It works.")
    assert check(body, "capability") == (
        1,
        ["body.md: line 13: the section `Done when` has no checkbox (`- [ ] text`)"],
    )


def test_continuation_and_code_of_a_done_when_item_are_not_items(check: Any) -> None:
    body = DEFECT.replace(
        "- [x] No file is written.",
        "- [x] No file is written.\n\n  - nested after a blank line\n\n  ```\n- in code\n  ```\n",
    )
    assert check(body)[0] == 0


def test_item_indented_with_a_tab_is_nested(check: Any) -> None:
    body = DEFECT.replace("  - A nested item", "\t- A nested item")
    assert check(body)[0] == 0


def test_indented_list_after_a_paragraph_is_top_level(check: Any) -> None:
    body = DEFECT.replace("- [x] No file is written.", "\nAlso:\n\n  - No file is written.")
    assert check(body) == (
        1,
        ["body.md: line 26: an item of `Done when` is not a checkbox (`- [ ] text`)"],
    )


@pytest.mark.parametrize("fence", ["```", "~~~", "````"])
def test_heading_inside_a_code_block_is_not_a_section(check: Any, fence: str) -> None:
    sample = f"{fence}markdown\n## Anything\n{fence}\n\n    ## Indented\n\n"
    body = DEFECT.replace("## Decisions", f"{sample}## Decisions")
    assert check(body)[0] == 0


def test_required_heading_inside_a_code_block_does_not_count(check: Any) -> None:
    body = DEFECT.replace("## Reproduction\n", "````\n```\n## Reproduction\n```\n````\n")
    assert check(body) == (1, ["body.md: the section `Reproduction` is missing"])


def test_code_block_inside_a_list_ends_at_its_fence(check: Any) -> None:
    body = DEFECT.replace(
        "1. Start a new Chrome.", "10. Start:\n\n    ```bash\n    ## no section\n    ```\n"
    )
    assert check(body)[0] == 0


@pytest.mark.parametrize(
    "path",
    [
        "/Users/someone/notes.txt",
        "file:///home/someone/page.html",
        "--user-data-dir=/home/some.one/profile",
        r"C:\Users\Some One\page.html",
        r"d:\\users\\someone\\page.html",
        "/mnt/c/Users/someone/page.html",
        "/var/home/someone/page.html",
    ],
)
@pytest.mark.parametrize("template", ["Text\n{}", "```\n{}\n```", "<!--\n{}\n-->\nText"])
def test_home_directory_path_is_refused_without_printing_it(
    check: Any, path: str, template: str
) -> None:
    body = DEFECT.replace("A short paragraph.", template.format(path))
    assert check(body) == (
        1,
        ["body.md: line 4: there is a path of a personal home directory"],
    )


@pytest.mark.parametrize(
    "text",
    [
        "/Users/<name>/",
        "/home/<name>/",
        "C:\\Users\\<name>\\",
        "/Users/$USER/page",
        "https://example.com/home/page/",
        "src/home/page/index.ts",
        "~/.cache/web-view/profile",
    ],
)
def test_text_that_names_no_person_is_accepted(check: Any, text: str) -> None:
    assert check(DEFECT.replace("A short paragraph.", text))[0] == 0


def test_heading_with_a_home_path_is_not_repeated_in_the_output(check: Any) -> None:
    status, lines = check(DEFECT + "\n## /Users/someone/page\n\nText.\n")
    assert status == 1
    assert len(lines) == 2
    assert "someone" not in "\n".join(lines)


def test_windows_line_ends_and_byte_order_mark_are_accepted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "body.md"
    content = b"\xef\xbb\xbf" + DEFECT.replace("\n", "\r\n").encode()
    path.write_bytes(content)
    assert main(["issue", "check", str(path), "--type", "defect"]) == 0
    assert path.read_bytes() == content


@pytest.mark.parametrize("content", [None, b"\xff\xfe\x00"])
def test_file_that_cannot_be_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], content: bytes | None
) -> None:
    path = tmp_path / "other.md"
    if content is not None:
        path.write_bytes(content)
    assert main(["issue", "check", str(path), "--type", "defect"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("Could not read other.md: ")
    assert str(tmp_path) not in captured.err


def test_check_needs_the_type(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["issue", "check", str(tmp_path / "body.md")])


def test_check_and_guide_open_no_connection(check: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("the command used the network")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    assert check(DEFECT)[0] == 0
    assert main(["issue", "guide"]) == 0
