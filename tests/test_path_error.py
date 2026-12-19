"""A path that an option names and that cannot be used prints one error line."""

from __future__ import annotations

import argparse
import errno
import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NoReturn

import pytest

from web_view import cdp, skill_installer
from web_view.cdp import _files, _lifecycle
from web_view.cli import _build_parser, main

from .conftest import FakeInstance, _free_port, make_fake_page, run_cli

PAGE = "<!doctype html><title>Report</title><h1>Report</h1>"
NO_SPACE = OSError(errno.ENOSPC, "No space left on device")
NOT_A_DIRECTORY = f"[Errno {errno.ENOTDIR}] {os.strerror(errno.ENOTDIR)}"
EXISTS = f"[Errno {errno.EEXIST}] {os.strerror(errno.EEXIST)}"
IS_A_DIRECTORY = f"[Errno {errno.EISDIR}] {os.strerror(errno.EISDIR)}"
MISSING = f"[Errno {errno.ENOENT}] {os.strerror(errno.ENOENT)}"
DENIED = f"[Errno {errno.EACCES}] {os.strerror(errno.EACCES)}"
PATH_OPTIONS: dict[str, tuple[str, ...]] = {
    "start --user-data-dir": ("cannot write to",),
    "snap --destination-dir": ("cannot write to",),
    "eval --js-file": ("cannot read",),
    "perf --trace": ("cannot write", "--reload"),
    "download --out": ("cannot write", "--url", "https://example.com/"),
    "do upload --file": ("cannot read", "--selector", "input"),
    "install skill --target": ("cannot write to",),
}
OTHER_OPTIONS = {
    "--argument",
    "--before",
    "--from",
    "--frame",
    "--height",
    "--js",
    "--keys",
    "--limit",
    "--max-chars",
    "--name",
    "--padding",
    "--port",
    "--region",
    "--role",
    "--selector",
    "--since",
    "--tab",
    "--text",
    "--text-limit",
    "--timeout",
    "--to",
    "--url",
    "--url-contains",
    "--value",
    "--viewport",
    "--width",
    "--window-size",
}


