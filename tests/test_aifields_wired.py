"""Where a job's stored reading (aifields.py) reaches: the filter pass, the place warning and the queue's entries, and
the ATS check's hard requirements. With a stored reading it wins; without one the patterns answer as before. Fake
readings; every company, place and figure is made up."""

import json
from dataclasses import replace
from types import SimpleNamespace

from jobwatch import aireading, ats, atsai, config, hardreqs, jobpass, watch
from jobwatch.filters import Filters
from jobwatch.models import Job
from jobwatch.store import Scores, Store

TEXT = "Globex platform work. This role is remote, but you must reside in one of CO, UT or NM.\n"
OPEN_US = "This role is remote, but you must reside in one of CO, UT or NM."


def fit_with_reading(score=70, text=TEXT):
    item = SimpleNamespace(id="jw_eligibility_us", description=OPEN_US, kind="must_have", core=False)
    read = SimpleNamespace(id="jw_read", description="read", kind="nice_to_have", core=False)
    return {"score": score, "reading": aireading.parse([read, item], text)}


def job(n="1"):
    return Job("lever", "globex", n, "Platform Lead", f"https://example.com/{n}", company_name="Globex",
               locations=["Remote"], remote=True, description=TEXT)


def test_the_filter_pass_takes_the_stored_reading_for_the_place_rule():
    f = Filters(locations=["remote"], home_state="TX")
    scored, bare = job("1"), job("2")
    fits = Scores({scored.key: (json.dumps(fit_with_reading()), "r1")})
    assert jobpass._rejection(scored, f, fits, "2026-01-01") is None  # the model read it as open across the US
    assert jobpass._rejection(bare, f, fits, "2026-01-01") == ("place", "remote only in CO, UT, NM")  # no score
    low = Scores({scored.key: (json.dumps(fit_with_reading(score=30)), "r1")})
    strict = replace(f, min_fit=50)
    assert jobpass._rejection(scored, strict, low, "2026-01-01")[0] == "fit"  # min_fit still reads the score


def test_the_place_warning_takes_the_stored_reading():
    f = Filters(locations=["remote"], home_state="TX")
    j = job()
    assert watch.place_problem(j, f) == "remote only in CO, UT, NM"
    assert watch.place_problem(j, f, {"reading": fit_with_reading()["reading"]}) is None
    assert any("CO, UT, NM" in w for w in watch.warnings(j, f))
    assert not any("location" in w for w in watch.warnings(j, f, fit_with_reading()))


def test_a_queue_entry_carries_the_stored_reading(tmp_path):
    (tmp_path / "jobwatch.yaml").write_text("companies: []\nstate: state.db\nfilters:\n  locations: [remote]\n"
                                            "  home_state: TX\n")
    cfg = config.load(tmp_path / "jobwatch.yaml")
    store = Store(cfg.state)
    scored, bare = job("1"), job("2")  # boards' jobs: a job added by hand has its place as typed, never judged
    store.sync("lever", "globex", [scored, bare])
    store.save_score(scored.key, "r1", fit_with_reading())
    entries = {e.job.key: e for e in watch.entries_for(cfg, store, store.jobs(("new",)))}
    assert entries[scored.key].reading and not entries[bare.key].reading
    assert not any("location" in w for w in entries[scored.key].warnings)
    assert any("location" in w for w in entries[bare.key].warnings)
    store.close()


def test_the_ats_check_hands_the_stored_reading_to_the_hard_requirements(tmp_path, monkeypatch):
    (tmp_path / "resume.txt").write_text("Jordan Rivera\nPython\n")
    (tmp_path / "jobwatch.yaml").write_text("companies: []\nresume: resume.txt\nstate: state.db\n")
    cfg = config.load(tmp_path / "jobwatch.yaml")
    store = Store(cfg.state)
    monkeypatch.setattr(atsai, "ask", lambda cfg, posting: (json.dumps({"must": ["Python"], "nice": []}), "Fake"))
    seen = []
    real = hardreqs.for_job
    monkeypatch.setattr(hardreqs, "for_job", lambda cfg, posting, fit=None: seen.append(fit) or real(cfg, posting, fit))
    scored = store.add("Globex", "Platform Lead", status="queued", description=TEXT)
    bare = store.add("Initech", "Platform Lead", status="queued", description=TEXT)
    store.save_score(scored.key, "r1", fit_with_reading())
    ats.check(cfg, store, scored.key, plans=False, ai=False)
    ats.check(cfg, store, bare.key, plans=False, ai=False)
    assert seen[0]["reading"] == fit_with_reading()["reading"] and seen[1] is None
    store.close()
