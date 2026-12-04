"""`jobwatch dev`: the dev page runs on a snapshot copy of the store and watchlist, never the real ones (it refuses to
start pointed at them, and no Store in it opens a file in the real store's folder), with no background work, no
connection off this computer and none of the programs that reach accounts; its page says DEV everywhere; the prod
page alone offers deploys. Made-up data in a temporary folder; launchctl is never run."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobwatch import DEMO_MARK, cli, config, deploy, devmode, timing
from jobwatch.store import PROD_STATE_ENV, Store
from jobwatch.web import serve

from .conftest import TOKEN, request


@pytest.fixture
def real(tmp_path):
    """A made-up "real" setup: a watchlist folder with the files it names, and a store folder elsewhere with jobs and
    the files kept beside it."""
    watch, state = tmp_path / "private" / "watch", tmp_path / "private" / "share"
    (watch / "prep").mkdir(parents=True)
    state.mkdir(parents=True)
    cfg = watch / "jobwatch.yaml"
    cfg.write_text("# my watchlist\ncompanies:\n  - greenhouse:initech\napplicant:\n  state: CO\n"
                   f"state: {state / 'state.db'}\nstories: stories.yaml\nconnections: Connections.csv\n"
                   "prep:\n  sheets: prep\nfetch_every: 8am, 2pm\n")
    (watch / "stories.yaml").write_text("stories: []\n")
    (watch / "Connections.csv").write_text("First Name,Last Name,Company\nPat,Lee,Initech\n")
    (watch / "profile.yaml").write_text("education: []\n")
    (watch / "prep" / "initech.html").write_text("<h1>Initech prep</h1>")
    (watch / "prep" / "drill.mp4").write_bytes(b"x" * 64)
    store = Store(state / "state.db")
    store.add("Initech", "Field Engineer")
    store.close()
    (state / "packages").mkdir(exist_ok=True)
    (state / "packages" / "resume.txt").write_text("a resume")
    (state / "extension-token").write_text("secret")
    (state / "state.db.before-prune").write_bytes(b"old")
    return SimpleNamespace(config=cfg, state=state / "state.db", watch=watch)


def digest(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file() and not p.name.endswith(("-wal", "-shm"))}


@pytest.fixture
def snap(real, tmp_path, monkeypatch):
    monkeypatch.setattr(devmode, "SHEET_FILE_MAX", 32)  # the 64-byte "video" stays behind
    return devmode.snapshot(real.config, tmp_path / "dev", say=lambda s: None)


def test_the_snapshot_copies_the_store_and_the_watchlist_and_leaves_them_alone(real, tmp_path, monkeypatch):
    monkeypatch.setattr(devmode, "SHEET_FILE_MAX", 32)
    before = digest(real.state.parent) | digest(real.watch)
    snap = devmode.snapshot(real.config, tmp_path / "dev", say=lambda s: None)
    assert digest(real.state.parent) | digest(real.watch) == before  # the real files are as they were
    cfg = config.load(snap.config)
    assert cfg.state == snap.state and snap.state.is_relative_to(tmp_path / "dev")
    assert cfg.cache.is_relative_to(tmp_path / "dev") and cfg.stories.is_relative_to(tmp_path / "dev")
    assert cfg.applicant.state == "CO"  # a nested state: is not the store's
    store = Store(snap.state)
    assert [j.title for j, _ in store.jobs(None, include_closed=True)] == ["Field Engineer"]
    store.close()
    beside = snap.state.parent
    assert (beside / "packages" / "resume.txt").read_text() == "a resume"
    assert not (beside / "extension-token").exists() and not (beside / "state.db.before-prune").exists()
    copy = snap.config.parent
    assert {p.name for p in copy.iterdir()} >= {"stories.yaml", "Connections.csv", "profile.yaml", "prep"}
    assert (copy / "prep" / "initech.html").exists() and not (copy / "prep" / "drill.mp4").exists()
    assert json.loads((tmp_path / "dev" / devmode.SNAPSHOT).read_text())["prod_state"] == str(real.state)


def test_dev_refuses_the_real_watchlist_or_a_store_in_the_real_folder(real, snap):
    with pytest.raises(devmode.DevError, match="real watchlist"):
        devmode.check_isolated(real.config, real.config, real.state)
    snap.config.write_text(snap.config.read_text() + f"state: {real.state.parent / 'other.db'}\n")
    with pytest.raises(devmode.DevError, match="real store"):
        devmode.check_isolated(snap.config, real.config, real.state)


def test_serve_dev_will_not_start_on_the_real_store(real, snap, monkeypatch):
    monkeypatch.delenv(PROD_STATE_ENV, raising=False)
    snap.config.write_text(snap.config.read_text().replace(str(snap.state), str(real.state)))
    before = digest(real.state.parent)
    monkeypatch.setattr("jobwatch.web.serve", lambda *a, **k: pytest.fail("served on the real store"))
    with pytest.raises(devmode.DevError, match="real store"):
        devmode.serve_dev(0, where=snap.state.parent.parent)
    assert digest(real.state.parent) == before


def test_a_dev_page_that_refused_to_start_leaves_the_process_not_dev(real, snap, monkeypatch):
    """serve_dev marks the process dev (copymark.reason: nothing is shown) before it checks; a refusal must undo
    that, or whatever runs next in the process (here, the next tests on an xdist worker) is silent for no reason."""
    monkeypatch.delenv(PROD_STATE_ENV, raising=False)
    snap.config.write_text(snap.config.read_text().replace(str(snap.state), str(real.state)))
    with pytest.raises(devmode.DevError, match="real store"):
        devmode.serve_dev(0, where=snap.state.parent.parent)
    assert PROD_STATE_ENV not in os.environ


def test_a_dev_process_opens_no_store_in_the_real_folder(real, snap, monkeypatch):
    monkeypatch.setenv(PROD_STATE_ENV, str(real.state.parent))
    with pytest.raises(ValueError, match="dev page"):
        Store(real.state)
    with pytest.raises(ValueError, match="dev page"):
        Store(real.state, read_only=True)
    Store(snap.state).close()  # its own copy opens


def test_the_snapshot_folder_must_be_apart_from_the_real_data(real):
    with pytest.raises(devmode.DevError, match="apart"):
        devmode.snapshot(real.config, real.state.parent / "dev", say=lambda s: None)


def test_offline_refuses_connections_off_this_computer_and_programs_that_reach_accounts():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    undo = devmode.offline()
    try:
        with pytest.raises(devmode.Blocked, match="offline"):
            socket.create_connection(("192.0.2.10", 443), timeout=1)  # TEST-NET: refused before any packet
        with pytest.raises(OSError):  # callers that catch OSError handle it
            socket.create_connection(("2001:db8::1", 443), timeout=1)
        socket.create_connection(listener.getsockname(), timeout=1).close()  # loopback (the local model) is fine
        for program in ("osascript", "security", "agy", "claude", "terminal-notifier", "curl"):
            with pytest.raises(devmode.Blocked):
                subprocess.run([program, "-h"], capture_output=True)
        assert subprocess.run(["git", "--version"], capture_output=True).returncode == 0
        assert subprocess.run([sys.executable, "-c", "pass"]).returncode == 0
    finally:
        undo()
        listener.close()
    assert not devmode._loopback(("192.0.2.10", 443)) and devmode._loopback(("jobwatch-dev.localhost", 8888))


def test_dev_tailors_on_a_copy_of_resume_kits_files_and_never_scores(real, tmp_path, monkeypatch):
    (real.watch / "variants").mkdir()
    (real.watch / "variants" / "initech.yaml").write_text("extends: base\n")
    (real.watch / "terms.yaml").write_text("terms: {}\n")
    snap = devmode.snapshot(real.config, tmp_path / "dev", say=lambda s: None)
    monkeypatch.setenv("RESUME_KIT_CONTENT", str(real.watch))  # restored after the test
    assert devmode.kit_content(snap) and os.environ["RESUME_KIT_CONTENT"] == str(snap.config.parent)
    assert (snap.config.parent / "variants" / "initech.yaml").exists() and (snap.config.parent / "terms.yaml").exists()
    undo = devmode.offline(kit=True)
    try:
        for argv in (["/kit/resume", "score", "initech"], ["resume", "--content", str(real.watch), "list"],
                     ["resume", "build", "initech", f"--content={real.watch}"]):
            with pytest.raises(devmode.Blocked):
                subprocess.run(argv, capture_output=True)
        with pytest.raises(FileNotFoundError):  # past the guard: only the OS stops it (there's no such program)
            subprocess.run([str(tmp_path / "nowhere" / "resume"), "add-term", "initech", "Kafka"], capture_output=True)
    finally:
        undo()


@pytest.fixture
def role_server(watchlist, web, popped):
    """serve() with a role: (port, server)."""
    servers = []

    def start(role, background=True, note=""):
        watchlist.write_text(watchlist.read_text() + "fetch_every: off\n")
        srv = serve(watchlist, port=0, open_browser=False, token=TOKEN, role=role, background=background, note=note)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return srv.server_address[1], srv
    yield start
    for srv in servers:
        srv.app.refresher.stop(10)
        srv.shutdown()
        srv.server_close()


def test_the_dev_page_has_no_background_work(role_server, monkeypatch):
    kicks = []
    port, srv = role_server("dev", background=False, note="Dev copy · data from Nov 3")
    monkeypatch.setattr(srv.app.scorer, "kick", lambda: kicks.append(1))
    srv.app.score_in_background()
    assert not srv.app.background and kicks == []
    assert srv.app.refresher._thread is None  # no scheduled checks, no mail reading
    status, body = request(port, "GET", "/api/scoring", headers={"X-Jobwatch-Token": TOKEN})
    assert status == 200 and json.loads(body)["enabled"] is False


def test_the_dev_page_says_dev_in_the_tab_the_icon_and_a_strip(role_server):
    port, _ = role_server("dev", background=False, note="Dev copy · data from Nov 3 · outbound calls are off")
    page = request(port, "GET", "/", host=f"jobwatch-dev.localhost:{port}")[1].decode()
    assert "<title>jobwatch (dev)</title>" in page and 'href="/icon-dev.svg"' in page
    assert '<html lang="en" data-role="dev">' in page and 'const ROLE = "dev";' in page
    assert '<div class="devstrip" role="note"><b>DEV</b><span>Dev copy · data from Nov 3' in page
    assert request(port, "GET", "/icon-dev.svg")[1].startswith(b"<svg")


def test_a_page_not_run_as_dev_has_none_of_it(role_server):
    port, _ = role_server("")
    page = request(port, "GET", "/")[1].decode()
    assert "<title>jobwatch</title>" in page and "devstrip\"" not in page and 'const ROLE = "";' in page


def front(port: int) -> str:
    return request(port, "GET", "/")[1].decode()


def test_a_plain_page_beside_a_prod_page_says_it_is_not_the_live_one(role_server, tmp_path, monkeypatch):
    monkeypatch.setenv(deploy.PROD_ENV, str(tmp_path / "jobwatch-prod"))
    (tmp_path / "jobwatch-prod").mkdir()
    port, srv = role_server("")
    page = front(port)
    assert "<title>jobwatch (not live)</title>" in page and 'href="/icon-dev.svg"' in page
    assert '<div class="devstrip" role="note"><b>NOT LIVE</b><span>' in page and f"port {port}</span>" in page
    assert 'const ROLE = "";' in page  # dressed, but no other behaviour changes
    srv.app.banded = False
    assert "devstrip\"" not in front(port)
    prod, _ = role_server("prod")
    assert "<title>jobwatch</title>" in front(prod) and "devstrip\"" not in front(prod)


def test_the_dev_strip_names_its_port(role_server):
    port, _ = role_server("dev", background=False, note="Dev copy · data from Nov 3")
    assert f"Dev copy · data from Nov 3 · port {port}</span>" in front(port)


@pytest.mark.parametrize("demo, name", [(False, "TEST COPY"), (True, "DEMO")])
def test_a_copy_and_a_demo_say_so_unless_asked_not_to(watchlist, tmp_path, demo, name):
    if demo:
        (watchlist.parent / DEMO_MARK).write_text("")
    Store(config.load(watchlist).state).close()
    (tmp_path / "copy").mkdir()
    copy = timing.copy_store(config.load(watchlist).state, tmp_path / "copy" / "state.db")
    for band in (True, False):
        server, _ = timing.serve_here(watchlist, copy, band=band)
        try:
            port = server.server_address[1]
            page = front(port)
            assert (f"<b>{name}</b>" in page and f"port {port}</span>" in page) is band
            assert (f"<title>jobwatch ({name.lower()})</title>" in page) is band
        finally:
            server.shutdown()
            server.server_close()


def test_ui_leaves_the_strip_off_only_when_asked(watchlist, monkeypatch):
    asked = []
    quiet = SimpleNamespace(serve_forever=lambda: None, server_close=lambda: None)
    monkeypatch.setattr("jobwatch.web.serve", lambda *a, **kw: asked.append(kw["band"]) or quiet)
    cli.main(["-c", str(watchlist), "ui", "--no-browser"])
    cli.main(["-c", str(watchlist), "ui", "--no-browser", "--no-band"])
    assert asked == [True, False]


def fake_status(behind):
    return lambda tree, target=deploy.REF, fetch=True: deploy.Status(
        tree, "a" * 40, "Start the watcher", target, "b" * 40, behind)


def test_only_the_prod_page_offers_updates(role_server, monkeypatch):
    monkeypatch.setattr(deploy, "status", fake_status(["Show pay on the card", "Add the Globex board"]))
    monkeypatch.setattr("jobwatch.web.App._fetch_quietly", lambda self, tree: None)
    prod, _ = role_server("prod")
    got = json.loads(request(prod, "GET", "/api/deploy", headers={"X-Jobwatch-Token": TOKEN})[1])
    assert got["behind"] == 2 and got["changes"][0] == "Show pay on the card" and got["commit"] == "aaaaaaa"
    dev, _ = role_server("dev", background=False)
    assert json.loads(request(dev, "GET", "/api/deploy", headers={"X-Jobwatch-Token": TOKEN})[1]) == {"role": "dev"}
    status, body = request(dev, "POST", "/api/deploy", body={}, headers={"X-Jobwatch-Token": TOKEN})
    assert status == 409 and "only the prod page" in json.loads(body)["error"]


def test_the_prod_page_is_used_only_when_it_says_the_person_is_there(role_server):
    port, srv = role_server("prod")
    used = deploy.used_file(config.load(srv.app.path).state)
    token = {"X-Jobwatch-Token": TOKEN}
    # what an open tab polls, and what scripts and agents read, is not use
    for path in ("/api/settings", "/api/activity?notable=1&limit=50&since=0", "/api/scoring", "/api/checked"):
        assert request(port, "GET", path, headers=token)[0] == 200
    assert not used.exists()
    assert request(port, "POST", "/api/used", body={})[0] == 403 and not used.exists()  # not without the page's token
    assert request(port, "POST", "/api/used", body={}, headers=token)[0] == 200
    assert used.exists()
    used.unlink()
    other, _ = role_server("")
    assert request(other, "POST", "/api/used", body={}, headers=token)[0] == 200
    assert not used.exists()


def test_the_dev_job_runs_the_tree_given_on_the_snapshot(tmp_path):
    tree = tmp_path / "worktree"
    d = devmode.definition(tree, 8888, where=tmp_path / "dev")
    assert d["Label"] == "io.github.jobwatch.ui-dev" and d["WorkingDirectory"] == str(tree)
    assert d["ProgramArguments"][1:] == ["-m", "jobwatch.cli", "dev", "--serve", "--port", "8888"]
    assert d["EnvironmentVariables"]["PYTHONPATH"] == str(tree)
    assert d["EnvironmentVariables"][devmode.HOME_ENV] == str(tmp_path / "dev")
    assert d["KeepAlive"] and d["RunAtLoad"]
    assert devmode.definition(tree, 8899, online=True)["ProgramArguments"][-3:] == ["--port", "8899", "--online"]
    (tree / ".venv" / "bin").mkdir(parents=True)
    (tree / ".venv" / "bin" / "python").write_text("")
    assert devmode.definition(tree)["ProgramArguments"][0] == str(tree / ".venv" / "bin" / "python")
