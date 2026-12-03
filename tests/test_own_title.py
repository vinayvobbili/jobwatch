"""A job's title, changed by the person (`jobwatch mark KEY --title`, or the card's Edit): a candidacy can move to
another role during a process. Theirs shows everywhere and survives later board reads; the posting's is kept, shown as
"posted as", and still used to match the job against boards, filters, emails and duplicates. All names are made up."""

from datetime import date, timedelta
from email.message import EmailMessage

import pytest

from jobwatch import alerts, cli, client, comps, config, dupes, filters, inbox, interviews
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.web import ApiError, App

POSTED, MINE = "Senior Platform Engineer", "Lead Software Engineer"
KEY = "greenhouse:globex:4100"


def posting(title=POSTED, id_="4100", **more) -> Job:
    return Job(source="greenhouse", company="globex", id=id_, title=title, company_name="Globex",
               url=f"https://job-boards.greenhouse.io/globex/jobs/{id_}", locations=["Remote"],
               description="Build the platform.", **more)


@pytest.fixture
def cfg(watchlist):
    return config.load(watchlist)


@pytest.fixture
def store(cfg):
    s = Store(cfg.state)
    yield s
    s.close()


@pytest.fixture
def applied(store):
    """An application, in interviews, for a role a watched board posts."""
    store.sync("greenhouse", "globex", [posting()])
    store.set_status([KEY], "interviewing", note="2026-11-02: recruiter call", on="2026-11-01")
    return KEY


def titles(store, key=KEY):
    job = store.find(key)[0]
    return job.title, job.posted_title


def soon() -> str:
    """A next step naming a call a few days from now."""
    day = date.today() + timedelta(days=3)
    return f"Panel interview {day:%a} {day.month}/{day.day} 10:00 AM ET"


def test_a_job_keeps_its_posted_title_beside_yours(store, applied):
    job, before = store.set_title(applied, f"  {MINE} ")
    assert (job.title, job.posted_as, before) == (MINE, POSTED, POSTED)
    assert titles(store) == (MINE, POSTED)
    assert store.titles([applied]) == {applied: MINE}
    assert [j.key for j, _ in store.search("lead software")] == [applied]
    assert [j.key for j, _ in store.search("senior platform")] == [applied]  # the posting's still finds it
    assert f"# {MINE}\n" in job.to_text() and f"Posted as: {POSTED}\n" in job.to_text()


def test_an_ordinary_job_says_nothing_of_posted_titles(store, applied):
    job = store.find(applied)[0]
    assert job.posted_as == "" and job.titles == (POSTED,) and job.listed_title == POSTED
    assert "posted_title" not in job.to_dict() and "Posted as" not in job.to_text()


@pytest.mark.parametrize("back", ["", "   ", POSTED])
def test_an_empty_title_or_the_posted_one_clears_yours(store, applied, back):
    store.set_title(applied, MINE)
    job, before = store.set_title(applied, back)
    assert before == MINE and titles(store) == (POSTED, "")
    assert "posted_title" not in job.to_dict()


def test_a_second_title_keeps_the_posting_s_as_posted(store, applied):
    store.set_title(applied, MINE)
    store.set_title(applied, "Staff Software Engineer")
    assert titles(store) == ("Staff Software Engineer", POSTED)


def test_your_title_survives_a_board_read(store, applied):
    store.set_title(applied, MINE)
    fresh = posting()
    assert store.sync("greenhouse", "globex", [fresh]) == []
    assert titles(store) == (MINE, POSTED)
    assert fresh.title == MINE  # what the check goes on to show is the job as kept


def test_a_renamed_posting_updates_posted_as_only(store, applied):
    store.set_title(applied, MINE)
    store.sync("greenhouse", "globex", [posting("Principal Platform Engineer")])
    assert titles(store) == (MINE, "Principal Platform Engineer")
    store.sync("greenhouse", "globex", [posting(MINE)])  # the company renames its posting to your title
    job = store.find(KEY)[0]
    assert job.title == MINE and job.posted_as == ""  # nothing to point out
    store.sync("greenhouse", "globex", [posting()])
    assert titles(store) == (MINE, POSTED)  # and yours still stands


def test_your_title_survives_a_read_from_the_link_and_a_stale_copy(store, applied):
    stale = store.find(applied)[0]  # read before the title changed, as a long check holds it
    store.set_title(applied, MINE)
    store.update(stale)
    assert titles(store) == (MINE, POSTED)
    store.keep(posting())
    assert titles(store) == (MINE, POSTED)
    store.replace_text(applied, "A fuller text.")
    assert titles(store) == (MINE, POSTED)


def test_a_copy_read_before_the_title_was_cleared_does_not_bring_it_back(store, applied):
    store.set_title(applied, MINE)
    stale = store.find(applied)[0]
    store.set_title(applied, "")
    store.update(stale)
    assert titles(store) == (POSTED, "")


def test_a_board_s_own_reading_sees_the_posted_title(store, applied):
    """A searched board hands a job it read before back to the next sync: it must be the posting's."""
    store.set_title(applied, MINE)
    known = store.known_jobs("greenhouse", "globex")
    assert [(j.title, j.posted_title) for j in (known[applied], *known.values())] == [(POSTED, "")] * 2
    store.sync("greenhouse", "globex", [known[applied]])
    assert titles(store) == (MINE, POSTED)


def test_filters_judge_the_posting(store, applied):
    store.set_title(applied, "Engineering Manager")
    job = store.find(applied)[0]
    f = filters.Filters(titles=["platform"], exclude_titles=["manager"])
    assert filters.rejection(job, f) is None
    assert [j.key for j, _ in store.board_rows([("greenhouse", "globex")],
                                              title_ok=lambda _s, _c, t: t == POSTED)] == [applied]


