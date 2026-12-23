"""The board backfill for jobs that already have text (boardfirst.backfill_text): a LinkedIn or Indeed job whose text
the browser extension read, at a company whose board isn't watched, is looked up on the company's own board like a job
with no text, and relinked: its title opens the company's posting, LinkedIn stays as the second link, and the page's
text replaces the read one only when it is at least as complete. No network: the boards are canned (the `web`
fixture). Every company, board and job is made up."""

import json
from datetime import timedelta

import pytest
import yaml

from jobwatch import alerts, boardfirst, cli, config, scorestate, sources
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.watch import fetch_all

LI = "https://www.linkedin.com/jobs/view/{}/"
FULL = ("&lt;p&gt;" + "Build Rust services for the platform team. " * 20
        + "Pay $150,000 &amp;mdash; $190,000 USD&lt;/p&gt;")
THIN = "&lt;p&gt;Build Rust services.&lt;/p&gt;"
READ = "Read from LinkedIn. " * 12  # 240 characters: between THIN and FULL
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"
FIT = {"score": 82, "must_haves_met": 3, "must_haves_total": 3, "gaps": [], "summary": "", "scored_by": "local:stub"}


def posting(board, job_id, title, place="Remote, United States", text=FULL):
    return {"id": job_id, "title": title, "company_name": board.title(), "content": text,
            "absolute_url": f"https://job-boards.greenhouse.io/{board}/jobs/{job_id}",
            "location": {"name": place}, "offices": [], "metadata": [], "departments": []}


def board(web, name, *jobs):
    web.responses[GREENHOUSE.format(name)] = {"jobs": list(jobs)}


def calls(web, name):
    return sum(c == GREENHOUSE.format(name) for c in web.calls)


@pytest.fixture
def watchlist(tmp_path):
    """Umbrella's board is watched; Vandelay, Hooli and the rest aren't. A resume is set, for the scores."""
    (tmp_path / "cv.md").write_text("Rust, platforms")
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({
        "companies": [{"board": "greenhouse:umbrellacorp", "name": "Umbrella"}], "resume": "cv.md",
        "filters": {"locations": ["remote", "Boulder"], "max_age_days": 30, "min_fit": 60},
        "state": "state.db", "cache": "cache"}))
    return path


@pytest.fixture
def cfg(watchlist):
    return config.load(watchlist)


@pytest.fixture
def state(cfg):
    store = Store(cfg.state)
    yield store
    store.close()


def linkedin_job(store, title, company, status="queued", text=READ, place="Remote, United States", note=None, n=None):
    """A job the extension read from its LinkedIn page: its link is LinkedIn's, and it has its text."""
    n = n or len(store.manual_jobs()) + 1
    return store.add(company, title, url=LI.format(4100000000 + n), status=status, location=place,
                     description=text, note=note).key


# --- a match relinks --------------------------------------------------------------------------------------------------


