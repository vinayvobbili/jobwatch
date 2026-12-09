"""The demo the videos are recorded on (scripts/demo/seed.py): made-up companies, jobs and records in its own folder."""

import importlib.util
from datetime import date
from pathlib import Path

import pytest

from jobwatch import cardfields, config, filters, timeline
from jobwatch.store import Store
from jobwatch.watch import load_contacts

DEMO = Path(__file__).resolve().parents[1] / "scripts" / "demo"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"demo_{name}", DEMO / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def out(tmp_path):
    out = tmp_path / "out"
    load("seed").seed(out / "demo")
    return out


def test_seed_keeps_made_up_jobs_in_its_own_folder(out):
    cfg = config.load(out / "demo" / "jobwatch.yaml")
    assert cfg.state.resolve() == (out / "demo" / "state" / "state.db").resolve()
    store = Store(cfg.state)
    try:
        rows = store.jobs(include_closed=True)
        assert {j.display_company for j, _ in rows} == {"Acme", "Globex", "Initech", "Umbrella", "Hooli"}
        assert len(rows) == 13
        assert {rec["status"] for _, rec in store.applications()} == {"applied", "screening", "interviewing",
                                                                      "rejected"}
        assert len(store.jobs(("queued",))) == 2
        assert [j for j, _ in rows if j.salary_min is None and j.salary_max is None]  # a job with no pay clue
    finally:
        store.close()


def test_the_nurses_demo_is_a_search_the_filters_agree_with(tmp_path):
    """The demo for people outside software: every job it shows passes its own title rules, in its own folder."""
    cfg = config.load(load("nurse").seed(tmp_path / "nurse"))
    assert cfg.state.resolve().is_relative_to((tmp_path / "nurse").resolve()) and cfg.fetch_every is None
    store = Store(cfg.state)
    try:
        assert all(filters.title_ok(job.title, cfg.filters) for job, _ in store.jobs(include_closed=True))
        assert {rec["status"] for _, rec in store.applications()} >= {"applied", "screening", "interviewing"}
    finally:
        store.close()


def test_seed_fresh_is_a_first_run_with_nothing_watched(tmp_path):
    cfg = config.load(load("seed").seed(tmp_path / "fresh", fresh=True))
    assert not cfg.boards and cfg.state.resolve().is_relative_to((tmp_path / "fresh").resolve())
    assert not cfg.state.exists()


def test_today_opens_on_the_fit_and_pay_chips(out):
    cfg = config.load(out / "demo" / "jobwatch.yaml")
    assert (cfg.today_fit, cfg.today_pay) == (80, 175000)


def test_seed_more_adds_the_tutorials_records_and_leaves_the_plain_demo_alone(tmp_path):
    seed = load("seed").seed
    seed(tmp_path / "plain")
    cfg = config.load(seed(tmp_path / "more", more=True))
    assert cfg.connections and cfg.connections.is_file() and cfg.stories.is_file() and cfg.prep.sheets.is_dir()
    assert config.load(tmp_path / "plain" / "jobwatch.yaml").connections is None
    store = Store(cfg.state)
    try:
        assert {rec["status"] for _, rec in store.applications()} >= {"offer", "interviewing", "screening"}
        assert store.comps() and store.healths() and store.contact_feedback()
        assert all(rec["first_seen"][:10] < rec["applied_at"] for _, rec in store.applications())
        assert cfg.fetch_every is None and store.last_fetch()["errors"] == {}  # checked earlier; no board is asked
        initech = store.package("ashby:initech:c0")
        assert len(initech.data()["files"]) == 2 and initech.practised()
        assert {u["name"]: u["entry"] for u in store.unwatched()} == {  # boards given: none is looked up on the web
            "Pied Piper": "greenhouse:piedpiper", "Cyberdyne": "greenhouse:cyberdyne",
            "Soylent": "greenhouse:soylent", "Vandelay Industries": "greenhouse:vandelayindustries"}
        assert all(store.logo(k) for k in ("acme", "initech", "soylent"))  # no logo is looked up on the web
    finally:
        store.close()
    plain = Store(tmp_path / "plain" / "state" / "state.db")
    try:
        assert not plain.comps() and len(plain.jobs(include_closed=True)) == 13
    finally:
        plain.close()


