"""A snapshot says that a password field is filled, and never what is in it."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Error, TimeoutError

from web_view import cdp
from web_view.cdp import _passwords

from .conftest import run_cli

SITE = "https://site.example"
TYPED = "typed-secret-1"
SIGN_IN = f"""<!doctype html><title>Sign in</title>
<form><label>Email <input type="text" name="email" value="ana@example.com"></label>
<label>Password <input type="password" name="password" value="{TYPED}"></label>
<button>Sign in</button></form>"""
DOCUMENTS = {
    "/login": SIGN_IN,
    "/framed": "<iframe src='/login'></iframe>",
    "/nested": "<iframe src='/framed'></iframe>",
    "/inline": f"<iframe srcdoc='<input type=password title=Password value={TYPED}>'></iframe>",
    "/sandboxed": "<iframe src='/login' sandbox></iframe>",
    "/plain": "<p>Nothing to hide</p>",
}


def _serve(route: Any) -> None:
    body = DOCUMENTS[urlsplit(route.request.url).path]
    route.fulfill(body=body, content_type="text/html")


@pytest.fixture
def site_page(browser_page: Any) -> Any:
    browser_page.route("**/*", _serve)
    return browser_page


def _tree(page: Any, markup: str) -> str:
    page.set_content(markup)
    return cdp.aria_snapshot(page)


@pytest.mark.parametrize(
    "attributes",
    [
        "type=password",
        "type=PASSWORD",
        "type=text autocomplete=current-password",
        "type=text autocomplete=new-password",
        "autocomplete=Current-Password",
    ],
)
def test_the_value_of_a_password_field_is_hidden(browser_page: Any, attributes: str) -> None:
    tree = _tree(browser_page, f"<input {attributes} aria-label=Password value={TYPED}>")
    assert tree == '- textbox "Password": (hidden)'


@pytest.mark.parametrize("value", ["x", "a: b", "two words", "Password", "'\"#", "9" * 200])
def test_the_output_does_not_depend_on_the_password(browser_page: Any, value: str) -> None:
    browser_page.set_content("<input type=password aria-label=Password>")
    browser_page.locator("input").fill(value)
    assert cdp.aria_snapshot(browser_page) == '- textbox "Password": (hidden)'


def test_an_empty_password_field_has_no_value(browser_page: Any) -> None:
    assert _tree(browser_page, "<input type=password aria-label=Password>") == (
        '- textbox "Password"'
    )


def test_a_field_with_a_placeholder_keeps_the_placeholder(browser_page: Any) -> None:
    markup = f"<input type=password aria-label=Password placeholder=Enter value={TYPED}>"
    assert _tree(browser_page, markup) == (
        '- textbox "Password":\n  - /placeholder: Enter\n  - text: (hidden)'
    )


def test_other_fields_and_equal_text_stay(browser_page: Any) -> None:
    tree = _tree(
        browser_page,
        f"<p>{TYPED}</p><input aria-label=Password value={TYPED}>"
        f"<input type=password aria-label=Password value={TYPED}>"
        f"<input autocomplete=username aria-label=User value={TYPED}>"
        f"<textarea aria-label=Note>{TYPED}</textarea>",
    )
    assert tree == (
        f"- paragraph: {TYPED}\n"
        f'- textbox "Password": {TYPED}\n'
        '- textbox "Password": (hidden)\n'
        f'- textbox "User": {TYPED}\n'
        f'- textbox "Note": {TYPED}'
    )


def test_the_name_of_an_element_around_the_field_has_no_password(browser_page: Any) -> None:
    tree = _tree(
        browser_page,
        "<table><tr><td>Password</td>"
        f"<td><input type=password aria-label=Password value={TYPED}></td></tr></table>",
    )
    assert TYPED not in tree
    assert '- row "Password (hidden)"' in tree
    assert '- textbox "Password": (hidden)' in tree


def test_a_field_in_a_shadow_root_is_hidden(browser_page: Any) -> None:
    browser_page.set_content("<div id=host></div>")
    browser_page.evaluate(
        "secret => { document.querySelector('#host').attachShadow({mode: 'open'}).innerHTML ="
        " `<input type=password aria-label=Password value=${secret}>` }",
        TYPED,
    )
    assert cdp.aria_snapshot(browser_page) == '- textbox "Password": (hidden)'


@pytest.mark.parametrize("path", ["/framed", "/nested", "/inline", "/sandboxed"])
def test_a_password_in_a_frame_is_hidden(site_page: Any, path: str) -> None:
    site_page.goto(f"{SITE}{path}")
    tree = cdp.aria_snapshot(site_page)
    assert TYPED not in tree
    assert '- textbox "Password": (hidden)' in tree


def test_dual_snapshot_writes_no_password(site_page: Any, tmp_path: Path) -> None:
    site_page.goto(f"{SITE}/login")
    _, aria_path = cdp.dual_snapshot(site_page, "login", dest_dir=tmp_path)
    tree = aria_path.read_text(encoding="utf-8")
    assert '- textbox "Email": ana@example.com\n- text: Password\n' in tree
    assert '- textbox "Password": (hidden)\n' in tree


def test_the_field_keeps_its_value_after_the_snapshot(site_page: Any) -> None:
    site_page.goto(f"{SITE}/login")
    cdp.aria_snapshot(site_page)
    field = site_page.locator("[name=password]")
    assert field.input_value() == TYPED
    assert field.evaluate("element => element.value") == TYPED


def test_a_failed_snapshot_leaves_the_field_readable(site_page: Any) -> None:
    site_page.goto(f"{SITE}/login")

    def fail() -> str:
        raise Error("the snapshot failed")

    with pytest.raises(Error, match="the snapshot failed"):
        _passwords.without_passwords(site_page, fail)
    assert site_page.locator("[name=password]").input_value() == TYPED


def test_a_page_that_changes_during_the_snapshot_is_read_again(site_page: Any) -> None:
    site_page.goto(f"{SITE}/plain")
    trees: list[str] = []

    def take() -> str:
        if not trees:
            site_page.goto(f"{SITE}/login")
        trees.append(site_page.aria_snapshot())
        return trees[-1]

    assert TYPED not in _passwords.without_passwords(site_page, take)
    assert TYPED in trees[0]


def test_a_page_that_never_settles_is_refused(
    site_page: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_passwords, "SETTLE_TIMEOUT_S", 0.2)

    def take() -> str:
        site_page.goto(f"{SITE}/login")
        return str(site_page.aria_snapshot())

    with pytest.raises(Error, match="cannot hide the passwords of this page"):
        _passwords.without_passwords(site_page, take)


def test_a_password_that_cannot_be_hidden_is_not_returned(
    site_page: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_passwords, "WORLD_PREFIX", "another-name-")
    site_page.goto(f"{SITE}/plain")
    assert cdp.aria_snapshot(site_page) == "- paragraph: Nothing to hide"
    site_page.goto(f"{SITE}/login")
    with pytest.raises(Error, match="cannot hide the passwords of this page"):
        cdp.aria_snapshot(site_page)
    site_page.goto(f"{SITE}/framed")
    assert cdp.aria_snapshot(site_page) == (
        f'- iframe "{SITE}/login" (could not be read, not captured)'
    )


def test_a_page_that_does_not_answer_ends_at_the_timeout(site_page: Any) -> None:
    site_page.goto(f"{SITE}/login")
    site_page.evaluate(
        "() => { setTimeout(() => {"
        " const end = Date.now() + 3000; while (Date.now() < end) {} }, 0) }"
    )
    site_page.set_default_timeout(300)
    with pytest.raises(TimeoutError):
        cdp.aria_snapshot(site_page)


@pytest.mark.parametrize("options", [("--stdout",), ("--stdout", "--no-frames"), (), ("--image",)])
def test_snap_prints_and_writes_no_password(
    chrome_port: int, tmp_path: Path, options: tuple[str, ...]
) -> None:
    document = tmp_path / "login.html"
    document.write_text(SIGN_IN.replace(TYPED, ""), encoding="utf-8")
    port = ("--port", str(chrome_port))
    captures = tmp_path / "captures"
    assert run_cli("navigate", "--url", document.as_uri(), *port).returncode == 0
    target = ("--role", "textbox", "--name", "Password")
    assert run_cli("do", "fill", *port, *target, "--value", TYPED).returncode == 0
    result = run_cli("snap", "x", *port, "--destination-dir", str(captures), *options)
    assert (result.returncode, result.stderr) == (0, "")
    files = sorted(captures.iterdir()) if captures.is_dir() else []
    written = b"".join(path.read_bytes() for path in files)
    output = result.stdout + "".join(
        path.read_text(encoding="utf-8") for path in files if path.suffix == ".yaml"
    )
    assert TYPED not in result.stdout and TYPED.encode() not in written
    assert '- textbox "Email": ana@example.com\n' in output
    assert '- textbox "Password": (hidden)\n' in output