@pytest.mark.parametrize("title", [POSTED, MINE])
def test_a_new_posting_under_either_title_is_still_a_possible_duplicate(store, applied, title):
    store.set_title(applied, MINE)
    new = store.add("Globex", title, url="https://example.com/jobs/new", status="new")
    match = dupes.check(store, new.key)
    assert match and match.other.key == applied and match.why == dupes.SAME_TITLE


def test_a_req_in_the_posted_title_still_matches(store):
    old = store.add("Umbrella", "Data Engineer (R-0451236)")
    store.set_title(old.key, MINE)
    new = store.add("Umbrella", "Analytics Engineer", url="https://example.com/jobs/9", status="new",
                    description="Job ID: R-0451236")
    match = dupes.check(store, new.key)
    assert match and match.other.key == old.key and match.strong


def test_alerts_and_emails_still_find_the_job_by_the_posted_title(store, applied):
    store.set_title(applied, MINE)
    tracked = alerts._Tracked(store)
    assert tracked.match("Globex", POSTED) == applied and tracked.match("Globex", MINE) == applied
    store.add("Globex", "Field Marketing Lead")
    for title in (POSTED, MINE):
        mail = EmailMessage()
        mail["From"], mail["Subject"] = "Globex Talent <talent@globex.com>", f"Your application: {title}"
        mail.set_content(f"Thank you for applying to the {title} role at Globex.")
        found, why = inbox.match(inbox.read(mail), store.applications())
        assert found and found.job.key == applied and "title" in found.why, why


def test_naming_a_client_keeps_both_titles(store):
    job = store.add("Initech Staffing", POSTED)
    store.set_title(job.key, MINE)
    client.name_client(store, job.key, "Globex Health")
    assert titles(store, job.key) == (f"{MINE} (via Initech Staffing)", f"{POSTED} (via Initech Staffing)")
    client.name_client(store, job.key, "", clear=True)
    assert titles(store, job.key) == (MINE, POSTED)


# -- the command line

def run(watchlist, *argv):
    cli.main(["-c", str(watchlist), *argv])


def test_mark_title_sets_and_clears_it(store, applied, watchlist, capsys):
    run(watchlist, "mark", applied, "--title", MINE, "--add-note", "moved to another role")
    out = capsys.readouterr().out
    assert f'title: {POSTED} -> {MINE} (posted as {POSTED})' in out
    job, rec = store.find(applied)
    assert (job.title, rec["status"], rec["applied_at"]) == (MINE, "interviewing", "2026-11-01")
    assert rec["note"].startswith("2026-11-02: recruiter call ") and rec["note"].endswith("moved to another role")
    run(watchlist, "mark", applied, "--title", "")
    assert f"title: {MINE} -> {POSTED} (as posted)" in capsys.readouterr().out
    assert titles(store) == (POSTED, "")


def test_the_lists_show_yours_with_the_posted_one_beside_it(store, applied, watchlist, capsys):
    store.set_title(applied, MINE)
    for argv, hint in ((["apps"], "posted as "), (["show", applied], "Posted as: "),
                       (["search", "globex"], "posted as "), (["comps"], "posted as "),
                       (["company", "Globex"], "posted as "), (["rounds", applied], "posted as ")):
        run(watchlist, *argv)
        out = capsys.readouterr().out
        assert MINE in out and hint + POSTED in out, argv


def test_a_title_is_for_one_job(store, applied, watchlist):
    other = store.add("Globex", "Field Marketing Lead")
    for argv in ((applied, other.key, "--title", MINE), ("skipped", "--company", "Globex", "--title", MINE),
                 ("skipped", "--company", "Globex", "--title", "")):  # an empty one too: it would clear them all
        with pytest.raises(SystemExit, match="--title is for one job"):
            run(watchlist, "mark", *argv)
    assert titles(store) == (POSTED, "")


# -- the page

def test_the_page_edits_the_title_and_says_what_was_posted(store, applied, watchlist):
    app = App(watchlist)
    app.post_track({"key": applied, "title": MINE})
    [row] = app.get_applications({})["applications"]
    assert (row["title"], row["posted_as"]) == (MINE, POSTED)
    got = app.get_job({"key": [applied]})
    assert (got["title"], got["posted_as"]) == (MINE, POSTED)
    store.track(applied, next_step=soon(), round="technical")
    [iv] = app.get_interviews({})["interviews"]
    assert (iv["title"], iv["posted_as"]) == (MINE, POSTED)
    opp = next(r for r in comps.view(config.load(watchlist), store)["opportunities"] if r["key"] == applied)
    assert (opp["title"], opp["posted_as"]) == (MINE, POSTED)
    app.post_track({"key": applied, "note": "kept"})  # a save without a title leaves it
    assert titles(store) == (MINE, POSTED)
    app.post_track({"key": applied, "title": ""})
    [row] = app.get_applications({})["applications"]
    assert (row["title"], row["posted_as"]) == (POSTED, None)


def test_the_page_refuses_a_title_that_is_not_text(applied, watchlist):
    with pytest.raises(ApiError, match="title"):
        App(watchlist).post_track({"key": applied, "title": 7})


def test_an_upcoming_interview_carries_it(store, applied):
    store.set_title(applied, MINE)
    store.track(applied, next_step=soon(), round="technical")
    [i] = interviews.upcoming(store.applications(), stored=store.rounds_for())
    shown = interviews.to_dict(i, None)
    assert (shown["title"], shown["posted_as"]) == (MINE, POSTED)
