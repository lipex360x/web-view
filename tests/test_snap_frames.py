from __future__ import annotations

import contextlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from web_view import cdp
from web_view.cdp import _snapshots
from web_view.cli import _snap, main

SITE = "https://site.example"
DOCUMENTS = {
    "/": "<h1>Top</h1><iframe src='/child'></iframe><p>After</p>",
    "/child": "<button>Child</button><iframe src='/leaf'></iframe>",
    "/leaf": "<p>Leaf</p>",
    "/inherited": (
        "<iframe srcdoc=\"<button>Inline</button><iframe src='/leaf'></iframe>\"></iframe>"
        "<iframe></iframe>"
    ),
    "/frameset": "<iframe src='/course'></iframe>",
    "/course": "<frameset cols='50%,50%'><frame src='/leaf'><frame src='/child'></frameset>",
    "/cross": "<iframe src='https://other.example/leaf'></iframe>",
    "/broken": "<iframe src='/drawing.svg'></iframe><iframe src='/leaf'></iframe><p>After</p>",
    "/drawing.svg": "<svg xmlns='http://www.w3.org/2000/svg'><text>Drawing</text></svg>",
}
CHILD_TREE = f"""\
- iframe "{SITE}/child":
  - button "Child"
  - iframe "{SITE}/leaf":
    - paragraph: Leaf"""
TOP_TREE = f"""\
- heading "Top" [level=1]
{CHILD_TREE}
- paragraph: After"""


def _serve(route: Any) -> None:
    path = urlsplit(route.request.url).path
    content_type = "image/svg+xml" if path.endswith(".svg") else "text/html"
    route.fulfill(body=DOCUMENTS[path], content_type=content_type)


@pytest.fixture
def site_page(browser_page: Any) -> Any:
    browser_page.route("**/*", _serve)
    return browser_page


def _snapshot(page: Any, path: str) -> str:
    page.goto(f"{SITE}{path}")
    return cdp.aria_snapshot(page)


@pytest.fixture
def connected_site(site_page: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    @contextlib.contextmanager
    def connect(*, port: int) -> Iterator[tuple[Any, Any]]:
        yield None, site_page.context

    monkeypatch.setattr(cdp, "connect", connect)
    monkeypatch.setattr(_snap, "resolve_single_port", lambda port: port)
    site_page.goto(f"{SITE}/")


@pytest.mark.usefixtures("connected_site")
def test_snap_stdout_prints_same_origin_frames(capsys: Any) -> None:
    assert main(["snap", "--stdout", "--port", "9500"]) == 0
    assert capsys.readouterr().out == f"{TOP_TREE}\n"


@pytest.mark.usefixtures("connected_site")
@pytest.mark.parametrize(
    ("options", "suffixes"), [([], [".yaml"]), (["--image"], [".png", ".yaml"])]
)
def test_snap_files_include_same_origin_frames(
    capsys: Any, tmp_path: Path, options: list[str], suffixes: list[str]
) -> None:
    command = ["snap", "--port", "9500", "--destination-dir", str(tmp_path), *options]
    assert main(command) == 0
    paths = [Path(line) for line in capsys.readouterr().out.splitlines()]
    assert [path.suffix for path in paths] == suffixes
    assert paths[-1].read_text(encoding="utf-8") == f"{TOP_TREE}\n"


def test_frames_without_own_url_inherit_the_parent_origin(site_page: Any) -> None:
    assert _snapshot(site_page, "/inherited") == (
        '- iframe "about:srcdoc":\n'
        '  - button "Inline"\n'
        f'  - iframe "{SITE}/leaf":\n'
        "    - paragraph: Leaf\n"
        '- iframe "about:blank":'
    )


def test_frameset_document_inside_a_frame_is_expanded(site_page: Any) -> None:
    tree = _snapshot(site_page, "/frameset")
    assert tree.startswith(f'- iframe "{SITE}/course":\n  - iframe "{SITE}/leaf":\n')
    assert '- button "Child"' in tree


def test_cross_origin_frame_stays_annotated(site_page: Any) -> None:
    assert _snapshot(site_page, "/cross") == "- iframe (cross-origin, not captured)"


def test_unreadable_frame_is_marked_and_the_rest_is_kept(
    site_page: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_snapshots, "FRAME_TIMEOUT_MS", 200)
    assert _snapshot(site_page, "/broken") == (
        f'- iframe "{SITE}/drawing.svg" (could not be read, not captured)\n'
        f'- iframe "{SITE}/leaf":\n'
        "  - paragraph: Leaf\n"
        "- paragraph: After"
    )
