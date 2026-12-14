"""A resume built again with `resume build` takes the older copy's place with its job; what was sent never moves."""

from __future__ import annotations

import os
import time

import pytest
import yaml

from jobwatch import config, newerbuild, watch
from jobwatch.store import Store
from jobwatch.web import App

NAME = "Sam_Example_Initech"


@pytest.fixture
def env(watchlist, web, monkeypatch):
    monkeypatch.delenv("RESUME_KIT_OUT", raising=False)
    base = watchlist.parent
    (base / "profile.yaml").write_text("name: Sam Example\n")
    (base / "resume-kit.yaml").write_text(yaml.safe_dump({"library": str(base / "library")}))
    (base / "variants").mkdir()
    (base / "variants" / "initech.yaml").write_text(yaml.safe_dump({"output": NAME}))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    key = store.db.execute("SELECT key FROM jobs ORDER BY key LIMIT 1").fetchone()["key"]
    store.set_status([key], "queued")
    pkg = store.package(key)
    pkg.attach(f"{NAME}.pdf", b"old build", "resume", auto_draft=True)
    pkg.mark(f"{NAME}.pdf", wording={"version": "initech"})

    def build(data: bytes, age: float = 60):
        path = base / "library" / "Initech" / "2031-03-02" / f"{NAME}.pdf"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (time.time() + age, time.time() + age))
    yield cfg, store, key, build
    store.close()


def kept(store, key) -> bytes:
    return store.package(key).resume().read_bytes()


def test_a_newer_build_takes_the_kept_copys_place(env):
    cfg, store, key, build = env
    build(b"older than the copy", age=-3600)
    assert newerbuild.adopt(cfg, store, key) is None
    build(b"new build")
    assert newerbuild.adopt(cfg, store, key) == f"{NAME}.pdf" and kept(store, key) == b"new build"
    entry = store.package(key).file(f"{NAME}.pdf")
    assert entry["auto_draft"] and entry["wording"] == {"version": "initech"}
    assert newerbuild.adopt(cfg, store, key) is None  # the same bytes: nothing more to take


def test_what_was_sent_or_removed_or_shared_is_left_alone(env):
    cfg, store, key, build = env
    build(b"new build")
    (cfg.path.parent / "variants" / "globex.yaml").write_text(yaml.safe_dump({"output": NAME}))
    assert newerbuild.adopt(cfg, store, key) is None  # two versions write this name
    (cfg.path.parent / "variants" / "globex.yaml").unlink()
    store.set_status([key], "applied")
    assert newerbuild.adopt(cfg, store, key) is None and kept(store, key) == b"old build"
    store.set_status([key], "queued")
    assert newerbuild.adopt(cfg, store, key)
    pkg = store.package(key)
    pkg.remove(f"{NAME}.pdf")
    pkg.attach(f"{NAME}.pdf", b"old build", "resume")
    assert newerbuild.adopt(cfg, store, key) is None  # the person took that build off the job


def test_the_open_page_sees_a_build_or_a_check_made_outside_it(env):
    cfg, store, key, build = env
    app = App(cfg.path)
    before = app.get_counts({})["version"]
    build(b"new build")
    after = app.get_counts({})["version"]
    assert kept(store, key) == b"new build"
    assert after != before
    check = store.packages.parent / "covers" / "x" / "ats-terms.json"
    check.parent.mkdir(parents=True)
    check.write_text("{}")
    assert app.get_counts({})["version"] != after