def _value_options(parser: argparse.ArgumentParser, *names: str) -> Iterator[tuple[str, str]]:
    """Give each option that takes a free value, with its command."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                yield from _value_options(child, *names, name)
        elif action.option_strings and action.nargs != 0 and action.choices is None:
            yield " ".join(names), action.option_strings[0]


@pytest.fixture
def files(tmp_path: Path) -> Path:
    """Hold a page, a file, a directory, and a script that is not UTF-8."""
    folder = tmp_path / "files"
    (folder / "a-directory").mkdir(parents=True)
    (folder / "a-file.txt").write_text("text", encoding="utf-8")
    (folder / "not-utf8.js").write_bytes(b"\xff\xfe bad")
    (folder / "page.html").write_text(PAGE, encoding="utf-8")
    return folder.resolve()


@pytest.fixture
def one_tab(fake_cdp: dict[str, Any]) -> dict[str, Any]:
    fake_cdp["instances"] = [FakeInstance(pid=1, port=9500)]
    fake_cdp["pages"] = [make_fake_page(page_url="https://example.com/", aria_text="- text: a")]
    return fake_cdp


@pytest.fixture
def port(chrome_port: int, files: Path, capsys: Any) -> str:
    address = (files / "page.html").as_uri()
    assert main(["navigate", "--url", address, "--port", str(chrome_port)]) == 0
    capsys.readouterr()
    return str(chrome_port)


def _tree(folder: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(folder)): path.read_bytes() if path.is_file() else b""
        for path in folder.rglob("*")
    }


def _assert_one_line(tmp_path: Path, *tokens: str, line: str) -> None:
    """Run the command as a user does. It prints `line`, logs it, and changes no file."""
    log = tmp_path / "usage.jsonl"
    before = _tree(tmp_path / "files")
    result = run_cli(*tokens, log=log)
    assert (result.returncode, result.stdout, result.stderr) == (1, "", f"{line}\n")
    assert json.loads(log.read_text(encoding="utf-8"))["error"] == line[:200]
    assert _tree(tmp_path / "files") == before


def _raise(error: Exception) -> Any:
    def fail(*_: Any, **_options: Any) -> NoReturn:
        raise error

    return fail


def test_every_option_that_takes_a_value_is_known_as_a_path_or_not() -> None:
    options = set(_value_options(_build_parser()))
    paths = {tuple(name.rsplit(" ", 1)) for name in PATH_OPTIONS}
    assert paths <= options
    assert {name for command, name in options - paths} == OTHER_OPTIONS


@pytest.mark.usefixtures("one_tab")
@pytest.mark.parametrize("name", [name for name in PATH_OPTIONS if name != "perf --trace"])
def test_every_path_option_prints_its_name_the_path_and_the_reason(
    files: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any, name: str
) -> None:
    monkeypatch.setattr(_files, "fetch_resource", lambda *_: (200, b"content"))
    monkeypatch.setattr(cdp, "download_resource", _files.download_resource)
    words, *others = PATH_OPTIONS[name]
    command, option = name.rsplit(" ", 1)
    below = files / "a-file.txt" / "below"
    path = below / "deeper"
    assert main([*command.split(), *others, option, str(path)]) == 1
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err.startswith(f"error: {words} {option} '{path}': {NOT_A_DIRECTORY}: '{below}")
    assert printed.err.count("\n") == 1


def test_a_script_that_is_not_utf8(port: str, files: Path, tmp_path: Path) -> None:
    script = files / "not-utf8.js"
    line = f"error: cannot read --js-file '{script}': the file is not UTF-8 text"
    _assert_one_line(tmp_path, "eval", "--port", port, "--js-file", str(script), line=line)


def test_a_script_that_does_not_exist_keeps_its_line(
    port: str, files: Path, tmp_path: Path
) -> None:
    script = files / "no-such-file.js"
    line = f"error: cannot read --js-file '{script}': {MISSING}: '{script}'"
    _assert_one_line(tmp_path, "eval", "--port", port, "--js-file", str(script), line=line)


@pytest.mark.parametrize("image", [(), ("--image",)], ids=["yaml", "image"])
def test_snap_where_no_directory_can_be_made(
    port: str, files: Path, tmp_path: Path, image: tuple[str, ...]
) -> None:
    place = files / "a-file.txt" / "captures"
    line = f"error: cannot write to --destination-dir '{place}': {NOT_A_DIRECTORY}: '{place}'"
    command = ("snap", "--port", port, *image, "--destination-dir", str(place))
    _assert_one_line(tmp_path, *command, line=line)


@pytest.mark.parametrize("image", [(), ("--image",)], ids=["yaml", "image"])
def test_snap_into_a_file(port: str, files: Path, tmp_path: Path, image: tuple[str, ...]) -> None:
    place = files / "a-file.txt"
    line = f"error: cannot write to --destination-dir '{place}': {EXISTS}: '{place}'"
    command = ("snap", "--port", port, *image, "--destination-dir", str(place))
    _assert_one_line(tmp_path, *command, line=line)


def test_download_where_no_directory_can_be_made(port: str, files: Path, tmp_path: Path) -> None:
    place = files / "a-file.txt" / "below" / "page.html"
    line = f"error: cannot write --out '{place}': {NOT_A_DIRECTORY}: '{place.parent}'"
    command = ("download", "--port", port, "--url", f"http://127.0.0.1:{port}/json/version")
    _assert_one_line(tmp_path, *command, "--out", str(place), line=line)


def test_download_onto_a_directory(port: str, files: Path, tmp_path: Path) -> None:
    place = files / "a-directory"
    line = f"error: cannot write --out '{place}': {IS_A_DIRECTORY}: '{place}'"
    command = ("download", "--port", port, "--url", f"http://127.0.0.1:{port}/json/version")
    _assert_one_line(tmp_path, *command, "--out", str(place), line=line)


def test_perf_where_the_trace_cannot_be_written(port: str, files: Path, tmp_path: Path) -> None:
    place = files / "a-file.txt" / "below"
    line = f"error: cannot write --trace '{place}': {NOT_A_DIRECTORY}: '{place}'"
    _assert_one_line(tmp_path, "perf", "--reload", "--trace", str(place), "--port", port, line=line)


def test_paths_that_can_be_used(port: str, files: Path) -> None:
    out = files / "new" / "version.json"
    address = f"http://127.0.0.1:{port}/json/version"
    trace = files / "trace.json"
    captures = files / "captures"
    for command in (
        ("download", "--url", address, "--out", str(out)),
        ("snap", "--image", "--destination-dir", str(captures)),
        ("snap", "--destination-dir", str(captures)),
        ("perf", "--reload", "--trace", str(trace)),
    ):
        result = run_cli(*command, "--port", port)
        assert (result.returncode, result.stderr) == (0, "")
    assert "Browser" in json.loads(out.read_text(encoding="utf-8"))
    assert json.loads(trace.read_text(encoding="utf-8"))["traceEvents"]
    names = ["01-snap.aria.yaml", "01-snap.png", "02-snap.aria.yaml"]
    assert sorted(path.name for path in captures.iterdir()) == names


@pytest.mark.usefixtures("one_tab")
def test_a_relative_path_is_printed_as_it_was_resolved(
    files: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.chdir(files)
    assert main(["snap", "--destination-dir", "a-file.txt"]) == 1
    assert f"--destination-dir '{files / 'a-file.txt'}': " in capsys.readouterr().err
    assert main(["eval", "--js-file", "not-utf8.js"]) == 1
    assert f"--js-file '{files / 'not-utf8.js'}': " in capsys.readouterr().err
    assert main(["do", "upload", "--selector", "input", "--file", "missing.txt"]) == 1
    assert f"--file '{files / 'missing.txt'}': " in capsys.readouterr().err


@pytest.mark.usefixtures("one_tab")
@pytest.mark.parametrize(
    "command",
    [
        ("start", "--user-data-dir"),
        ("snap", "--destination-dir"),
        ("eval", "--js-file"),
        ("download", "--url", "https://example.com/", "--out"),
        ("install", "skill", "--target"),
    ],
    ids=lambda command: command[0],
)
def test_the_home_of_a_user_that_does_not_exist(capsys: Any, command: tuple[str, ...]) -> None:
    assert main([*command, "~no-such-user-4711/place"]) == 1
    printed = capsys.readouterr()
    assert printed.out == ""
    assert f"{command[-1]} '~no-such-user-4711/place': " in printed.err
    assert printed.err.startswith("error: cannot ") and printed.err.count("\n") == 1


@pytest.mark.usefixtures("one_tab")
@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a plain user")
def test_files_and_directories_without_permission(files: Path, capsys: Any) -> None:
    secret = files / "a-file.txt"
    closed = files / "a-directory"
    secret.chmod(0)
    closed.chmod(0o555)
    try:
        assert main(["do", "upload", "--selector", "input", "--file", str(secret)]) == 1
        upload = capsys.readouterr().err
        assert main(["start", "--user-data-dir", str(closed)]) == 1
        start = capsys.readouterr().err
    finally:
        secret.chmod(0o600)
        closed.chmod(0o755)
    assert upload == f"error: cannot read --file '{secret}': {DENIED}: '{secret}'\n"
    assert start == f"error: cannot write to --user-data-dir '{closed}': {DENIED}: '{closed}'\n"


class _FullDisk:
    """A file that takes half of what is written and then reports a full disk."""

    def __init__(self, handle: Any) -> None:
        self._handle = handle

    def __enter__(self) -> _FullDisk:
        return self

    def __exit__(self, *_: object) -> None:
        self._handle.close()

    def write(self, content: Any) -> NoReturn:
        self._handle.write(content[: len(content) // 2])
        raise NO_SPACE


@pytest.fixture
def full_disk(monkeypatch: pytest.MonkeyPatch) -> None:
    original = Path.open

    def fake_open(path: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        handle = original(path, mode, *args, **kwargs)
        return _FullDisk(handle) if "w" in mode else handle

    monkeypatch.setattr(Path, "open", fake_open)


@pytest.mark.usefixtures("full_disk")
def test_a_download_leaves_no_part_of_a_file(tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    response = SimpleNamespace(status=200, body=lambda: b"content")
    context = SimpleNamespace(request=SimpleNamespace(get=lambda _: response))
    with pytest.raises(OSError, match="No space left"):
        cdp.download_resource(context, "https://example.com/", out)
    assert not out.exists()


@pytest.mark.usefixtures("full_disk")
def test_a_pair_of_captures_leaves_no_file(tmp_path: Path, browser_page: Any) -> None:
    browser_page.set_content(PAGE)
    with pytest.raises(OSError, match="No space left"):
        cdp.dual_snapshot(browser_page, "page", dest_dir=tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.usefixtures("one_tab")
def test_install_that_fails_keeps_the_files_as_they_were(files: Path, capsys: Any) -> None:
    installed = files / "web-view"
    installed.mkdir()
    (installed / "SKILL.md").write_text("user version", encoding="utf-8")
    (installed / "agents").write_text("a file", encoding="utf-8")
    before = _tree(files)
    assert main(["install", "skill", "--target", str(files), "--force"]) == 1
    printed = capsys.readouterr()
    assert printed.err.startswith(f"error: cannot write to --target '{files}': [Errno ")
    assert _tree(files) == before


@pytest.mark.parametrize("force", [True, False])
def test_install_on_a_full_disk_keeps_the_files_as_they_were(
    files: Path, monkeypatch: pytest.MonkeyPatch, force: bool
) -> None:
    if force:
        skill_installer.install_skill(agent="codex", scope="global", target=files)
        (files / "web-view" / "SKILL.md").write_text("user version", encoding="utf-8")
    before = {name: data for name, data in _tree(files).items() if data}
    original = skill_installer.write_whole

    def fail_at_the_second(destination: Path, content: str) -> None:
        if destination.name != "SKILL.md":
            raise NO_SPACE
        original(destination, content)

    monkeypatch.setattr(skill_installer, "write_whole", fail_at_the_second)
    with pytest.raises(OSError, match="No space left"):
        skill_installer.install_skill(agent="codex", scope="global", target=files, force=force)
    assert {name: data for name, data in _tree(files).items() if data} == before


def test_install_that_cannot_make_a_backup_keeps_the_files(
    files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    skill_installer.install_skill(agent="codex", scope="global", target=files)
    before = _tree(files)

    def fail(_: Path, backup: Path) -> NoReturn:
        backup.write_text("a part", encoding="utf-8")
        raise NO_SPACE

    monkeypatch.setattr(skill_installer.shutil, "copy2", fail)
    with pytest.raises(OSError, match="No space left"):
        skill_installer.install_skill(agent="codex", scope="global", target=files, force=True)
    assert _tree(files) == before


def test_install_keeps_its_line_for_a_skill_that_is_already_there(files: Path, capsys: Any) -> None:
    assert main(["install", "skill", "--target", str(files)]) == 0
    capsys.readouterr()
    assert main(["install", "skill", "--target", str(files)]) == 1
    line = f"Skill installation failed: {files}/web-view/SKILL.md already exists (use --force"
    assert capsys.readouterr().err.startswith(line)


@pytest.mark.parametrize(
    ("command", "function"),
    [
        (("snap", "--destination-dir", "captures"), "aria_snapshot"),
        (("snap", "--image", "--destination-dir", "captures"), "dual_snapshot"),
        (("download", "--url", "https://example.com/", "--out", "out"), "download_resource"),
        (("start", "--user-data-dir", "profile"), "start_chrome"),
    ],
    ids=["snap", "snap-image", "download", "start"],
)
def test_an_error_of_another_kind_is_not_a_mistake_of_use(
    one_tab: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: tuple[str, ...],
    function: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cdp, function, _raise(LookupError("a defect")))
    with pytest.raises(LookupError, match="a defect"):
        main([*command])


def test_an_error_of_another_kind_prints_its_traceback(tmp_path: Path) -> None:
    script = (
        "import sys; from web_view import cdp; from web_view.cli import main\n"
        "def fail(**_): raise RuntimeError('a defect')\n"
        "cdp.start_chrome = fail\n"
        "sys.exit(main(['start', '--port', '9500', '--user-data-dir', sys.argv[1]]))"
    )
    command = [sys.executable, "-c", script, str(tmp_path / "profile")]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    assert result.returncode == 1
    assert result.stderr.startswith("Traceback (most recent call last):")
    assert result.stderr.endswith("RuntimeError: a defect\n")


@pytest.fixture
def running_chrome(tmp_path: Path) -> Iterator[tuple[int, Path]]:
    try:
        _lifecycle._resolve_chrome_binary()
    except RuntimeError:
        pytest.skip("Chrome is unavailable")
    running = _free_port()
    profile = (tmp_path / "profile").resolve()
    process = cdp.start_chrome(port=running, user_data_dir=profile, headless=True)
    try:
        yield running, profile
    finally:
        cdp.stop_chrome(process=process)
        process.wait(timeout=15)


def test_start_with_the_profile_of_a_running_chrome(
    running_chrome: tuple[int, Path], tmp_path: Path
) -> None:
    running, profile = running_chrome
    (tmp_path / "files").mkdir()
    second = _free_port()
    line = (
        f"error: Chrome on port {second} did not answer in 15 seconds; "
        f"another Chrome may use the profile directory '{profile}'"
    )
    command = ("start", "--port", str(second), "--user-data-dir", str(profile), "--headless")
    _assert_one_line(tmp_path, *command, line=line)
    assert [item for item in cdp.list_cdp_instances() if item.port == second] == []
    assert cdp.is_cdp_ready(running, timeout_s=2)


@pytest.mark.skipif(sys.platform == "win32", reason="uses a shell script")
def test_start_leaves_no_process_when_the_browser_ignores_the_request_to_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = tmp_path / "browser"
    identifiers = tmp_path / "identifiers"
    binary.write_text(
        "#!/bin/sh\ntrap '' TERM\nsleep 60 &\n"
        f"echo $$ $! > '{identifiers}'\nwhile true; do sleep 1; done\n",
        encoding="utf-8",
    )
    binary.chmod(0o755)

    def never_ready(port: int, *, timeout_s: int = 15) -> bool:
        deadline = time.monotonic() + 10
        while timeout_s > 1 and not identifiers.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        return False

    monkeypatch.setattr(_lifecycle, "is_cdp_ready", never_ready)
    monkeypatch.setattr(_lifecycle, "_STOP_SECONDS", 0.5)
    with pytest.raises(RuntimeError, match="did not answer in 15 seconds"):
        cdp.start_chrome(port=9599, user_data_dir=tmp_path, binary=str(binary))
    time.sleep(0.2)
    for identifier in identifiers.read_text(encoding="utf-8").split():
        state = subprocess.run(
            ["ps", "-o", "stat=", "-p", identifier], capture_output=True, text=True
        ).stdout.strip()
        assert state == "" or state.startswith("Z")
