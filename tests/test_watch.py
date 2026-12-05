import json
from dataclasses import replace

import pytest

from jobwatch import config, report, sources, watch
from jobwatch.store import Store

from .conftest import iso


@pytest.fixture
def setup(watchlist, web):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    yield cfg, store
    store.close()


def test_config_paths_are_relative_to_the_file(watchlist, setup):
    cfg, _ = setup
    assert cfg.state == watchlist.parent / "state.db"
    assert [b.label for b in cfg.boards] == ["acme", "globex", "Initech"]


def test_add_and_remove_boards(watchlist):
    def labels(cfg):
        return [b.label for b in cfg.boards]

    assert labels(config.add_board(watchlist, "workable:hooli")) == ["acme", "globex", "Initech", "hooli"]
    assert labels(config.add_board(watchlist, "workable:hooli", "Hooli")) == ["acme", "globex", "Initech", "Hooli"]
    assert labels(config.add_board(watchlist, "ashby:initech")) == ["acme", "globex", "Initech", "Hooli"]
    assert labels(config.remove_board(watchlist, "lever:globex")) == ["acme", "Initech", "Hooli"]
    assert config.load(watchlist).state == watchlist.parent / "state.db"  # other settings are kept
    with pytest.raises(config.ConfigError, match="isn't on the watchlist"):
        config.remove_board(watchlist, "lever:globex")
    with pytest.raises(config.ConfigError, match="unknown source"):
        config.add_board(watchlist, "monster:acme")


def test_add_board_starts_a_watchlist(tmp_path):
    path = tmp_path / "new" / "jobwatch.yaml"
    assert [b.label for b in config.add_board(path, "greenhouse:acme").boards] == ["acme"]
    assert path.read_text().startswith("# jobwatch watchlist")


def test_a_pasted_link_is_not_taken_for_the_company_name(watchlist):
    # the page's Find sent the link it was given as the name: Settings then listed "https://jobs.ashbyhq.com/hooli"
    cfg = config.add_board(watchlist, "ashby:hooli", "https://jobs.ashbyhq.com/hooli")
    assert cfg.boards[-1].label == "hooli"


def test_removing_the_last_board_leaves_an_empty_watchlist(watchlist):
    for entry in ("greenhouse:acme", "lever:globex", "ashby:initech"):
        cfg = config.remove_board(watchlist, entry)
    assert cfg.boards == [] and cfg.keywords["Python"] == 2


def test_fetch_all_records_new_roles_once(setup):
    cfg, store = setup
    r = watch.fetch_all(cfg, store)
    assert (r.boards, r.jobs, len(r.new), r.errors) == (3, 5, 5, {})
    assert watch.fetch_all(cfg, store).new == []


def test_fetch_all_reports_a_failing_board_and_keeps_going(setup, web):
    cfg, store = setup
    web.responses["https://api.lever.co/v0/postings/globex?mode=json"] = sources.SourceError("HTTP 503")
    r = watch.fetch_all(cfg, store)
    assert r.boards == 2 and list(r.errors) == ["lever:globex"]


def test_board_name_from_the_watchlist_fills_in_the_company(setup):
    cfg, store = setup
    watch.fetch_all(cfg, store)
    names = {j.key: j.display_company for j, _ in store.jobs()}
    assert names["ashby:initech:c1"] == "Initech"
    assert names["greenhouse:acme:101"] == "Acme"  # the board's own name wins


