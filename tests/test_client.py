"""`jobwatch client KEY NAME`: a job found through a staffing firm gets its end client named after the fact. The client
becomes its company (card, comps, health, comp, calendar), the firm stays as "via" in the title and keeps the Staffing
firm tag; the key and everything kept on the job stay; `--clear` undoes it. Every company here is made up."""

from dataclasses import replace
from datetime import date

import pytest

from jobwatch import applynext, cli, client, company, comps, config, ics, logos
from jobwatch.filters import (
    STAFFING_VIA,
    STAFFING_WARNING,
    staffing_firm,
    staffing_label,
    staffing_warning,
)
from jobwatch.store import Store

from . import test_applynext

FIRM, CLIENT, TITLE = "Initech Staffing", "Globex Health", "Principal Engineer"


@pytest.fixture
def cfg(watchlist):
    return config.load(watchlist)


@pytest.fixture
def store(cfg):
    s = Store(cfg.state)
    yield s
    s.close()


@pytest.fixture
def key(store):
    """A recruiter's job: in screening, with a note, a next step, a follow-up day and a recruiter's pay kept."""
    job = store.add(FIRM, TITLE, status="screening", note="2026-12-01: recruiter call", next_step="Wed 12/2 10 AM ET",
                    follow_up="2026-12-03", description="Our client is a health plan. Remote. $150,000 base.")
    store.set_comp(job.key, base="150K", bonus="10%")
    return job.key


def run(cfg_path, *argv):
    cli.main(["-c", str(cfg_path), "client", *argv])


def test_naming_the_client_moves_the_company_and_keeps_the_firm_as_via(store, key, watchlist, capsys):
    before = store.find(key)
    run(watchlist, key, CLIENT)
    out = capsys.readouterr().out
    job, rec = store.find(key)
    assert job.key == key and job.display_company == CLIENT and job.agency == FIRM
    assert job.title == f"{TITLE} (via {FIRM})"
    for field in ("status", "applied_at", "next_step", "follow_up", "round"):
        assert rec[field] == before[1][field]
    assert rec["note"].startswith(before[1]["note"])
    assert rec["note"].endswith(f"client named: {CLIENT}, found through {FIRM}")
    assert store.comp(key)["base"] == "150K"  # what the recruiter said stays with the job
    assert f"company: {FIRM} -> {CLIENT}" in out and f"title: {TITLE} -> {TITLE} (via {FIRM})" in out
    assert f"none kept for {CLIENT} yet" in out and "unchanged: key, status" in out


def test_the_firm_s_staffing_tag_stays_without_marking_the_client(store, key, cfg):
    assert cfg.staffing(store.find(key)[0]) == "guessed"  # "our client" in the text
    client.name_client(store, key, CLIENT)
    job = store.find(key)[0]
    assert cfg.staffing(job) == STAFFING_VIA
    assert CLIENT not in cfg.staffing_firms  # the client is never marked a staffing firm


def test_a_marked_client_company_is_still_marked(store, key, watchlist):
    client.name_client(store, key, CLIENT)
    marked, _ = config.mark_staffing(watchlist, CLIENT)
    assert marked.staffing(store.find(key)[0]) == "marked"  # your own mark of that name wins


def test_comps_and_health_use_the_client_s_name(store, key, cfg):
    store.set_health(FIRM, listing="private", rating="1.0")
    store.set_health(CLIENT, listing="public", rating="4.5")
    client.name_client(store, key, CLIENT)
    assert comps.company_of(store, key) == CLIENT  # `jobwatch health KEY` and `comp KEY` name the client
    row = comps.view(cfg, store, ("screening",))["opportunities"][0]
    assert row["company"] == CLIENT and row["health"]["rating"] == "4.5" and row["health"]["name"] == CLIENT
    assert row["staffing"] == STAFFING_VIA and row["title"].endswith(f"(via {FIRM})")
    assert row["comp"]["base"] == "150K"


def test_the_calendar_names_the_client_and_keeps_the_events_uid(store, key):
    uids = lambda: [x for x in ics.calendar(store.applications(), today=date(2026, 12, 1)).splitlines()  # noqa: E731
                    if x.startswith("UID:")]
    before = uids()
    client.name_client(store, key, CLIENT)
    feed = ics.calendar(store.applications(), today=date(2026, 12, 1))
    assert uids() == before and CLIENT in feed and f"{FIRM} —" not in feed


def test_the_card_says_who_the_client_is(store, key, watchlist, capsys):
    run(watchlist, key, CLIENT)
    capsys.readouterr()
    cli.main(["-c", str(watchlist), "show", key])
    out = capsys.readouterr().out
    assert f"Company: {CLIENT}" in out and f"# {TITLE} (via {FIRM})" in out and f"via {FIRM}:" in out


