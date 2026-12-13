"""`web-view issue guide` prints the instructions and the two skeletons."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from web_view.cli import main

TABLE = """\
| Motivation | yes | yes |
| Observed | yes | optional |
| Reproduction | yes | no |
| Example | no | when it adds a command or an option |
| Scope | optional | yes |
| Hypothesis | optional | optional |
| Decisions | yes | yes |
| Cases | optional | optional |
| Workaround used | optional | optional |
| Done when | yes | yes |
| Out of scope | optional | yes |
| Depends on | yes | yes |
""".splitlines()


@pytest.fixture
def output(capsys: pytest.CaptureFixture[str]) -> Any:
    def run_command(*command: str) -> str:
        assert main(["issue", *command]) == 0
        captured = capsys.readouterr()
        assert captured.err == ""
        return captured.out

    return run_command


def _sections(kind: str) -> list[str]:
    column = 2 if kind == "defect" else 3
    rows = [[cell.strip() for cell in row.split("|")] for row in TABLE]
    return [cells[1] for cells in rows if cells[column] != "no"]


@pytest.mark.parametrize(
    "text",
    [
        'gh issue list --repo lipex360x/web-view --state all --search "<words>"',
        'gh issue create --repo lipex360x/web-view --title "<title>" '
        "--body-file <file> --label <label>",
        "web-view --version",
        "web-view issue facts --port",
        "web-view issue check",
        "--user-data-dir",
        "exit status",
        "no branch name, no list of source files to change",
        "no implementation plan",
        "Open an issue only when the user asks for it or agrees",
        "needs-design",
        "did not see the conversation",
        "The repository is public",
        "must not happen",
        "not signed in",
    ],
)
def test_guide_has_the_instructions(output: Any, text: str) -> None:
    assert text in " ".join(output("guide").split())


def test_guide_has_the_section_table_in_order(output: Any) -> None:
    table = output("guide").split("| Section | Defect | New capability | Content |\n")[1]
    rows = table.split("\n\n")[0].splitlines()[1:]
    assert [row.rsplit(" | ", 1)[0] + " |" for row in rows] == TABLE


def test_guide_names_the_check_before_the_creation_command(output: Any) -> None:
    text = output("guide")
    assert text.index("web-view issue check body.md") < text.index("gh issue create")


@pytest.mark.parametrize("kind", ["defect", "capability"])
def test_skeleton_passes_the_check_and_is_part_of_the_guide(
    output: Any, tmp_path: Path, kind: str
) -> None:
    skeleton = output("guide", "--skeleton", kind)
    assert re.findall(r"^## (.+)$", skeleton, re.MULTILINE) == _sections(kind)
    assert skeleton.startswith("## Motivation\n")
    assert f"```markdown\n{skeleton}```\n" in output("guide")
    path = tmp_path / "body.md"
    path.write_text(skeleton, encoding="utf-8")
    assert "no problems" in output("check", str(path), "--type", kind)


def test_texts_have_no_home_path_and_no_long_dash(output: Any) -> None:
    text = output("guide")
    assert not re.search(r"/Users/|/home/|C:\\Users", text)
    assert "\u2014" not in text


def _help(capsys: pytest.CaptureFixture[str], *command: str) -> str:
    with pytest.raises(SystemExit) as stopped:
        main([*command, "-h"])
    assert stopped.value.code == 0
    return capsys.readouterr().out


def test_help_lists_the_command_and_its_verbs(capsys: pytest.CaptureFixture[str]) -> None:
    assert re.search(r"^ +issue  ", _help(capsys), re.MULTILINE)
    text = _help(capsys, "issue")
    for verb in ("guide", "facts", "check"):
        assert re.search(rf"^ +{verb}  ", text, re.MULTILINE)
        assert f"web-view issue {verb}" in _help(capsys, "issue", verb)