def test_fetch_all_keeps_the_pay_tier_for_the_home_state(watchlist, web):
    web.responses["https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true"] = {"jobs": [{
        "id": 301, "title": "Platform Engineer", "company_name": "Acme", "location": {"name": "Remote, US"},
        "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/301", "first_published": iso(1),
        "content": "&lt;p&gt;Pay (CA, NY): $150,000 - $190,000&lt;/p&gt;&lt;p&gt;Pay (all other U.S. states): "
                   "$120,000 - $160,000&lt;/p&gt;"}]}

    def pay(home):
        text = watchlist.read_text()
        watchlist.write_text(text.replace("filters:\n", f"filters:\n  home_state: {home}\n", 1))
        cfg = config.load(watchlist)
        store = Store(cfg.state)
        watch.fetch_all(cfg, store)
        job = store.find("greenhouse:acme:301")[0]
        store.close()
        watchlist.write_text(text)
        return job.pay()

    assert pay("CO") == "$120K–$160K"
    assert pay("CA") == "$150K–$190K"  # a changed home state is read again on the next check


def test_digest_filters_ranks_and_explains(setup):
    cfg, store = setup
    watch.fetch_all(cfg, store)
    d = watch.build_digest(cfg, store)
    # London sales role: location. Toronto contract role: title (and age).
    assert d.rejected == {"location": 1, "title": 1}
    assert [e.job.key for e in d.entries] == ["ashby:initech:c1", "lever:globex:aaaa-1111", "greenhouse:acme:101"]
    top = d.entries[0]
    assert top.keywords == ["Python", "RAG"] and top.relevance == 5


def test_digest_uses_stored_scores_before_relevance(setup, tmp_path):
    cfg, store = setup
    watch.fetch_all(cfg, store)
    cfg.resume = tmp_path / "cv.pdf"
    cfg.resume.write_bytes(b"resume")
    rid = watch.resume_id(cfg.resume)
    store.save_score("greenhouse:acme:101", rid, {"score": 90, "must_haves_met": 5, "must_haves_total": 5,
                                                  "gaps": [], "summary": ""})
    d = watch.build_digest(cfg, store)
    assert d.entries[0].job.key == "greenhouse:acme:101"


def test_jobs_in_your_focus_come_first_scored_or_not(setup, tmp_path, monkeypatch):
    cfg, store = setup
    watch.fetch_all(cfg, store)
    cfg.resume = tmp_path / "cv.pdf"
    cfg.resume.write_bytes(b"resume")
    store.save_score("greenhouse:acme:101", watch.resume_id(cfg.resume),
                     {"score": 90, "must_haves_met": 5, "must_haves_total": 5, "gaps": [], "summary": ""})
    cfg.focus = [r"\bmachine learning\b"]
    d = watch.build_digest(cfg, store)
    # an unscored job in focus goes above a 90 outside it; the rest keep their order
    assert [e.job.key for e in d.entries] == ["lever:globex:aaaa-1111", "greenhouse:acme:101", "ashby:initech:c1"]
    assert [e.focus for e in d.entries] == [1, 0, 0]
    assert watch.scoring_line(cfg, store)[0].job.key == "lever:globex:aaaa-1111"  # and is scored first


def test_a_title_hitting_more_of_your_focus_ranks_higher(setup, tmp_path):
    """Security and AI in one title leads a 90 that's AI only, though it scored lower: the work wanted most."""
    cfg, store = setup
    watch.fetch_all(cfg, store)
    cfg.resume = tmp_path / "cv.pdf"
    cfg.resume.write_bytes(b"resume")
    titles = {e.job.key: e.job.title for e in watch.build_digest(cfg, store).entries}
    two, one = "greenhouse:acme:101", "lever:globex:aaaa-1111"
    cfg.focus = [r"\b(security|cyber\w*)\b", r"\bai\b"]
    store.update(replace(store.find(two)[0], title="Cybersecurity AI Engineer"))
    store.update(replace(store.find(one)[0], title="AI Engineer"))
    for key, score in ((two, 66), (one, 90)):
        store.save_score(key, watch.resume_id(cfg.resume),
                         {"score": score, "must_haves_met": 5, "must_haves_total": 9, "gaps": [], "summary": ""})
    d = watch.build_digest(cfg, store)
    assert [(e.job.key, e.focus) for e in d.entries][:2] == [(two, 2), (one, 1)], titles