def test_a_match_relinks_and_keeps_linkedin_as_the_second_link(web, cfg, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"))
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    r = boardfirst.backfill_text(cfg, state)
    assert r.keys == [key] and r.text_taken == [key] and r.new_board == 1
    job, rec = state.find(key)
    assert job.url == "https://job-boards.greenhouse.io/vandelay/jobs/3"
    assert rec["alert_url"] == LI.format(4100000001) and boardfirst.alert_link(rec) == rec["alert_url"]
    assert boardfirst.company_posting(job, rec) == job.url
    assert "Read from LinkedIn" not in job.description and "Build Rust services" in job.description  # fuller text
    assert job.salary_min == 150000  # the pay comes with the page's text
    assert "the alert's link was " + LI.format(4100000001) in rec["note"] and rec["status"] == "queued"
    row = next(u for u in state.unwatched() if u["company"] == "vandelay")
    assert row["entry"] == "greenhouse:vandelay"  # a suggestion to watch the board, with the job on it
    assert boardfirst.backfill_text(cfg, state).keys == []  # done: nothing left to look for


def test_a_watched_board_is_matched_from_the_kept_postings_without_asking_it(web, cfg, state):
    board(web, "umbrellacorp", posting("umbrellacorp", 7, "Senior Platform Engineer"))
    fetch_all(cfg, state)
    key = linkedin_job(state, "Sr. Platform Engineer", "Umbrella")
    asked = calls(web, "umbrellacorp")
    r = boardfirst.backfill_text(cfg, state)
    assert r.keys == [key] and calls(web, "umbrellacorp") == asked and r.new_board == 0
    assert state.find(key)[0].url == "https://job-boards.greenhouse.io/umbrellacorp/jobs/7"


def test_the_board_an_application_form_went_to_finds_a_slug_the_name_does_not_give_away(web, cfg, state):
    board(web, "thinkinitech", posting("thinkinitech", 9, "Principal Platform Engineer, Security"))
    key = linkedin_job(state, "Principal Platform Engineer, Security", "Initech")
    state.add_note(key, "Its application form: https://boards.greenhouse.io/thinkinitech/jobs/9")
    r = boardfirst.backfill_text(cfg, state)
    assert r.keys == [key]
    assert state.find(key)[0].url == "https://job-boards.greenhouse.io/thinkinitech/jobs/9"


# --- what is left alone ----------------------------------------------------------------------------------------------


def test_two_postings_that_could_be_it_change_nothing(web, cfg, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure", "Boulder, CO"),
          posting("vandelay", 4, "Senior Platform Engineer, Infrastructure", "Denver, CO"))
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay", place="United States")
    r = boardfirst.backfill_text(cfg, state)
    assert r.keys == [] and r.tried == 1
    job, rec = state.find(key)
    assert job.url == LI.format(4100000001) and job.description == READ.strip() and not rec["alert_url"]
    assert not rec["note"]


def test_a_thin_page_does_not_replace_the_text_read_by_the_extension(web, cfg, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure", text=THIN))
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    r = boardfirst.backfill_text(cfg, state)
    assert r.keys == [key] and r.text_taken == []
    job, rec = state.find(key)
    assert job.url == "https://job-boards.greenhouse.io/vandelay/jobs/3"  # still relinked
    assert job.description == READ.strip()  # the better text stays
    assert rec["alert_url"] == LI.format(4100000001) and "kept the text" in rec["note"]


def test_an_unreachable_board_keeps_both_the_link_and_the_text(web, cfg, state):
    state.set_board_lookup("vandelay", "Vandelay", "greenhouse:vandelay")  # its board is known; it doesn't answer
    web.responses[GREENHOUSE.format("vandelay")] = sources.SourceError("the board is down")
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    r = boardfirst.backfill_text(cfg, state)
    assert r.keys == [] and calls(web, "vandelay") >= 1
    job, rec = state.find(key)
    assert job.url == LI.format(4100000001) and job.description == READ.strip() and not rec["alert_url"]


def test_a_recruiter_listing_that_names_no_client_is_skipped(web, cfg, state):
    key = linkedin_job(state, "Senior Platform Engineer", "Initech Staffing")
    r = boardfirst.backfill_text(cfg, state)
    assert (r.agency, r.tried, r.keys) == (1, 0, [])
    assert not any("initech" in c for c in web.calls)
    assert state.find(key)[0].url == LI.format(4100000001)


def test_a_job_looked_for_lately_is_not_looked_for_again_and_neither_is_its_company(web, cfg, state):
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Hooli")
    assert boardfirst.backfill_text(cfg, state).tried == 1
    asked = calls(web, "hooli")
    assert asked == 1  # looked up under its name: nothing there
    again = boardfirst.backfill_text(cfg, state)
    assert (again.tried, again.waiting) == (0, 1) and calls(web, "hooli") == asked  # tried lately
    with state.db:  # a day on: the job is tried again, its company isn't looked up again (none found, kept a week)
        state.db.execute("UPDATE backfill_tried SET tried_at='2020-01-01T00:00:00+00:00'")
    assert boardfirst.backfill_text(cfg, state).tried == 1 and calls(web, "hooli") == asked
    assert boardfirst.backfill_text(cfg, state, every=timedelta(0)).tried == 1  # --again
    assert state.find(key)[0].url == LI.format(4100000001)


def test_only_a_few_companies_are_looked_up_a_run(web, cfg, state):
    for name in ("Hooli", "Pied Piper", "Aviato"):
        linkedin_job(state, "Senior Platform Engineer, Infrastructure", name)
    r = boardfirst.backfill_text(cfg, state, lookups=1)
    assert (r.tried, r.waiting) == (1, 2)


def test_a_dry_run_changes_nothing(web, cfg, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"))
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    before = state.find(key)
    r = boardfirst.backfill_text(cfg, state, dry_run=True)
    assert r.keys == [key] and r.dry_run
    assert state.find(key) == before
    assert state.unwatched() == [] and state.db.execute("SELECT COUNT(*) FROM backfill_tried").fetchone()[0] == 0
    assert "would be" in boardfirst.text_summary(r)


def test_a_job_added_without_a_linkedin_or_indeed_link_is_not_looked_for(web, cfg, state):
    state.add("Vandelay", "Senior Platform Engineer, Infrastructure", url="https://vandelay.example/jobs/1",
              status="queued", description=READ)
    assert boardfirst.backfill_text(cfg, state).candidates == 0


# --- acted-on jobs ----------------------------------------------------------------------------------------------------


def test_an_applied_job_keeps_its_notes_status_and_text(web, cfg, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"))
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay", status="interviewing",
                       note="2026-11-20: Dana at Vandelay said the loop is Thursday")
    before_job, before = state.find(key)
    r = boardfirst.backfill_text(cfg, state)
    assert r.keys == [key] and r.text_taken == []
    job, rec = state.find(key)
    assert job.url == "https://job-boards.greenhouse.io/vandelay/jobs/3"
    assert rec["alert_url"] == LI.format(4100000001)
    assert (rec["note"], rec["status"]) == (before["note"], before["status"])  # not a character of the note touched
    assert job.description == before_job.description  # the posting seen when it was acted on is the one that matters


# --- the scope --------------------------------------------------------------------------------------------------------


def test_the_default_scope_is_queued_in_process_and_todays_good_fits(cfg, state):
    keys = {s: linkedin_job(state, f"Platform Engineer {s}", "Vandelay", status=s)
            for s in ("queued", "applied", "screening", "new", "shown", "skipped", "rejected")}
    fit_ok = linkedin_job(state, "Platform Engineer, Good Fit", "Vandelay", status="new")
    fit_low = linkedin_job(state, "Platform Engineer, Low Fit", "Vandelay", status="shown")
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    state.save_score(fit_ok, rid, FIT)
    state.save_score(fit_low, rid, {**FIT, "score": 40})
    mine = {j.key for j, _ in boardfirst.text_scope(cfg, state, "mine")}
    assert mine == {keys["queued"], keys["applied"], keys["screening"], fit_ok}
    assert {j.key for j, _ in boardfirst.text_scope(cfg, state, "queued")} == {keys["queued"]}
    assert {j.key for j, _ in boardfirst.text_scope(cfg, state, "all")} == \
        {keys[s] for s in ("queued", "applied", "screening", "new", "shown")} | {fit_ok, fit_low}
    with pytest.raises(ValueError):
        boardfirst.text_scope(cfg, state, "everything")


# --- a text change marks the score stale ----------------------------------------------------------------------------


def test_a_job_whose_text_changed_is_marked_stale_and_never_scored_here(web, cfg, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"),
          posting("vandelay", 4, "Staff Platform Engineer, Data Pipelines Team", text=THIN))
    changed = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    kept = linkedin_job(state, "Staff Platform Engineer, Data Pipelines Team", "Vandelay")
    unscored = linkedin_job(state, "Principal Platform Engineer, Reliability", "Hooli")
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    for key in (changed, kept):
        state.save_score(key, rid, FIT)
    boardfirst.backfill_text(cfg, state)
    assert set(scorestate.marks(state.db)) == {changed}  # the one whose text changed; the thin page changed none
    assert "text changed" in scorestate.marks(state.db)[changed][1]
    assert state.score(changed, rid)["stale"] is True and "stale" not in state.score(kept, rid)
    assert state.score(changed, rid)["score"] == 82  # still shown: scoring again is a decision
    assert unscored not in scorestate.marks(state.db)


# --- the step, the report and the command ----------------------------------------------------------------------------


def test_a_check_runs_it_and_says_so_in_activity(web, watchlist, cfg, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"))
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    fetch_all(cfg, state)
    assert state.find(key)[0].url.startswith("https://job-boards.greenhouse.io/vandelay/")
    said = [a for a in state.activity() if a["text"].startswith("Matched")]
    assert said and "company's own board" in said[0]["text"] and [j["key"] for j in said[0]["jobs"]] == [key]


def test_the_report_counts_what_the_text_backfill_would_do_and_writes_nothing(web, watchlist, cfg, state, capsys):
    board(web, "umbrellacorp", posting("umbrellacorp", 7, "Platform Engineer"))
    fetch_all(cfg, state)
    now = linkedin_job(state, "Platform Engineer", "Umbrella")
    later = linkedin_job(state, "Platform Engineer, Reliability", "Vandelay")
    linkedin_job(state, "Senior Platform Engineer", "Initech Staffing")
    r = boardfirst.report(cfg, state, scope="queued")
    assert r.text.keys == [now] and r.text.candidates == 3 and r.text.agency == 1 and not r.text.live
    assert boardfirst.to_dict(r)["text"]["would_relink"] == 1
    cli.main(["--config", str(watchlist), "board-first", "--scope", "queued"])
    out = capsys.readouterr().out
    assert "already have text" in out and "   1  would be relinked now" in out
    assert state.find(now)[0].url == LI.format(4100000001) and state.find(later)[0].url == LI.format(4100000002)


def test_the_command_looks_live_read_only_and_applies_only_when_asked(web, watchlist, cfg, state, capsys):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"))
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    cli.main(["--config", str(watchlist), "board-first", "--text"])
    out = capsys.readouterr().out
    assert "1 would be relinked" in out and "Dry run" in out
    assert state.find(key)[0].url == LI.format(4100000001)  # nothing written
    cli.main(["--config", str(watchlist), "board-first", "--text", "--apply"])
    assert state.find(key)[0].url == "https://job-boards.greenhouse.io/vandelay/jobs/3"
    capsys.readouterr()
    cli.main(["--config", str(watchlist), "board-first", "--text", "--format", "json"])
    done = json.loads(capsys.readouterr().out)
    assert done["candidates"] == 0 and done["relinked"] == [] and done["dry_run"] is True  # its link is the board's now
    with pytest.raises(SystemExit):
        cli.main(["--config", str(watchlist), "board-first", "--apply"])  # --apply is for --text


def test_the_note_wording_is_the_one_the_alert_link_reader_knows(web, cfg, state):
    board(web, "vandelay", posting("vandelay", 3, "Senior Platform Engineer, Infrastructure"))
    key = linkedin_job(state, "Senior Platform Engineer, Infrastructure", "Vandelay")
    boardfirst.backfill_text(cfg, state)
    note = state.find(key)[1]["note"]
    assert boardfirst._NOTED_LINK.search(note).group(1) == LI.format(4100000001)
    assert alerts.board_link(state.find(key)[0]).startswith("https://job-boards.greenhouse.io/vandelay/")
