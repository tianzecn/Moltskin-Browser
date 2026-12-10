"""Verify that the one-click manager only reuses its own local service."""

import json
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest

pytest.importorskip("fcntl")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chromium import open_panel


@pytest.mark.parametrize(("legacy", "expected"), [
    ("absent", "manager-desktop"),
    ("closed", "manager-browser"),
    ("tabbed", "manager-desktop"),
    ("app", "manager-browser"),
])
def test_desktop_window_launch_and_reuse(tmp_path, monkeypatch, legacy, expected):
    port = 18765
    app_switch = f"--app=http://127.0.0.1:{port}/#/windows"
    previous = tmp_path / "manager-browser"
    (tmp_path / "manager-port").write_text(str(port))
    if legacy != "absent":
        previous.mkdir()
    owners = {}

    def mark_open(folder, pid):
        (folder / "SingletonLock").symlink_to(f"{socket.gethostname()}-{pid}")
        owners[folder] = pid

    if legacy in {"tabbed", "app"}:
        mark_open(previous, 1001)
    launches, activations, prepared = [], [], []

    def prepare(binary, directory):
        with (directory / "panel.lock").open() as contender, pytest.raises(BlockingIOError):
            open_panel.fcntl.flock(contender, open_panel.fcntl.LOCK_EX | open_panel.fcntl.LOCK_NB)
        prepared.append(binary)
        return binary

    def launch(args, **kwargs):
        launches.append(args)
        directory = Path(next(arg.removeprefix("--user-data-dir=") for arg in args if arg.startswith("--user-data-dir=")))
        mark_open(directory, 1002)
        return SimpleNamespace(poll=lambda: None)

    def run(args, **kwargs):
        if args[0] == "ps":
            desktop = legacy == "app" or owners.get(previous) == 1002
            return SimpleNamespace(returncode=0, stdout="Chromium " + (app_switch if desktop else "chrome://moltskin/"))
        assert args[0] == "/usr/bin/osascript"
        activations.append(int(args[-2]))
        return SimpleNamespace(returncode=0, stdout="yes")

    monkeypatch.setattr(open_panel.sys, "platform", "darwin")
    monkeypatch.setattr(open_panel, "ensure_service", lambda *args: None)
    monkeypatch.setattr(open_panel.macos_bundle, "ensure_panel_app", prepare)
    monkeypatch.setattr(open_panel.native, "probe", lambda *args, **kwargs: ("/test/Chromium", "1"))
    monkeypatch.setattr(open_panel.native, "chromium_owns_directory", lambda directory: directory in owners)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "Popen", launch)
    open_panel.open_manager(port, tmp_path)
    open_panel.open_manager(port, tmp_path)

    assert len(prepared) == (0 if legacy in {"app", "tabbed"} else 1)
    if legacy == "app":
        assert not launches and activations == [1001, 1001]
    else:
        assert len(launches) == 1 and activations == [1002]
        assert launches[0][-1] == app_switch
        assert f"--user-data-dir={tmp_path / expected}" in launches[0]
    if legacy == "tabbed":
        assert owners[previous] == 1001
        # On the next cold start, keep the desktop's own local UI preferences.
        for folder in list(owners):
            (folder / "SingletonLock").unlink()
        owners.clear()
        open_panel.open_manager(port, tmp_path)
        assert f"--user-data-dir={tmp_path / 'manager-desktop'}" in launches[-1]


@pytest.mark.parametrize("direct_launch", [False, True], ids=["window-closed", "dock-launch"])
def test_active_manager_uses_existing_bundle(tmp_path, monkeypatch, direct_launch):
    port = 18765
    profile = tmp_path / "manager-desktop"
    profile.mkdir()
    executable = tmp_path / "Moltskin.app/Contents/MacOS/Chromium"
    executable.parent.mkdir(parents=True)
    executable.touch()
    monkeypatch.setattr(open_panel.sys, "platform", "darwin")
    monkeypatch.setattr(open_panel, "ensure_service", lambda *args: None)
    monkeypatch.setattr(open_panel, "manager_pid", lambda *args: None if direct_launch else "901")
    monkeypatch.setattr(open_panel.native.host_platform, "resolve_chromium_binary", lambda _: executable)
    monkeypatch.setattr(open_panel.native, "chromium_owns_directory", lambda candidate: candidate == profile)
    monkeypatch.setattr(open_panel.native, "probe", lambda *a, **kw: pytest.fail("probed replacement"))
    monkeypatch.setattr(open_panel.macos_bundle, "ensure_panel_app", lambda *a: pytest.fail("changed live bundle"))
    def list_or_activate(args, **kwargs):
        if direct_launch:
            assert args == ["/bin/ps", "-axww", "-o", "comm="]
            return SimpleNamespace(returncode=0, stdout=str(executable))
        assert args[0] == "/usr/bin/osascript"
        return SimpleNamespace(returncode=0, stdout="no")

    monkeypatch.setattr(subprocess, "run", list_or_activate)
    launches = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: launches.append(args))
    open_panel.open_manager(port, tmp_path)
    assert len(launches) == 1
    assert launches[0][0] == str(executable)
    assert f"--app=http://127.0.0.1:{port}/#/windows" in launches[0]


