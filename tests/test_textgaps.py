"""`jobwatch text-gaps` (textgaps.py): the jobs whose saved posting text states a pay they don't have, or ties a remote
tag to the company's offices; and the text cues it reads (text.office_tie, text.offices_named). Every company, place
and figure is made up."""

import json

import pytest

from jobwatch import cli, config, textgaps
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.text import office_tie, offices_named

TIED = ("Join our team in our Boulder, Tempe or Madison offices. This position offers the flexibility to be fully "
        "remote while working within reasonable commuting distance from any of our offices.")


@pytest.mark.parametrize(("text", "tie"), [
    (TIED, "Join our team in our Boulder, Tempe or Madison offices"),
    ("Remote, but you must live within 50 miles of one of our offices.", "live within 50 miles of one of our offices"),
    ("Work remotely within a commuting distance to one of our Initech office locations.",
     "within a commuting distance to one of our Initech office"),
    ("Fully remote. We have offices in Boulder and Tempe.", None),
    ("There is no need to live within commuting distance of our offices.", None),
    ("Python and detections. 100% remote.", None),
])
def test_the_text_cue_finds_a_remote_job_tied_to_offices(text, tie):
    assert office_tie(text) == tie


def test_the_offices_a_posting_names():
    assert offices_named(TIED) == "Boulder, Tempe or Madison"
    assert offices_named("Join us at our Boulder office.") == "Boulder"
    assert offices_named("Work from any of our offices.") == ""


def _job(n, title, description, locations=("Remote",), low=None):
    return Job("lever", "initech", str(n), title, f"https://example.com/{n}", company_name="Initech",
               locations=list(locations), remote=True, description=description, salary_min=low,
               salary_max=low)


@pytest.fixture
def stocked(watchlist):
    watchlist.write_text(watchlist.read_text().replace("exclude_titles: [contract]", "titles: [engineer]"))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    pay = "Detections in Python. The base pay range is $150,000 - $160,000 a year. " * 3
    store.sync("lever", "initech", [
        _job(1, "Security Engineer", pay),                          # pay in the text, none on the job
        _job(2, "Detection Engineer", pay, low=150000),             # pay there: nothing to do
        _job(3, "Security Engineer II", TIED * 2),                  # remote, tied to offices
        _job(4, "Office Coordinator", pay),                         # hidden by the title filter
        _job(5, "Platform Engineer", "Fully remote, anywhere in the US. " * 5),
    ])
    store.close()
    return watchlist


def test_the_scan_lists_both_gaps_and_changes_nothing(stocked, capsys):
    cfg = config.load(stocked)
    store = Store(cfg.state)
    g = textgaps.scan(cfg, store)
    assert g.looked == 4 and g.applied == 0
    assert [j.title for j, _ in g.pay] == ["Security Engineer"] and g.pay[0][1] == "$150,000–$160,000 a year"
    assert [j.title for j, _ in g.place] == ["Security Engineer II"]
    assert "offices in Boulder, Tempe or Madison: confirm Denver works first" in g.place[0][1]
    assert store.find("lever:initech:1")[0].pay() == ""  # read-only
    every = textgaps.scan(cfg, store, every=True)
    assert every.looked == 5 and len(every.pay) == 2  # the hidden one too
    store.close()
    cli.main(["-c", str(stocked), "text-gaps"])
    out = capsys.readouterr().out
    assert "Pay in the text, none on the job: 1" in out and "`jobwatch text-gaps --apply`" in out
    assert "Tagged remote, text ties it to offices: 1" in out
    cli.main(["-c", str(stocked), "text-gaps", "--format", "json"])
    assert json.loads(capsys.readouterr().out)["pay"][0]["key"] == "lever:initech:1"


def test_apply_sets_the_pays_and_never_a_place(stocked, capsys):
    cli.main(["-c", str(stocked), "text-gaps", "--apply"])
    assert "Pay in the text, none on the job: 1 (1 set)" in capsys.readouterr().out
    store = Store(config.load(stocked).state)
    assert store.find("lever:initech:1")[0].pay() == "$150K–$160K"
    assert store.find("lever:initech:3")[0].locations == ["Remote"]
    store.close()
    cli.main(["-c", str(stocked), "text-gaps"])
    assert "Pay in the text, none on the job: 0" in capsys.readouterr().out


def test_apply_writes_while_another_connection_commits_mid_scan(stocked, monkeypatch):
    """The page commits a write while the scan is still reading: the scan's pay writes must not hit "database is
    locked" (a write on a connection whose read snapshot went stale fails at once, whatever the busy timeout)."""
    cfg = config.load(stocked)
    store, page = Store(cfg.state), Store(cfg.state)
    reading_of, once = store.reading_of, []

    def reading_of_after_a_page_write(key):
        if not once:
            once.append(1)
            with page.db:
                page.db.execute("UPDATE jobs SET data=data || ' ' WHERE key='lever:initech:5'")
        return reading_of(key)

    monkeypatch.setattr(store, "reading_of", reading_of_after_a_page_write)
    assert textgaps.scan(cfg, store, apply=True).applied == 1
    page.close()
    store.close()
