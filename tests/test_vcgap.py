"""`jobwatch vc-gap` (vcgap.py, vclisted.py): companies seen only on a VC portfolio board, whose own boards have open
jobs that pass the filters. No network and no model: both are canned. Every company and job is made up."""

import json
from datetime import timedelta

import pytest

from jobwatch import cli, config, officeverify, sources, vcgap, vclisted
from jobwatch.models import Job
from jobwatch.store import Store

from .conftest import NOW, FakeWeb
from .test_vc import CONSIDER, CONSIDER_API, CONSIDER_PAGE, consider_api, consider_job


def seen(slug: str, name: str, title: str, link: str, boards=()) -> Job:
    return Job("vc", "jobs.example-ventures.vc", slug, title, link, company_name=name, boards=list(boards))


def greenhouse(name: str, *roles: tuple[str, str, int]) -> dict:
    return {"jobs": [{"id": n, "title": title, "location": {"name": place}, "content": "&lt;p&gt;Guard it.&lt;/p&gt;",
                      "absolute_url": f"https://job-boards.greenhouse.io/{name}/jobs/{n}",
                      "company_name": name.title(), "first_published": (NOW - timedelta(days=age)).isoformat()}
                     for n, (title, place, age) in enumerate(roles, 1)]}


def api(name: str) -> str:
    return f"https://boards-api.greenhouse.io/v1/boards/{name}/jobs?content=true"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """Initech and Globex came only from a VC list, their postings linking their boards; Hooli is no AI or security
    company; Umbrella also came from an alert; Vandelay's board is watched."""
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies:\n  - {source: greenhouse, board: vandelay, name: Vandelay}\n"
                    "filters:\n  titles: [engineer]\n  locations: [remote]\n  max_age_days: 30\n"
                    "state: state.db\ncache: cache\n")
    cfg = config.load(path)
    store = Store(cfg.state)
    for name in ("Initech", "Globex", "Hooli", "Umbrella", "Vandelay"):
        slug = name.lower()
        store.keep(seen(slug, name, "Account Executive", f"https://job-boards.greenhouse.io/{slug}/jobs/9",
                        [f"greenhouse:{slug}"]))
    store.keep(Job("manual", "Umbrella", "1", "Engineer", "https://umbrella.example/1", company_name="Umbrella"))
    asked = []

    def ask(cfg, system, prompt, say, tokens=200):
        asked.append(prompt)
        names = [line[9:-10] for line in prompt.splitlines() if line.startswith("<company>")]
        return json.dumps({"companies": [{"n": n, "ai": x == "Initech", "security": x == "Globex"}
                                         for n, x in enumerate(names, 1)]})
    monkeypatch.setattr(officeverify, "ask", ask)
    web = FakeWeb({api("initech"): greenhouse("initech", ("Security Engineer", "Remote (US)", 120),
                                              ("Account Executive", "Remote (US)", 1)),
                   api("globex"): greenhouse("globex", ("Platform Engineer", "London", 5))})
    yield cfg, store, web, asked
    store.close()


def run(cfg, store, web):
    return vcgap.run(cfg, store, get=web, page=web, pause=0, say=lambda _: None)


def test_reports_only_vc_only_ai_or_security_companies_with_a_passing_job_however_old(setup):
    cfg, store, web, asked = setup
    before = cfg.path.read_text(), len(store.jobs())
    r = run(cfg, store, web)
    assert (r.companies, r.kept) == (3, 2)  # not Umbrella (an alert too) or Vandelay (watched)
    assert [(f.name, f.kind, f.entry) for f in r.found] == [("Initech", "AI", "greenhouse:initech")]
    assert [(m.title, m.stale) for m in r.found[0].matches] == [("Security Engineer", True)]  # past max_age_days
    assert r.no_match == ["Globex"]  # London only
    assert (cfg.path.read_text(), len(store.jobs())) == before  # nothing added or written
    report = vcgap.markdown(r, str(cfg.path))
    assert "find greenhouse:initech --add --name Initech" in report and "OVER 90 DAYS" in report
    run(cfg, store, web)
    assert len(asked) == 1  # the judgements are cached


def test_with_no_model_nothing_is_judged_or_cached(setup, monkeypatch):
    cfg, store, web, _ = setup

    def none(*a, **k):
        raise officeverify.NoModel("off")
    monkeypatch.setattr(officeverify, "ask", none)
    r = run(cfg, store, web)
    assert (r.unjudged, r.kept, r.found) == (3, 0, [])


@pytest.mark.parametrize("same, found", [("yes", "greenhouse:initech"), ("no", None)])
def test_a_board_found_by_name_is_taken_only_when_verified(setup, monkeypatch, same, found):
    cfg, _, web, _ = setup
    company = vcgap.Candidate("initech", "Initech", [seen("initech", "Initech", "Account Executive",
                                                          "https://initech.example/jobs/9")])
    jobs = [Job("greenhouse", "initech", "1", "Engineer", "https://x.example", description="Guard it.")]
    monkeypatch.setattr(sources, "probe", lambda *a, **k: [("greenhouse", "initech", jobs)])
    monkeypatch.setattr(officeverify, "ask", lambda *a, **k: json.dumps({"same": same, "why": "because"}))
    looker = vcgap.Looker(cfg, vcgap.Cache(cfg.path.parent / "c.json"), get=web, page=web)
    looker.robots.allowed = lambda url: False
    boards, sure = looker.boards(company)
    assert sure and [e for e, _ in boards] == ([found] if found else [])


def test_no_board_is_not_believed_when_a_site_said_slow_down(setup, monkeypatch):
    cfg, _, web, _ = setup

    def probe(*a, untested=None, **k):
        untested.add("lever")
        return []
    monkeypatch.setattr(sources, "probe", probe)
    cache = vcgap.Cache(cfg.path.parent / "c.json")
    looker = vcgap.Looker(cfg, cache, get=web, page=web)
    looker.robots.allowed = lambda url: False
    company = vcgap.Candidate("initech", "Initech", [seen("initech", "Initech", "Engineer",
                                                          "https://initech.example/jobs/9")])
    assert looker.boards(company) == ([], False) and not cache.boards


def test_a_bracketed_company_name_is_not_a_link():
    assert sources.detect("[24]7.ai") is None


def test_explain_lists_the_roles_a_check_leaves_out():
    old = consider_job("initech", "Initech", "Principal Security Engineer",
                       "https://jobs.ashbyhq.com/initech/a", 200)
    new = consider_job("globex", "Globex", "Engineer", "https://jobs.ashbyhq.com/globex/b", 1)
    web = FakeWeb({f"https://{CONSIDER}/jobs": CONSIDER_PAGE, CONSIDER_API: consider_api([[new], [old]])})
    rows, total = vclisted.listed(CONSIDER, "Initech", web)
    assert ([r["title"] for r in rows], total) == (["Principal Security Engineer"], 2)
    assert "older than a check keeps" in vclisted.text(CONSIDER, "Initech", rows, total, NOW)


def test_the_command_writes_the_report(setup, monkeypatch, tmp_path):
    cfg = setup[0]
    monkeypatch.setattr(vcgap, "run", lambda *a, **k: vcgap.Result(companies=2))
    cli.main(["--config", str(cfg.path), "vc-gap", "--out", str(tmp_path / "gap.md")])
    assert "seen only on VC lists" in (tmp_path / "gap.md").read_text()
