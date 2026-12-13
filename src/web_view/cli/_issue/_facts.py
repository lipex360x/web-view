"""`web-view issue facts`: the versions that the `Observed` section needs."""

from __future__ import annotations

import argparse
import json
import platform
import re

from ...cdp._shared import read_version_endpoint
from .._shared import print_no_instance_on_port
from .._version import resolve_version


def _system_line() -> str:
    name, version = platform.system(), platform.release()
    if name == "Darwin":
        name, version = "macOS", platform.mac_ver()[0]
    return f"- System: {name} {version} ({platform.machine()})"


def _read_browser(port: int) -> tuple[str, str] | None:
    """Return the version and the user agent of the browser, or None without a CDP answer."""
    try:
        answer = json.loads(read_version_endpoint(port) or b"null")
    except (ValueError, OverflowError):
        return None
    if not isinstance(answer, dict):
        return None
    product = re.fullmatch(r"[^/\s]+/(\S+)", str(answer.get("Browser")))
    return (product[1], str(answer.get("User-Agent"))) if product else None


def _window_mode(version: str, user_agent: str) -> str:
    """Tell the mode from the default user agent. A replaced one says nothing about the mode."""
    if "HeadlessChrome/" in user_agent:
        return "headless"
    major = version.split(".")[0]
    return "visible" if f" Chrome/{major}." in user_agent else "unknown"


def handle(arguments: argparse.Namespace) -> int:
    lines = [
        f"- web-view: {resolve_version()}",
        f"- Python: {platform.python_version()}",
        _system_line(),
    ]
    if arguments.port is not None:
        browser = _read_browser(arguments.port)
        if browser is None:
            print_no_instance_on_port(arguments.port)
            return 1
        version, user_agent = browser
        mode = _window_mode(version, user_agent)
        lines.append(f"- Chrome on port {arguments.port}: {version}, {mode}")
    print("\n".join(lines))
    return 0


EPILOG = """\
Examples:
  web-view issue facts               # web-view, Python and system
  web-view issue facts --port 9333   # also the Chrome on that port

The lines are ready to paste in the `Observed` section of an issue.
With `--port`, the command only asks the browser for its version: it opens no
tab and attaches to no page. The line ends with `visible` or `headless`, or
with `unknown` when the Chrome runs with a replaced user agent.
When no Chrome answers on the port, the command prints no facts and exits with
status 1 within 2 seconds.
"""


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "facts",
        help="print the versions for the `Observed` section",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="also print the version of the CDP Chrome on this port",
    )
    parser.set_defaults(func=handle)