def test_the_demos_best_fit_card_never_says_skip_it(tmp_path):
    """Initech's platform role leads Today in the videos: its bottom line must not read "Skip it"."""
    from jobwatch import advice
    from jobwatch.score import resume_id
    from jobwatch.watch import Entry
    cfg = config.load(load("seed").seed(tmp_path / "more", more=True))
    store = Store(cfg.state)
    try:
        key = "ashby:initech:c1"
        job, record = store.find(key)
        entry = Entry(job, record, 0, [], fit=store.score(key, resume_id(cfg.resume)))
        history = advice.History(store)
        assert advice.verdict(entry, history, advice.advise(cfg, entry, history))["call"] != "skip"
    finally:
        store.close()


def test_prep_menu_demo_has_a_menu_for_umbrella_and_a_single_sheet_for_initech(tmp_path):
    cfg = config.load(load("prep_menu").build(tmp_path / "menu"))
    assert sorted(p.name for p in cfg.prep.sheets.glob("umbrella-*.html")) == ["umbrella-first.html",
                                                                                "umbrella-second.html"]
    store = Store(cfg.state)
    try:
        keys = ["ashby:initech:c0", "workable:umbrella:U0Z9Y8"]
        assert [store.rounds_for(keys)[k][-1]["state"] for k in keys] == ["scheduled", "scheduled"]
    finally:
        store.close()


def test_card_people_pay_demo_has_linked_people_and_the_pay_by_the_year(tmp_path):
    cfg = config.load(load("card_people_pay").build(tmp_path / "card"))
    store = Store(cfg.state)
    try:
        rows = {j.key: (j, rec) for j, rec in store.applications()}
        tls = timeline.timelines(store, list(rows.values()))
        known = load_contacts(cfg, store)
        got = {}
        for key in ("ashby:initech:c0", "workable:umbrella:U0Z9Y8"):
            job, rec = rows[key]
            got[key] = cardfields.build(rec, tls[key], "", date.today(), None, store.comps().get(key),
                                        (job.salary_min, job.salary_max, job.pay()), (job.display_company,), known)
    finally:
        store.close()
    initech, umbrella = got["ashby:initech:c0"], got["workable:umbrella:U0Z9Y8"]
    assert [(p["name"], p["kind"]) for p in initech["with"]] == [("Dana Lee", "profile"), ("Sam Ortiz", "search")]
    assert [x["key"] for x in initech["pay"]][-1] == "total" and "equity" in [x["key"] for x in initech["pay"]]
    assert [(p["name"], p["role"], p["tag"]) for p in umbrella["with"]] == [
        ("Morgan Hale", "SR VP", ""), ("Casey Whitman", "", "coordinating")]
    assert [x["key"] for x in umbrella["pay"]] == ["published", "told"]  # "top of the band, flexible" has no figure


def test_card_progress_demo_has_every_dot_state_and_keeps_to_its_own_folder(tmp_path):
    demo = load("card_progress")
    cfg = config.load(demo.build(tmp_path / "cards"))
    demo.build(tmp_path / "cards")  # again: replaced, not doubled
    store = Store(cfg.state)
    try:
        rows = list(store.applications())
        assert len(rows) == 6
        tls = timeline.timelines(store, rows)
        states = {r["state"] for tl in tls.values() for r in tl["items"]}
        assert states == {"done", "held", "next", "scheduled"}
        assert any(r["state"] == "next" and not r["day"] for tl in tls.values() for r in tl["items"])
    finally:
        store.close()
    mine = tmp_path / "mine"
    mine.mkdir()
    (mine / "state.db").write_text("someone's history")
    with pytest.raises(SystemExit, match="nothing changed"):
        demo.build(mine)
    assert (mine / "state.db").read_text() == "someone's history"


def test_why_row_demo_puts_its_four_scored_cards_on_today(tmp_path, web):
    from jobwatch.web import App

    demo = load("why_row")
    demo.build(tmp_path / "why")
    jobs = App(demo.build(tmp_path / "why")).get_digest({})["jobs"]  # again: replaced, not doubled
    assert sorted(j["company"] for j in jobs) == ["Globex", "Hooli", "Soylent", "Umbrella"]
    assert {j["company"]: j["verdict"]["call"] for j in jobs}["Globex"] == "hold" and all(j["fit"] for j in jobs)


def test_seeding_again_only_replaces_a_demo_folder(tmp_path):
    seed = load("seed").seed
    seed(tmp_path / "demo")
    seed(tmp_path / "demo")
    mine = tmp_path / "mine"
    mine.mkdir()
    (mine / "state.db").write_text("someone's history")
    with pytest.raises(SystemExit, match="isn't a jobwatch demo"):
        seed(mine)
    assert (mine / "state.db").read_text() == "someone's history"
