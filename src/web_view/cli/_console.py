"""Collect the console messages and CSP violations of one page load."""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import suppress
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from ._errors import print_browser_error
from ._shared import connected_tab, positive_timeout

_BINDING = "__webViewConsole"
_RECORDER = """(() => {
  const report = globalThis.__webViewConsole;
  if (typeof report !== 'function') return;
  try { delete globalThis.__webViewConsole; } catch (_) {}
  document.addEventListener('securitypolicyviolation', event => report(JSON.stringify({
    directive: event.effectiveDirective,
    blocked: event.blockedURI,
    source: event.sourceFile || null,
    line: event.lineNumber || null
  })), true);
})()"""
_LEVELS = {
    "info": "info",
    "warning": "warning",
    "error": "error",
    "assert": "error",
    "debug": "debug",
}
_EPILOG = """\
Each entry has a "type":
  csp        a Content Security Policy violation: "directive" (the effective
             directive), "blocked" (the blocked URL, "inline" or "eval"),
             "source" and "line" (null when Chrome does not give them)
  console    a console message: "level" (log, info, warning, error, debug)
             and "text"
  exception  an uncaught exception or unhandled rejection: "text"

The command listens from before the navigation or reload until the load event
of the selected tab. Messages from before the command, or after the load event,
are not printed. When the page goes to another page before the load event, only
the entries of the last page are printed. The exit status is 0 whenever the page
reached the load event, whatever the entries say.

Examples:
  web-view console --url http://localhost:8000/ --port 9333
  web-view console --reload --tab example.com
"""


def _value_text(value: dict[str, Any]) -> str:
    if "unserializableValue" in value:
        return str(value["unserializableValue"])
    if value.get("type") == "string":
        return str(value.get("value", ""))
    if "description" in value:
        return str(value["description"])
    if "value" in value:
        return json.dumps(value["value"])
    return str(value.get("type", ""))


class _Recorder:
    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    def clear(self, event: object = None) -> None:
        self.entries.clear()

    def console(self, event: dict[str, Any]) -> None:
        text = " ".join(_value_text(value) for value in event.get("args", []))
        level = _LEVELS.get(event.get("type", ""), "log")
        self.entries.append({"type": "console", "level": level, "text": text})

    def exception(self, event: dict[str, Any]) -> None:
        details = event.get("exceptionDetails", {})
        thrown = details.get("exception")
        detail = _value_text(thrown) if thrown else ""
        text = f"{details.get('text', '')} {detail}".strip()
        self.entries.append({"type": "exception", "text": text})

    def binding(self, event: dict[str, Any]) -> None:
        if event.get("name") == _BINDING:
            self.entries.append({"type": "csp", **json.loads(event["payload"])})


def _load(page: Any, session: Any, arguments: argparse.Namespace) -> None:
    try:
        if arguments.reload:
            page.reload(wait_until="load", timeout=arguments.timeout * 1000)
        else:
            page.goto(arguments.url, wait_until="load", timeout=arguments.timeout * 1000)
    except PlaywrightTimeoutError:
        with suppress(PlaywrightError):
            session.send("Page.stopLoading")
        raise


def _capture(page: Any, arguments: argparse.Namespace) -> dict[str, Any]:
    session = page.context.new_cdp_session(page)
    recorder = _Recorder()
    session.on("Runtime.consoleAPICalled", recorder.console)
    session.on("Runtime.exceptionThrown", recorder.exception)
    session.on("Runtime.bindingCalled", recorder.binding)
    session.on("Runtime.executionContextsCleared", recorder.clear)
    script = None
    try:
        session.send("Runtime.enable")
        session.send("Runtime.addBinding", {"name": _BINDING})
        session.send("Page.enable")
        script = session.send("Page.addScriptToEvaluateOnNewDocument", {"source": _RECORDER})
        recorder.clear()
        _load(page, session, arguments)
        session.send("Runtime.evaluate", {"expression": "0"})
        return {"url": page.url, "entries": list(recorder.entries)}
    finally:
        if script:
            with suppress(PlaywrightError):
                session.send(
                    "Page.removeScriptToEvaluateOnNewDocument",
                    {"identifier": script["identifier"]},
                )
        with suppress(PlaywrightError):
            session.send("Runtime.removeBinding", {"name": _BINDING})
        with suppress(PlaywrightError):
            session.detach()


def handle(arguments: argparse.Namespace) -> int:
    try:
        with connected_tab(arguments.port, arguments.tab) as page:
            if page is None:
                return 1
            report = _capture(page, arguments)
    except PlaywrightTimeoutError:
        print(f"error: navigation timed out after {arguments.timeout:g} seconds", file=sys.stderr)
        return 1
    except PlaywrightError as error:
        print_browser_error(error, arguments, words="console capture failed: ")
        return 1
    except (OSError, RuntimeError) as error:
        print(f"error: console capture failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False))
    return 0


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "console",
        help="print the console messages and CSP violations of a page load as JSON",
        description=(
            "Load a page, or reload the selected tab, and print one JSON object with\n"
            'the final "url" and the "entries" seen until the load event, in the order\n'
            "that Chrome reports them. A `csp` entry can come after the messages of\n"
            "scripts that ran later."
        ),
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    navigation = parser.add_mutually_exclusive_group(required=True)
    navigation.add_argument("--url", help="URL to navigate to")
    navigation.add_argument("--reload", action="store_true", help="reload the selected tab")
    parser.add_argument("--port", type=int, default=None, help="CDP port")
    parser.add_argument(
        "--tab", default=None, help="tab index, URL substring, or unique:<substring>"
    )
    parser.add_argument(
        "--timeout",
        type=positive_timeout,
        default=30,
        help="navigation timeout in seconds; stops selected tab loading on timeout (default: 30)",
    )
    parser.set_defaults(func=handle)