def test_focus_patterns_are_checked_when_the_watchlist_loads(watchlist):
    base = watchlist.read_text()
    watchlist.write_text(base + "focus: [security, '\\bai\\b']\n")
    assert config.load(watchlist).focus == ["security", r"\bai\b"]
    watchlist.write_text(base + "focus: ['(ai']\n")
    with pytest.raises(config.ConfigError, match="focus"):
        config.load(watchlist)


def test_scoring_only_the_top_unscored_jobs(setup, tmp_path, monkeypatch):
    cfg, store = setup
    watch.fetch_all(cfg, store)
    cfg.resume = tmp_path / "cv.pdf"
    cfg.resume.write_bytes(b"resume")
    asked = []

    def fake_score(jobs, resume, backend, cache_dir, workers=1, progress=None, prompts=None, model="", keychain="",
                   batch=False, key_command=""):
        asked.extend(j.key for j in jobs)
        return {j.key: {"score": 40, "must_haves_met": 1, "must_haves_total": 3, "gaps": ["Go"], "summary": ""}
                for j in jobs}, {}

    monkeypatch.setattr(watch, "score_jobs", fake_score)
    d = watch.build_digest(cfg, store, score_top=2)
    assert asked == ["ashby:initech:c1", "lever:globex:aaaa-1111"]
    assert d.scored == 2
    asked.clear()
    watch.build_digest(cfg, store, score_top=2)  # stored scores are reused, the next job is scored
    assert asked == ["greenhouse:acme:101"]


def test_scoring_without_a_resume_says_why(setup):
    cfg, store = setup
    watch.fetch_all(cfg, store)
    assert "resume" in watch.build_digest(cfg, store, score_top=3).note


def test_reports_render(setup):
    cfg, store = setup
    watch.fetch_all(cfg, store)
    d = watch.build_digest(cfg, store)
    md = report.to_markdown(d)
    assert "### [Staff Data Engineer](https://jobs.ashbyhq.com/initech/c1)" in md
    assert "$230K–$300K" in md and "Filtered out: 1 by location, 1 by title." in md
    data = json.loads(report.to_json(d))
    assert data["jobs"][0]["key"] == "ashby:initech:c1" and "description" not in data["jobs"][0]


def test_the_same_title_posted_per_region_is_one_entry(setup, web):
    cfg, store = setup
    twin = dict(web.responses["https://api.lever.co/v0/postings/globex?mode=json"][0], id="aaaa-2222",
                hostedUrl="https://jobs.lever.co/globex/aaaa-2222",
                categories={"location": "Remote (Canada)", "allLocations": ["Austin, TX"]})
    web.responses["https://api.lever.co/v0/postings/globex?mode=json"] = [
        *web.responses["https://api.lever.co/v0/postings/globex?mode=json"], twin]
    watch.fetch_all(cfg, store)
    d = watch.build_digest(cfg, store)
    [ml] = [e for e in d.entries if e.job.title == "Machine Learning Engineer"]
    assert ml.keys == ["lever:globex:aaaa-1111", "lever:globex:aaaa-2222"]
    assert "Also posted 1 more time(s): Austin, TX" in report.to_markdown(d)


@pytest.mark.parametrize("source, via, said", [
    ("greenhouse", None, "Acme's Greenhouse board"),
    ("greenhouse", "linkedin-alert", "a LinkedIn job-alert email, matched to Acme's Greenhouse board"),
    ("manual", "indeed-alert", "an Indeed job-alert email (not found on the company's board)"),
    ("manual", "dice-alert", "a Dice job-alert email (not found on the company's board)"),
    ("manual", None, "added by hand (a link or `jobwatch add`)"),
    ("hn", None, "Hacker News' \"Who is hiring?\" thread"),
])
def test_each_entry_says_where_the_job_came_from(source, via, said):
    from jobwatch.models import Job
    job = Job(source=source, company="acme", id="1", title="Engineer", url="https://x", company_name="Acme")
    assert report.found_on(job, via) == said
