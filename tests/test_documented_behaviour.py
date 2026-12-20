"""The help texts, the README and the bundled skill describe what the code does."""

from __future__ import annotations

import argparse
import ast
import builtins
import json
import re
import tomllib
from hashlib import sha256
from importlib import import_module, metadata
from importlib.resources import files
from pathlib import Path
from pkgutil import iter_modules
from textwrap import dedent
from typing import Any

import pytest

import web_view
from web_view import cdp
from web_view.cli import _build_parser, main
from web_view.cli._issue._check import find_problems


def _help(capsys: Any, *command: str) -> str:
    with pytest.raises(SystemExit):
        main([*command, "--help"])
    return " ".join(capsys.readouterr().out.split())


def _skill() -> str:
    return files("web_view.skill").joinpath("SKILL.md").read_text(encoding="utf-8")


def _readme() -> str:
    return (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")


def test_start_help_names_the_page_chrome_opens(capsys: Any) -> None:
    text = _help(capsys, "start")
    assert "New Tab page" in text
    assert "about:blank" not in text


@pytest.mark.parametrize("command", [("navigate",), ("snap",), ("tab",), ("tab", "switch")])
def test_help_says_the_default_is_the_first_tab(capsys: Any, command: tuple[str, ...]) -> None:
    text = _help(capsys, *command)
    assert "first tab" in text
    assert "non-helper" not in text


def test_documents_say_the_default_is_the_first_tab() -> None:
    assert "non-helper" not in _readme()
    assert "non-helper" not in _skill()


def test_do_help_gives_the_limits_of_automatic_frames_and_timeouts(capsys: Any) -> None:
    text = _help(capsys, "do")
    assert "every same-origin frame" not in text
    assert "cross-origin" in text
    assert "fill and upload with --selector" in text


def test_drag_help_points_to_a_call_that_takes_selectors(capsys: Any) -> None:
    assert "page.drag_and_drop" in _help(capsys, "do", "drag")


@pytest.mark.parametrize("scope", ["domain", "target_url"])
def test_readme_cookie_example_adds_the_cookie(browser_page: Any, scope: str) -> None:
    examples = [
        line
        for line in _readme().splitlines()
        if line.startswith("cdp.set_cookie(") and f"{scope}=" in line
    ]
    assert len(examples) == 1
    call = ast.parse(examples[0], mode="eval").body
    assert isinstance(call, ast.Call)
    options = {str(keyword.arg): ast.literal_eval(keyword.value) for keyword in call.keywords}
    cdp.set_cookie(browser_page.context, **options)
    cookies = cdp.get_cookies(browser_page.context, urls=["https://example.com"])
    assert [(cookie["name"], cookie["value"]) for cookie in cookies] == [("session", "abc")]


def test_documents_say_a_dom_node_is_an_eval_error(capsys: Any) -> None:
    for text in (_help(capsys, "eval"), _skill(), _readme()):
        assert "ref: <Node>" not in text
        assert "is not plain JSON data" in text
        assert "a DOM node, " in text


def test_documents_say_a_map_or_a_set_prints_an_empty_object(capsys: Any) -> None:
    for text in (_help(capsys, "eval"), _skill(), _readme()):
        assert "a `Map` or a `Set` prints `{}`" in text


@pytest.mark.parametrize("command", ["navigate", "snap"])
def test_help_separates_no_instance_from_several(capsys: Any, command: str) -> None:
    text = _help(capsys, command)
    assert "zero or 2+" not in text
    assert "With none, the command prints how to start one." in text
    assert "With two or more, it prints the candidate ports." in text


def test_scroll_help_gives_the_limit_for_an_element_with_no_box(capsys: Any) -> None:
    text = _help(capsys, "do", "scroll-into-view")
    assert "Does not wait for visibility" not in text
    assert "`display: none`, fails when `--timeout` ends (default 30 seconds)" in text


def test_readme_gives_no_default_port_to_commands_that_have_none() -> None:
    reference = _readme().split("## CLI reference")[1].split("## Library reference")[0]
    assert [line for line in reference.splitlines() if "[--port 9222]" in line] == [
        "web-view start    [--port 9222] [--user-data-dir DIR] [--headless] [--url URL]"
    ]
    assert "applies to `snap`, `stop`, `navigate`" not in reference


def test_readme_reference_lists_perf_and_the_eval_argument() -> None:
    reference = _readme().split("## CLI reference")[1].split("## Library reference")[0]
    assert "web-view perf" in reference
    assert "[--argument JSON]" in reference


def test_skill_has_no_personal_path() -> None:
    assert "/Users/" not in _skill()


def test_skill_points_to_the_issue_guide_and_does_not_repeat_it() -> None:
    gaps = _skill().split("## Notice tool gaps")[1].split("\n## ")[0]
    assert "web-view issue guide" in gaps
    assert "gh issue" not in gaps
    assert "Reproduction" not in gaps


def test_documents_name_the_issue_command() -> None:
    reference = _readme().split("## CLI reference")[1].split("## Library reference")[0]
    for verb in ("guide", "facts", "check"):
        assert f"web-view issue {verb}" in reference
    agents = (Path(__file__).parent.parent / "AGENTS.md").read_text(encoding="utf-8")
    assert "web-view issue guide" in agents


def test_documents_say_how_to_turn_on_the_usage_log_and_what_it_holds(capsys: Any) -> None:
    section = _readme().split("### Usage log")[1].split("\n### ")[0]
    for text in (section, _help(capsys, "usage"), _skill()):
        assert "WEB_VIEW_USAGE_LOG" in text
        assert "web-view usage" in text
        assert "first 80 characters" in " ".join(text.split())
        assert "content of a page" in " ".join(text.split())
    assert "out of a repository" in " ".join(section.split())
    assert "WEB_VIEW_USAGE_LOG" in _help(capsys)


def test_documents_say_how_to_clear_the_usage_log(capsys: Any) -> None:
    section = _readme().split("### Usage log")[1].split("\n### ")[0]
    for text in (section, _help(capsys, "usage"), _skill()):
        assert "web-view usage --clear" in text
        assert "--before" in text
        assert "5 MB" in text
        assert "never empties" not in text


def test_readme_usage_log_example_has_the_fields_of_a_line() -> None:
    section = _readme().split("### Usage log")[1].split("\n### ")[0]
    line = json.loads(section.split("```json\n")[1].split("```")[0])
    assert list(line) == [
        "started",
        "seconds",
        "command",
        "arguments",
        "exit",
        "error",
        "version",
        "script_sha",
        "script_characters",
        "script_start",
    ]
    digest = sha256(line["script_start"].encode()).hexdigest()[:12]
    assert (line["script_sha"], line["script_characters"]) == (digest, len(line["script_start"]))


def test_skill_states_the_version_of_the_package() -> None:
    assert f"**{metadata.version('web-view')}**" in _skill()


def _timeout_help(capsys: Any, verb: str) -> str:
    text = _help(capsys, "do", verb)
    return text.split("--timeout TIMEOUT")[2].split("--quiet")[0]


def test_scroll_help_gives_the_default_timeout(capsys: Any) -> None:
    text = _timeout_help(capsys, "scroll-into-view")
    assert "ignored" not in text
    assert "default 30" in text
    assert "default 15" not in text


@pytest.mark.parametrize("verb", ["fill", "upload"])
def test_selector_verbs_help_gives_both_default_timeouts(capsys: Any, verb: str) -> None:
    text = " ".join(_timeout_help(capsys, verb).split())
    assert "ignored" not in text
    assert "default 15 with --role/--name, 30 with --selector" in text


def test_readme_contents_link_to_sections_that_exist() -> None:
    readme = _readme()
    contents = readme.split("## Contents")[1].split("---")[0]
    headings = {
        line.lstrip("#").strip().lower().replace(" ", "-")
        for line in readme.splitlines()
        if line.startswith("## ")
    }
    for anchor in re.findall(r"\(#([a-z-]+)\)", contents):
        assert anchor in headings


def test_readme_ends_with_the_license() -> None:
    assert "\n## " not in _readme().split("## License")[1]
    assert "\n### " not in _readme().split("## License")[1]


def test_do_help_limits_the_extra_action_wait_to_the_verbs_that_have_it(capsys: Any) -> None:
    text = _help(capsys, "do")
    assert "With --role/--name, except for scroll-into-view, the action" in text


def test_skill_says_every_element_action_takes_the_timeout() -> None:
    text = " ".join(_skill().split())
    assert "`--timeout` adjusts this where supported" not in text
    assert "with `--role`/`--name`, an element that is visible but not ready" in text


@pytest.mark.parametrize(
    ("command", "private"), [(("tab", "switch"), "classmark"), (("install", "skill"), "~/www/")]
)
def test_help_examples_use_generic_names(
    capsys: Any, command: tuple[str, ...], private: str
) -> None:
    assert private not in _help(capsys, *command)


def _every_parser(parser: argparse.ArgumentParser) -> list[argparse.ArgumentParser]:
    found = [parser]
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for child in action.choices.values():
                found.extend(_every_parser(child))
    return found


@pytest.mark.parametrize(
    "command", [("navigate",), ("resize",), ("tab",), ("tab", "close"), ("do", "press")]
)
def test_help_names_the_unique_tab_selector(capsys: Any, command: tuple[str, ...]) -> None:
    text = _help(capsys, *command)
    assert "unique:<substring>" in text
    assert "require exactly one URL match" in text


def test_do_help_names_the_unique_tab_selector(capsys: Any) -> None:
    with pytest.raises(SystemExit):
        main(["do", "--help"])
    tab_lines = [line for line in capsys.readouterr().out.splitlines() if "--tab <T>" in line]
    assert len(tab_lines) == 1
    assert "unique:<substring>" in tab_lines[0]


def test_no_help_text_has_an_em_dash() -> None:
    parsers = _every_parser(_build_parser())
    assert len(parsers) > 20
    for parser in parsers:
        assert "—" not in parser.format_help(), parser.prog


def test_readme_has_no_em_dash() -> None:
    assert "—" not in _readme()


def test_every_tab_option_help_names_the_unique_selector() -> None:
    tab_options = [
        (parser.prog, action.help or "")
        for parser in _every_parser(_build_parser())
        for action in parser._actions
        if "--tab" in action.option_strings
    ]
    assert len(tab_options) > 20
    for prog, text in tab_options:
        assert "unique:" in text, prog


def test_readme_says_navigate_and_tab_accept_the_unique_selector() -> None:
    paragraphs = [
        line
        for line in _readme().splitlines()
        if line.startswith(("`web-view navigate` reuses", "`web-view tab <verb>` manages"))
    ]
    assert len(paragraphs) == 2
    for paragraph in paragraphs:
        assert "`unique:<substring>`" in paragraph


def test_documents_say_which_match_counts_as_visible(capsys: Any) -> None:
    for text in (_help(capsys, "snap"), _skill(), _readme()):
        flat = " ".join(text.split())
        assert "also with `visibility: hidden`" not in flat
        assert (
            "A match counts as visible when its width and height are above 0 and its computed "
            "`visibility` is `visible`"
        ) in flat


def test_issue_check_help_says_the_form_rules_cover_optional_sections(capsys: Any) -> None:
    text = _help(capsys, "issue", "check")
    assert "a required section that is missing, repeated" not in text
    assert "a required section that is missing" in text
    assert "a section that is repeated, empty or out of order" in text
    problems = find_problems("## Cases\n\n## Cases\n\nx\n\n## Scope\n\nx\n", "defect")
    for problem in ("`Cases` is empty", "`Cases` is repeated", "must come before `Cases`"):
        assert any(problem in line for line in problems)


def test_readme_asks_for_a_playwright_with_the_page_snapshot() -> None:
    lines = [line.strip() for line in _readme().splitlines() if '"playwright>=' in line]
    assert lines == ['"playwright>=1.62",']


def test_package_declares_the_playwright_that_the_readme_names() -> None:
    project_path = Path(__file__).parent.parent / "pyproject.toml"
    project = tomllib.loads(project_path.read_text(encoding="utf-8"))["project"]
    declared = [line for line in project["dependencies"] if line.startswith("playwright")]
    assert declared == re.findall(r'"(playwright>=[^"]*)"', _readme())


def _layout_modules(docstring: str) -> list[str]:
    layout = docstring.split("PACKAGE LAYOUT", 1)[1].split("CONVENTIONS", 1)[0]
    return sorted(re.findall(r"^ {2}(\w+) +\S", layout, flags=re.MULTILINE))


def test_package_layout_names_every_module_of_cdp_once() -> None:
    modules = sorted(module.name for module in iter_modules(cdp.__path__))
    assert _layout_modules(cdp.__doc__ or "") == modules


def test_documents_say_console_prints_only_the_last_page_of_a_load(capsys: Any) -> None:
    for text in (_help(capsys, "console"), _skill(), _readme()):
        assert (
            "When the page goes to another page before the load event, only the entries of the "
            "last page are printed."
        ) in " ".join(text.split())


def test_documents_say_a_clear_with_no_run_to_remove_changes_no_file(capsys: Any) -> None:
    for text in (_help(capsys, "usage"), _readme()):
        assert "With no run to remove, it changes no file." in " ".join(text.split())


def test_documents_say_the_usage_log_holds_the_argument_of_eval(capsys: Any) -> None:
    for text in (_help(capsys, "usage"), _skill(), _readme()):
        assert "the JSON of `eval --argument`" in " ".join(text.split())


def test_documents_say_that_a_number_that_is_not_a_port_is_refused(capsys: Any) -> None:
    assert "`--port 0` is refused" in _help(capsys, "stop")
    for text in (_help(capsys), _readme(), _skill()):
        flat = " ".join(text.split())
        assert "Every command that takes `--port` refuses 0" in flat
        assert "any other number that is not from 1 to 65535" in flat


def test_documents_say_which_visible_element_is_not_in_the_tree(capsys: Any) -> None:
    for text in (_help(capsys, "snap"), _readme(), _skill()):
        flat = " ".join(text.split())
        assert (
            "An element with `visibility: visible` inside a parent with `visibility: hidden` is "
            "on the screen and not in the tree"
        ) in flat
        assert "`snap --image` shows it" in flat


def test_documents_give_no_call_log_to_a_refusal_of_the_browser(capsys: Any) -> None:
    for text in (_help(capsys), _readme(), _skill()):
        flat = " ".join(text.split())
        assert "can add" not in flat
        assert (
            "`wait`, `state`, `perf` and `console` put their own words before the message" in flat
        )


def test_documents_say_that_a_refused_path_leaves_no_part_of_a_file(capsys: Any) -> None:
    for text in (_help(capsys), _readme(), _skill()):
        flat = " ".join(text.split())
        assert "no file is left" not in flat
        assert "no capture or part of a file is left" in flat


def test_documents_say_what_a_path_that_cannot_be_used_prints(capsys: Any) -> None:
    upload = " ".join(_help(capsys, "do", "upload").split())
    assert "error: cannot read --file '<path>': [Errno 2] No such file or directory" in upload
    for text in (_help(capsys), _readme(), _skill()):
        flat = " ".join(text.split())
        assert "no such file:" not in flat
        assert "error: cannot write --out '<path>': <reason>" in flat
    for text in (_help(capsys, "start"), _readme(), _skill()):
        assert "another Chrome may use the profile directory" in " ".join(text.split())
    options = {"snap": "--destination-dir", "eval": "--js-file", "download": "--out"}
    for command, option in {**options, "perf": "--trace"}.items():
        assert f"{option} '<path>': " in " ".join(_help(capsys, command).split())
    assert "--target '<path>': " in " ".join(_help(capsys, "install", "skill").split())


def test_documents_say_an_error_answer_to_a_download_writes_nothing(capsys: Any) -> None:
    for text in (_help(capsys, "download"), _readme(), _skill()):
        words = " ".join(text.split())
        assert "`bytes: 0`" in words
        assert "writes nothing: a file that exists keeps its content" in words


def test_cdp_docstring_says_what_the_snapshot_functions_return() -> None:
    text = " ".join((cdp.__doc__ or "").split())
    assert "All snapshot/screenshot functions" not in text
    assert "`screenshot` and `dump_network` return their `destination`" in text
    assert "`aria_snapshot` returns the text of the tree" in text


def test_documents_say_that_an_error_of_the_browser_is_one_line(capsys: Any) -> None:
    refused = "error: the target matches 2 elements; give a target that matches 1"
    for text in (_help(capsys), _readme(), _skill()):
        assert "A traceback is a defect of web-view" in " ".join(text.split())
    for text in (_help(capsys, "do"), _readme(), _skill()):
        assert refused in " ".join(text.split())
    for text in (_help(capsys, "eval"), _readme(), _skill()):
        line = "error: the page went to another address before the script ended"
        assert line in " ".join(text.split())
    for text in (_help(capsys, "usage"), _readme()):
        assert "error: the browser refused the operation (" in " ".join(text.split())
    assert "port 9222 already has a CDP-listening Chrome" in _help(capsys, "start")
    assert "is not valid CSS" in _help(capsys, "snap")


def test_documents_say_which_port_start_refuses(capsys: Any) -> None:
    for text in (_help(capsys, "start"), _readme()):
        flat = " ".join(text.split())
        assert "port in use" not in flat
        assert "port where a Chrome with CDP already listens" in flat


def test_documents_say_where_issue_check_prints_the_problems(capsys: Any, tmp_path: Path) -> None:
    for text in (_help(capsys), _readme()):
        assert "`issue check` prints the problems of a body on stdout" in " ".join(text.split())
    body = tmp_path / "body.md"
    body.write_text("## Cases\n", encoding="utf-8")
    assert main(["issue", "check", str(body), "--type", "defect"]) == 1
    printed = capsys.readouterr()
    assert "`Cases` is empty" in printed.out
    assert printed.err == ""


def test_documents_say_console_entries_are_in_the_order_of_chrome(capsys: Any) -> None:
    for text in (_help(capsys, "console"), _skill(), _readme()):
        flat = " ".join(text.split())
        assert "order they happened" not in flat
        assert "in the order that Chrome reports them" in flat
        assert "A `csp` entry can come after the messages of scripts that ran later." in flat


def test_documents_say_which_form_text_inspect_can_print(capsys: Any) -> None:
    for text in (_help(capsys, "inspect"), _skill(), _readme()):
        flat = " ".join(text.split())
        assert "values are excluded" not in flat
        assert "select values" not in flat
        assert "can hold the options of a select" in flat


def _examples(docstring: str) -> list[ast.Module]:
    blocks = re.findall(r"(?:^ {4}.*\n|^\n(?= {4}))+", docstring, flags=re.MULTILINE)
    return [ast.parse(dedent(block)) for block in blocks]


def _imported_names(example: ast.Module) -> dict[str, Any]:
    names: dict[str, Any] = {}
    for node in ast.walk(example):
        if isinstance(node, ast.ImportFrom):
            module = import_module(str(node.module))
            names |= {
                alias.asname or alias.name: getattr(module, alias.name) for alias in node.names
            }
        if isinstance(node, ast.Import):
            names |= {alias.asname or alias.name: import_module(alias.name) for alias in node.names}
    return names


def _undefined_names(example: ast.Module) -> list[str]:
    imported = _imported_names(example)
    names = [node for node in ast.walk(example) if isinstance(node, ast.Name)]
    known = {*imported, *dir(builtins)}
    known |= {name.id for name in names if isinstance(name.ctx, ast.Store)}
    missing = [name.id for name in names if name.id not in known]
    for node in ast.walk(example):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            owner = imported.get(node.value.id)
            if owner is not None and not hasattr(owner, node.attr):
                missing.append(ast.unparse(node))
    return missing


def test_every_name_in_the_examples_of_the_package_exists() -> None:
    examples = _examples(web_view.__doc__ or "")
    assert examples
    for example in examples:
        assert _undefined_names(example) == []


def test_the_check_of_the_examples_finds_a_name_that_does_not_exist() -> None:
    (example,) = _examples("    import web_view as cdp\n    cdp.click(page, 'button', 'Submit')\n")
    assert _undefined_names(example) == ["page", "cdp.click"]


def test_documents_say_that_inspect_leaves_out_the_text_of_a_textarea(capsys: Any) -> None:
    for text in (_help(capsys, "inspect"), _readme(), _skill()):
        flat = " ".join(text.split())
        assert "default text of a textarea" not in flat
        assert "The text of a textarea is never printed, also inside a larger element" in flat
        assert "does not say which one is selected" in flat


def test_documents_say_that_a_tab_behind_another_keeps_its_page_size(capsys: Any) -> None:
    for text in (_help(capsys, "resize"), _readme(), _skill()):
        flat = " ".join(text.split())
        assert "keeps its size until the tab is in front" in flat
        assert "`web-view tab switch`" in flat
        assert "also with `--quiet`" in flat


def test_readme_says_what_the_time_of_a_request_is() -> None:
    assert "`entry.timing_ms`" in _readme()


_PLAIN_ELEMENTS = {"alert": '<div role="alert">{}</div>', "button": "<button>{}</button>"}


def _role_targets(text: str) -> list[tuple[str, str]]:
    """Return the role and the name of each example that captures an element by its role."""
    typed = re.findall(r"""web-view snap .*--role (\w+) --name (?:'([^']+)'|(\w+))""", text)
    called = re.findall(r"""cdp\.element_boxes\(page, \("(\w+)", "([^"]+)"\)\)""", text)
    return [(role, quoted or bare) for role, quoted, bare in typed] + called


def test_role_examples_of_a_capture_find_an_element_with_that_text(
    browser_page: Any, capsys: Any
) -> None:
    with pytest.raises(SystemExit):
        main(["snap", "--help"])
    for text in (capsys.readouterr().out, _readme()):
        targets = _role_targets(text)
        assert targets
        for role, name in targets:
            browser_page.set_content(_PLAIN_ELEMENTS[role].format(name))
            assert len(cdp.element_boxes(browser_page, (role, name))) == 1, (role, name)


def test_upload_examples_find_a_file_input_with_no_label(browser_page: Any, capsys: Any) -> None:
    browser_page.set_content('<input type="file">')
    helped = re.findall(r'--name "(Choose [^"]+)"', _help(capsys, "do", "upload"))
    called = re.findall(r'cdp\.upload\(page, "button", "([^"]+)"', _readme())
    assert (len(helped), len(called)) == (1, 1)
    for name in helped + called:
        assert browser_page.get_by_role("button", name=name, exact=True).count() == 1, name


def test_documents_say_which_role_has_no_name_from_its_text(capsys: Any) -> None:
    for text in (_help(capsys, "snap"), _skill(), _readme()):
        flat = " ".join(text.split())
        assert "Some roles, such as `alert`, take their name from an attribute" in flat
        assert "not from their text" in flat


def test_documents_say_a_snapshot_holds_the_text_of_fields_except_passwords(capsys: Any) -> None:
    for text in (_help(capsys, "snap"), _skill(), _readme()):
        flat = " ".join(text.split())
        assert "A snapshot holds the text of the fields, except passwords" in flat
        assert "a filled password field has the value `(hidden)`" in flat
        assert "`autocomplete` equal to `current-password` or `new-password`" in flat
