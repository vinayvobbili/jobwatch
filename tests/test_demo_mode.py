"""Demo mode (jobwatch/demo): a throwaway folder of made-up data, a model that is a fixed answer, nothing leaving the
page, and the page's two calls. A mistake here costs the person's own data, so that is what is checked."""

import os
import re
import socket
from importlib import resources

import pytest

from jobwatch import DEMO_MARK, chat, config, devmode
from jobwatch.demo import guard, session
from jobwatch.store import PROD_STATE_ENV, Store
from jobwatch.web import page

from .conftest import TOKEN, request

OK = {"X-Jobwatch-Token": TOKEN}


def test_the_demo_keeps_everything_in_its_own_folder_and_clears_it_away(tmp_path):
    cfg_path = session.make(tmp_path)
    folder = cfg_path.parent
    cfg = config.load(cfg_path)
    for path in (cfg.state, cfg.cache, cfg.resume, cfg.stories, cfg.prep.sheets, cfg.connections):
        assert path.resolve().is_relative_to(folder.resolve()), path
    assert not cfg.state.resolve().is_relative_to(config.DEFAULT_STATE.parent.resolve())
    assert (folder / DEMO_MARK).is_file() and cfg.fetch_every is None
    store = Store(cfg.state, read_only=True)
    try:
        assert len(store.jobs(include_closed=True)) > 10 and len(store.applications()) > 10
    finally:
        store.close()
    session.remove(cfg_path)
    assert not tmp_path.exists() or not any(tmp_path.iterdir())


def test_remove_only_clears_a_folder_the_demo_made(tmp_path):
    stranger = tmp_path / f"{session.PREFIX}x" / "demo"
    stranger.mkdir(parents=True)
    (stranger / "jobwatch.yaml").write_text("companies: []\n")
    session.remove(stranger / "jobwatch.yaml")  # no demo mark: someone else's folder
    assert (stranger / "jobwatch.yaml").is_file()


def test_the_guards_refuse_every_connection_but_the_pages_and_answer_with_a_fixed_text(tmp_path, monkeypatch):
    monkeypatch.setenv(PROD_STATE_ENV, str(tmp_path / "real"))
    monkeypatch.setenv("JOBWATCH_CONFIG", "x")
    monkeypatch.setenv("JOBWATCH_CACHE", "x")
    real_reply, real_check = chat.reply, chat.check
    undo = guard.apply(tmp_path / "demo", 8797)
    try:
        for host, port in (("127.0.0.1", 8010), ("93.184.216.34", 443)):  # the local model, the web
            with pytest.raises(devmode.Blocked), socket.socket() as s:
                s.connect((host, port))
        said = "".join(p for p in chat.reply("local", "", []) if isinstance(p, str))
        assert "Acme" in said
        assert os.environ["JOBWATCH_CONFIG"].startswith(str((tmp_path / "demo").resolve()))
        assert os.environ[PROD_STATE_ENV] == str(tmp_path / "real")  # the real store's folder stays the one told
    finally:
        undo()
    assert chat.reply is real_reply and chat.check is real_check


def test_the_page_has_the_exit_button_and_tour_only_in_demo():
    plain, demo = page("t", "", ("DEMO", "Made-up demo data"), demo=False), page("t", "", ("DEMO", "x"), demo=True)
    assert b'id="exitDemo"' in demo and b'data-demo="on"' in demo
    assert b'id="exitDemo"' not in plain and b'data-demo="on"' not in plain


def test_the_demo_calls_are_refused_where_they_make_no_sense(server):
    assert request(server, "POST", "/api/demo/exit", {}, OK)[0] == 409  # not a demo page


def test_every_tour_step_list_is_for_a_tab_of_the_page():
    steps = resources.files("jobwatch").joinpath("static/page/tour-steps.js").read_text(encoding="utf-8")
    html = resources.files("jobwatch").joinpath("static/index.html").read_text(encoding="utf-8")
    tabs = re.findall(r'data-tab="(\w+)"', html)
    order = re.search(r"TOUR_ORDER = \[(.*?)\]", steps, re.S).group(1)
    assert re.findall(r'"(\w+)"', order) == tabs
    keys = re.findall(r"^  (\w+): \{ title:", steps, re.M)
    assert keys == tabs
