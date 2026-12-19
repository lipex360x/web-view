"""Run JavaScript in a page or frame and return the result."""

from __future__ import annotations

from typing import Any

_MISSING = object()

_DATA_SCRIPT = r"""async ({expression, argument}) => {
  const read = getter => { try { return getter(); } catch { return undefined; } };
  const source = expression.trim();
  const isFunction = /^(async)?\s*function(\s|\()/.test(source);
  let result;
  try {
    result = globalThis.eval(isFunction ? `(${source})` : source);
    if (typeof result === "function") result = result(argument);
    result = await result;
  } catch (error) {
    return {failure: read(() => `${error}`) ?? "a value with no text"};
  }

  const isBrowserObject = value => {
    const classes = ["Window", "Document", "Node"].map(name => globalThis[name]);
    if (classes.some(type => typeof type === "function" && value instanceof type)) return true;
    return read(() => { document.contains(value); return true; }) === true;
  };
  const visited = new Set();
  const deepest = 1000;
  const isNotData = (value, depth = 0) => {
    if (!value || typeof value !== "object" || visited.has(value)) return false;
    visited.add(value);
    if (depth > deepest || isBrowserObject(value)) return true;
    if (Array.isArray(value)) return value.some(item => isNotData(item, depth + 1));
    const keys = Object.keys(value);
    if (!keys.length) return isNotData(read(() => value.toJSON()), depth + 1);
    return keys.some(key => isNotData(read(() => value[key]), depth + 1));
  };
  try { return isNotData(result) ? null : [result]; } catch { return null; }
}"""


class ScriptError(Exception):
    """The script threw, did not parse, or returned a promise that was rejected."""


def evaluate(root: Any, expression: str, argument: Any = _MISSING) -> Any:
    """Evaluate a JS expression in `root` (a Page or Frame) and return its value.

    `root` may be a Page or a Frame, so the same call reaches into an iframe
    when paired with the CLI's `--frame` resolver. The return value is whatever
    Playwright deserialises from the expression (JSON-compatible types).
    """
    if argument is _MISSING:
        return root.evaluate(expression)
    return root.evaluate(expression, argument)


def evaluate_data(root: Any, expression: str, argument: Any = None) -> Any:
    """Evaluate like `evaluate`, and raise `TypeError` when the result is not data.

    A failure of the script itself raises `ScriptError` with the message of the
    page. The page catches it, because Playwright raises the same class for a
    script that throws and for a page that goes away.

    Playwright returns a placeholder string for a DOM node, so the page itself
    tells a node from a string. The check runs in the same call as the
    expression, because the expression can start a navigation that destroys the
    page context before a second call.
    """
    wrapped = evaluate(root, _DATA_SCRIPT, {"expression": expression, "argument": argument})
    if isinstance(wrapped, dict):
        raise ScriptError(wrapped["failure"])
    if wrapped is None:
        raise TypeError("the result holds a DOM node, a window or a value with no copy")
    return wrapped[0]