def test_start_and_reuse_service(tmp_path, monkeypatch):
    with socket.socket() as available:
        available.bind(("127.0.0.1", 0))
        port = available.getsockname()[1]
    children = []
    popen = subprocess.Popen

    def capture(*args, **kwargs):
        proc = popen(*args, **kwargs)
        children.append(proc)
        return proc

    monkeypatch.setattr(subprocess, "Popen", capture)
    try:
        with (tmp_path / "service.log").open("w") as log:
            open_panel.ensure_service(port, tmp_path, log)
            open_panel.ensure_service(port, tmp_path, log)
        assert len(children) == 1
        assert open_panel.service_matches(port, tmp_path)
        wrong_data = tmp_path / "another-installation"
        wrong_data.mkdir()
        (wrong_data / "api.token").write_text("unrelated-token")
        assert not open_panel.service_matches(port, wrong_data)
    finally:
        for child in children:
            child.terminate()
            child.wait(timeout=10)


def test_upgrade_replaces_service_left_running_by_another_version(tmp_path, monkeypatch):
    """After an upgrade the old version's service must not keep serving the new app's panel."""
    with socket.socket() as available:
        available.bind(("127.0.0.1", 0))
        port = available.getsockname()[1]
    children = []
    popen = subprocess.Popen

    def capture(*args, **kwargs):
        proc = popen(*args, **kwargs)
        children.append(proc)
        return proc

    monkeypatch.setattr(subprocess, "Popen", capture)
    try:
        with (tmp_path / "service.log").open("w") as log:
            open_panel.ensure_service(port, tmp_path, log)
            assert not open_panel.replace_outdated_service(port, tmp_path)
            assert children[0].poll() is None

            monkeypatch.setattr(open_panel, "__version__", "99.0.0-next")
            assert open_panel.replace_outdated_service(port, tmp_path)
            children[0].wait(timeout=10)
            assert not open_panel.service_matches(port, tmp_path)

            open_panel.ensure_service(port, tmp_path, log)
        assert len(children) == 2
        assert children[1].poll() is None
        assert open_panel.service_matches(port, tmp_path)
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=10)


def test_open_manager_replaces_outdated_service_before_reusing_it(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(open_panel, "_service_health", lambda port, data: {"status": "ok", "version": "0.12.0-beta"})
    monkeypatch.setattr(open_panel, "quit_manager", lambda port, data: calls.append(("quit", port)))
    monkeypatch.setattr(open_panel, "_port_is_free", lambda port: True)

    def stop_after_service(port, data, log):
        calls.append(("ensure", port))
        raise RuntimeError("stop here")

    monkeypatch.setattr(open_panel, "ensure_service", stop_after_service)
    with pytest.raises(RuntimeError, match="stop here"):
        open_panel.open_manager(8765, tmp_path)
    assert calls == [("quit", 8765), ("ensure", 8765)]


def test_same_version_or_foreign_service_is_never_stopped(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(open_panel, "quit_manager", lambda port, data: calls.append(port))
    monkeypatch.setattr(open_panel, "_service_health", lambda port, data: {"status": "ok", "version": open_panel.__version__})
    assert not open_panel.replace_outdated_service(8765, tmp_path)
    monkeypatch.setattr(open_panel, "_service_health", lambda port, data: None)
    assert not open_panel.replace_outdated_service(8765, tmp_path)
    assert calls == []


def test_unrelated_port_never_receives_api_token(tmp_path):
    token = "test-token-only-known-to-the-launcher"
    (tmp_path / "api.token").write_text(token)
    requests = []

    class OtherApp(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.path, str(self.headers)))
            body = json.dumps({"status": "ok", "panel_proof": "0" * 64}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), OtherApp) as other:
        serving = Thread(target=other.serve_forever, daemon=True)
        serving.start()
        try:
            with (tmp_path / "service.log").open("w") as log, pytest.raises(RuntimeError, match="occupied"):
                open_panel.ensure_service(other.server_port, tmp_path, log)
        finally:
            other.shutdown()
            serving.join()
    assert requests
    for target, headers in requests:
        assert target.startswith("/api/v1/health?panel_challenge=")
        assert "Authorization" not in headers
        assert token not in headers and token not in target
