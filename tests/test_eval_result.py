"""`web-view eval` prints plain JSON data, or an error for any other result."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from web_view.cli import main

ERROR = "error: eval result is not JSON-serialisable\n"
PAGE = """<!doctype html>
<title>Result</title>
<a href="#first">First</a>
<iframe srcdoc="<p>Inner</p>"></iframe>
"""
NODES = {
    "node": "document.body",
    "node-in-array": "[document.body]",
    "node-in-object": "({a: {b: [document.body]}})",
    "node-list": "document.querySelectorAll('a')",
    "document": "document",
    "window": "[window]",
    "node-of-another-frame": "document.querySelector('iframe').contentDocument.body",
    "node-from-to-json": "new (class { toJSON() { return {a: document.body} } })()",
    "node-from-function": "() => document.body",
    "node-from-promise": "Promise.resolve(document.body)",
    "node-next-to-its-text": "['ref: <Node>', document.body]",
}
NUMBERS = {
    "nan": "NaN",
    "division": "0/0",
    "infinity": "Infinity",
    "negative-infinity": "-Infinity",
    "nan-in-object": "({a:NaN})",
    "infinity-in-array": "[1, [Infinity]]",
}
OTHERS = {
    "date": "new Date()",
    "cycle": "(() => { const loop = {}; loop.self = loop; return loop })()",
    "endless": "(() => { const grow = () => ({get next() { return grow() }}); return grow() })()",
    "endless-with-deep-getters": """(() => {
      const spend = count => count && spend(count - 1);
      const grow = () => ({get next() { spend(3000); return grow() }});
      return grow();
    })()""",
}
DATA = {
    "title": ("document.title", '"Result"'),
    "array": ("[1,2]", "[1, 2]"),
    "object": ("({a:1})", '{"a": 1}'),
    "undefined": ("undefined", "null"),
    "null": ("null", "null"),
    "undefined-in-array": ("[1,undefined]", "[1, null]"),
    "node-text": ("'ref: <Node>'", '"ref: <Node>"'),
    "node-text-in-array": ("['ref: <Node>']", '["ref: <Node>"]'),
    "number-text": ("['NaN', 'Infinity']", '["NaN", "Infinity"]'),
    "shared-object": (
        "(() => { const one = {a: 1}; return [one, one] })()",
        '[{"a": 1}, {"a": 1}]',
    ),
    "map": ("new Map([[1, 2]])", "{}"),
    "set": ("[new Set([1])]", "[{}]"),
    "to-json": ("new (class { toJSON() { return {a: 1} } })()", '{"a": 1}'),
    "throwing-getter": ("({a: 1, get b() { throw new Error('no') }})", '{"a": 1}'),
    "arrow": ("() => 1 + 1", "2"),
    "function": ("function () { return 3 }", "3"),
    "named-function": (" function three() { return 3 }", "3"),
    "async-function": ("async function () { return 4 }", "4"),
    "promise": ("Promise.resolve([5])", "[5]"),
    "statements": ("const six = 6; six", "6"),
}


def _parametrized(cases: dict[str, Any]) -> Any:
    return pytest.mark.parametrize("case", cases.values(), ids=cases.keys())


@pytest.fixture
def evaluate(
    chrome_port: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> Callable[..., tuple[int, str, str]]:
    document = tmp_path / "page.html"
    document.write_text(PAGE, encoding="utf-8")
    port = ["--port", str(chrome_port)]
    assert main(["navigate", "--url", document.as_uri(), *port]) == 0
    capsys.readouterr()

    def run(expression: str, *options: str) -> tuple[int, str, str]:
        exit_code = main(["eval", f"--js={expression}", *options, *port])
        captured = capsys.readouterr()
        return exit_code, captured.out, captured.err

    return run


@_parametrized({**NODES, **NUMBERS, **OTHERS})
def test_a_result_that_is_not_plain_data_is_an_error(evaluate: Any, case: str) -> None:
    assert evaluate(case) == (1, "", ERROR)


@_parametrized(DATA)
def test_plain_data_is_printed_as_json(evaluate: Any, case: tuple[str, str]) -> None:
    expression, printed = case
    assert evaluate(expression) == (0, f"{printed}\n", "")


def test_a_function_receives_the_argument(evaluate: Any) -> None:
    value = {"a": [1, None, "x"]}
    exit_code, output, _ = evaluate("argument => argument", "--argument", json.dumps(value))
    assert (exit_code, json.loads(output)) == (0, value)


@pytest.mark.parametrize("replaced", ["Node", "Document", "Window"])
def test_a_page_that_replaces_a_browser_class_still_reports_nodes(
    evaluate: Any, replaced: str
) -> None:
    assert evaluate(f"(() => {{ window.{replaced} = undefined; return [1] }})()")[0] == 0
    assert evaluate("document.body") == (1, "", ERROR)
    assert evaluate("[1]") == (0, "[1]\n", "")


def test_the_result_survives_a_navigation_started_by_the_expression(evaluate: Any) -> None:
    for _ in range(5):
        result = evaluate("(() => { location.reload(); return {started: true} })()")
        assert result == (0, '{"started": true}\n', "")