def test_clear_puts_the_firm_back_and_takes_the_via_off(store, key, watchlist, capsys):
    before = store.find(key)[0]
    run(watchlist, key, CLIENT)
    run(watchlist, key, "--clear")
    out = capsys.readouterr().out
    job, rec = store.find(key)
    assert (job.company_name, job.agency, job.title) == (FIRM, "", before.title)
    assert f"company: {CLIENT} -> {FIRM}" in out
    assert rec["note"].endswith(f"client cleared: back to {FIRM} (the client was {CLIENT})")
    assert store.find(key)[1]["status"] == "screening"


def test_an_empty_name_clears_too(store, key, watchlist):
    run(watchlist, key, CLIENT)
    run(watchlist, key, "")
    assert store.find(key)[0].agency == ""


def test_a_second_name_changes_the_client_and_keeps_the_first_firm(store, key, watchlist):
    run(watchlist, key, "Hooli Care")
    run(watchlist, key, CLIENT)
    job = store.find(key)[0]
    assert (job.display_company, job.agency, job.title) == (CLIENT, FIRM, f"{TITLE} (via {FIRM})")


def test_the_same_client_again_changes_nothing(store, key, watchlist, capsys):
    run(watchlist, key, CLIENT)
    note = store.find(key)[1]["note"]
    run(watchlist, key, CLIENT)
    assert f"the client is already {CLIENT}" in capsys.readouterr().out
    assert store.find(key)[1]["note"] == note


def test_a_title_that_already_says_via_is_not_given_a_second_one(store, watchlist):
    job = store.add(FIRM, f"{TITLE} (contract, via {FIRM})", status="screening")
    run(watchlist, job.key, CLIENT)
    assert store.find(job.key)[0].title == f"{TITLE} (contract, via {FIRM})"


def test_the_firm_s_own_name_is_refused(store, key, watchlist):
    with pytest.raises(ValueError, match="is the staffing firm"):
        client.name_client(store, key, "initech staffing, inc.")
    with pytest.raises(ValueError, match="no client named"):
        client.name_client(store, key, "", clear=True)
    assert store.find(key)[0].agency == ""


def test_a_job_from_a_board_is_refused(store):
    from jobwatch.models import Job
    job = Job(source="greenhouse", company="acme", id="7", title="Engineer", url="https://x.example/7")
    store.keep(job)
    with pytest.raises(ValueError, match="comes from its board"):
        client.name_client(store, job.key, CLIENT)


# -- what a job whose client is named says: "via <firm>", never "Staffing firm" or "ask the client's name"

def test_a_job_through_a_marked_firm_is_via_it_not_marked_itself(store, key, watchlist):
    """The job's board name is the firm's (initech-staffing), so a mark of the firm used to make the client "marked"."""
    marked, _ = config.mark_staffing(watchlist, FIRM)
    client.name_client(store, key, CLIENT)
    assert marked.staffing(store.find(key)[0]) == STAFFING_VIA


def test_the_words_say_via_the_firm_and_no_longer_ask_for_the_client(store, key, cfg, watchlist, capsys):
    assert staffing_label(STAFFING_VIA, FIRM) == f"via {FIRM}" and staffing_label("marked", FIRM) == "Staffing firm"
    assert staffing_warning("guessed", FIRM) == STAFFING_WARNING  # only a named client changes the words
    client.name_client(store, key, CLIENT)
    job = store.find(key)[0]
    assert staffing_firm(job, cfg.staffing_firms) == f"via {FIRM}: ask full-time vs contract (W-2, C2C)"
    cli.main(["-c", str(watchlist), "show", key])
    out = capsys.readouterr().out
    assert f"Check: via {FIRM}: ask full-time vs contract" in out and f"\nvia {FIRM}: Found through" in out
    assert "ask the client's name" not in out and "Staffing firm:" not in out
    text = comps.text(comps.view(cfg, store, ("screening",)))
    assert f"via {FIRM}: " in text and "ask the client's name" not in text


def test_apply_next_flags_it_via_the_firm(store, cfg):
    job = test_applynext.job(1, company=CLIENT)
    job.agency = FIRM
    got = applynext.order(cfg, store, [test_applynext.entry(job)], now=test_applynext.NOW)
    assert [(r.rule, r.text) for r in got.ranked[0].flags] == [("staffing", f"via {FIRM}: ask full-time vs contract")]


def test_the_page_and_the_tools_get_the_firm_s_name(store, key, cfg):
    client.name_client(store, key, CLIENT)
    row = comps.view(cfg, store, ("screening",))["opportunities"][0]
    assert (row["staffing"], row["agency"]) == (STAFFING_VIA, FIRM)
    assert company.view(cfg, store, CLIENT)["jobs"][0]["agency"] == FIRM


def test_the_clients_logo_is_never_looked_for_on_the_firm_s_site(store, key):
    client.name_client(store, key, CLIENT)
    job = store.find(key)[0]
    assert logos._names(replace(job, agency="")) == {logos.key(CLIENT), logos.key(FIRM)}  # the board is the firm's
    assert logos._names(job) == {logos.key(CLIENT)}
    assert [site for site, _ in logos.sites([job])] == ["globexhealth.com"]
