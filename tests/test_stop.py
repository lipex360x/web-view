"""`web-view stop` and `cdp.stop_chrome` refuse a port that names no instance.

No test here reaches a Chrome of the machine: the list of instances holds only
fake ones or the ones that the test started.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import sync_playwright

from web_view import cdp
from web_view.cdp import _lifecycle
from web_view.cli import main

from .conftest import FakeInstance, _free_port, browser_executable

LAST_PORT = 65535
REFUSED_PORTS = [0, -1, LAST_PORT + 1, 70000]
UNKNOWN = [FakeInstance(pid=333, port=0), FakeInstance(pid=444, port=0)]


def _reason(port: int, caller: str) -> str:
    if port == 0:
        return f"port 0 means that the port of an instance is not known; {caller} needs a real port"
    return f"{port} is not a port; give a number from 1 to 65535"


def _refusal(port: int) -> str:
    return f"error: {_reason(port, 'web-view stop')}\n"


@pytest.mark.parametrize("instances", [UNKNOWN, []], ids=["unknown-ports", "no-instance"])
@pytest.mark.parametrize("port", REFUSED_PORTS)
def test_stop_refuses_a_port_that_is_not_real(
    fake_cdp: dict[str, Any], capsys: Any, port: int, instances: list[FakeInstance]
) -> None:
    fake_cdp["instances"] = instances
    assert main(["stop", "--port", str(port)]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", _refusal(port))
    assert fake_cdp["stopped"] == []


@pytest.fixture
def ended(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    pids: list[int] = []
    monkeypatch.setattr(os, "kill", lambda pid, _: pids.append(pid))
    return pids


@pytest.mark.parametrize("port", REFUSED_PORTS)
def test_stop_chrome_refuses_a_port_that_is_not_real(
    monkeypatch: pytest.MonkeyPatch, ended: list[int], port: int
) -> None:
    instances = [*UNKNOWN, FakeInstance(pid=555, port=port)]
    monkeypatch.setattr(_lifecycle, "list_cdp_instances", lambda: instances)
    with pytest.raises(ValueError) as refusal:
        cdp.stop_chrome(port=port)
    assert str(refusal.value) == _reason(port, "stop_chrome")
    assert ended == []


@pytest.mark.parametrize("port", [1, LAST_PORT])
def test_stop_chrome_accepts_the_first_and_the_last_port(
    monkeypatch: pytest.MonkeyPatch, ended: list[int], port: int
) -> None:
    instances = [*UNKNOWN, FakeInstance(pid=555, port=port)]
    monkeypatch.setattr(_lifecycle, "list_cdp_instances", lambda: instances)
    assert cdp.stop_chrome(port=port) == 1
    assert ended == [555]


def test_stop_chrome_still_ends_an_instance_by_its_pid(ended: list[int]) -> None:
    assert cdp.stop_chrome(pid=333) == 1
    assert ended == [333]


StartChrome = Callable[[int], "subprocess.Popen[bytes]"]


@pytest.fixture
def start_own_chrome(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[StartChrome]:
    with sync_playwright() as playwright:
        executable = browser_executable(playwright.chromium.executable_path)
    if not Path(executable).is_file():
        pytest.skip("Chrome is unavailable; set WEB_VIEW_TEST_CHROME to its executable")
    started: list[subprocess.Popen[bytes]] = []
    list_every_instance = _lifecycle.list_cdp_instances

    def list_own_instances() -> list[cdp.CdpInstance]:
        pids = [process.pid for process in started]
        return [instance for instance in list_every_instance() if instance.pid in pids]

    def start(port: int) -> subprocess.Popen[bytes]:
        profile = tmp_path_factory.mktemp("profile")
        process = subprocess.Popen(
            [
                executable,
                f"--remote-debugging-port={port}",
                f"--user-data-dir={profile}",
                "--headless=new",
                "--no-first-run",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        started.append(process)
        port_file = profile / "DevToolsActivePort"
        if port == 0:
            assert _lifecycle._poll_until(port_file.is_file, timeout_s=15, sleep_s=0.1)
        else:
            assert cdp.is_cdp_ready(port)
        return process

    monkeypatch.setattr(_lifecycle, "list_cdp_instances", list_own_instances)
    monkeypatch.setattr(cdp, "list_cdp_instances", list_own_instances)
    yield start
    for process in started:
        cdp.stop_chrome(process=process)
        process.wait(timeout=15)


def _is_running(process: subprocess.Popen[bytes]) -> bool:
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        return True
    return False


def test_port_zero_keeps_every_chrome_of_unknown_port(
    start_own_chrome: StartChrome, capsys: Any
) -> None:
    processes = [start_own_chrome(0), start_own_chrome(0)]
    assert [instance.port for instance in cdp.list_cdp_instances()] == [0, 0]
    assert main(["stop", "--port", "0"]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", _refusal(0))
    assert [_is_running(process) for process in processes] == [True, True]


@pytest.mark.parametrize("with_port", [True, False], ids=["with-port", "without-port"])
def test_stop_ends_only_the_chrome_of_a_known_port(
    start_own_chrome: StartChrome, capsys: Any, with_port: bool
) -> None:
    port = _free_port()
    unknown, known = start_own_chrome(0), start_own_chrome(port)
    assert main(["stop", *(["--port", str(port)] if with_port else [])]) == 0
    assert capsys.readouterr().out == f"stopped 1 process(es) on port {port}\n"
    known.wait(timeout=15)
    assert _is_running(unknown)
