"""A person's LinkedIn profile link on its own (`jobwatch rounds KEY --profile "Name=URL"`): for someone you are
meeting, so the card's With line opens their profile, without making them a contact: they never show on Referrals, in
"You know" lines or as someone to ask for a referral. No network; every person and company is made up."""

import json

import pytest

from jobwatch import cardfields, cli, config, contacts, referrals, watch
from jobwatch.contacts import Contacts, clean_link, link_of, parse_link
from jobwatch.store import Store

from .conftest import TOKEN, request
from .test_contacts import add_connections
from .test_referrals import connections  # noqa: F401 (fixture)

SLUG = "https://www.linkedin.com/in/example-dana"


def test_a_link_is_checked_and_tidied():
    assert clean_link("  Dana   Lee ", " Initech  Inc ", "linkedin.com/in/Example-Dana/?utm=x") == {
        "name": "Dana Lee", "company": "Initech Inc", "url": SLUG}
    for bad, match in [(("", "Initech", SLUG), "needs a name"), (("Dana Lee", " , ", SLUG), "needs a company"),
                       (("Dana Lee", "Initech", "https://example.com/dana"), "linkedin.com/in/"),
                       (("Dana Lee", "Initech", ""), "linkedin.com/in/")]:
        with pytest.raises(ValueError, match=match):
            clean_link(*bad)


def test_the_argument_is_a_name_and_a_link_or_an_empty_link_to_forget_it():
    assert parse_link("Dana Lee=linkedin.com/in/example-dana?x=1") == ("Dana Lee", "linkedin.com/in/example-dana?x=1")
    assert parse_link(" Dana Lee = ") == ("Dana Lee", "")
    for bad in ("Dana Lee", "=linkedin.com/in/example-dana"):
        with pytest.raises(ValueError, match="Name=URL"):
            parse_link(bad)


def test_the_store_keeps_one_link_for_a_name_at_a_company_however_it_is_spelled(tmp_path):
    store = Store(tmp_path / "s.db")
    store.set_profile_link("Dana Lee", "Initech", "linkedin.com/in/example-old")
    store.set_profile_link("dana  lee", "Initech Inc", SLUG)  # the same person: replaced, not added twice
    store.set_profile_link("Dana Lee", "Globex", "linkedin.com/in/example-other")
    assert sorted((p["company"], p["url"]) for p in store.profile_links()) == [
        ("Globex", "https://www.linkedin.com/in/example-other"), ("Initech Inc", SLUG)]
    assert store.added_people() == []  # not a contact
    assert store.remove_profile_link("Dana Lee", "Initech, LLC") is True
    assert store.remove_profile_link("Dana Lee", "Initech") is False
    assert [p["company"] for p in store.profile_links()] == ["Globex"]
    store.close()


def test_a_link_is_for_the_name_at_that_company_only():
    links = [{"name": "Dana Lee", "company": "Initech Inc", "url": SLUG}]
    assert link_of(links, "dana lee", ("Initech", "initech")) == SLUG
    assert link_of(links, "Dana Lee", ("Globex",)) is None
    assert link_of(links, "Sam Ortiz", ("Initech",)) is None


def test_the_card_links_a_saved_profile_ahead_of_a_search_and_of_a_connection():
    links = [{"name": "Dana Lee", "company": "Initech", "url": SLUG}]
    got = cardfields.who_list("Dana Lee (SVP), Sam Ortiz", ("Initech",), None, links)
    assert (got[0]["kind"], got[0]["url"]) == ("profile", SLUG)
    assert got[1]["kind"] == "search"
    pals = Contacts([{"name": "Dana Lee", "company": "Initech", "position": "",
                      "url": "https://www.linkedin.com/in/example-namesake"}])
    assert cardfields.who_list("Dana Lee", ("Initech",), pals, links)[0]["url"] == SLUG  # what you saved wins
    assert contacts.person_search("Sam Ortiz", "Initech") == got[1]["url"]


@pytest.fixture
def applied(web, watchlist, connections):  # noqa: F811
    add_connections(watchlist, connections)
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)
    job = next(j for j, _ in store.jobs() if j.display_company == "Acme")
    store.set_status([job.key], "interviewing")
    yield cfg, store, job
    store.close()


def run(watchlist, *argv):
    cli.main(["-c", str(watchlist), *argv])


def test_rounds_profile_saves_the_link_and_makes_no_contact(applied, watchlist, capsys):
    cfg, store, job = applied
    before = referrals.view(cfg, store)
    run(watchlist, "rounds", job.key, "--add", "technical", "--date", "+3", "--with",
        "Dana Lee (SVP), Sam Ortiz", "--profile", "Dana Lee=linkedin.com/in/example-dana",
        "--profile", "Sam Ortiz=linkedin.com/in/example-sam")
    out = capsys.readouterr().out
    assert f"Dana Lee at Acme: {SLUG}" in out and "Sam Ortiz at Acme" in out
    assert "no round of this application names" not in out
    assert {p["name"] for p in store.profile_links()} == {"Dana Lee", "Sam Ortiz"}
    assert store.added_people() == []
    after = referrals.view(cfg, store)
    assert [p["name"] for p in after["people"]] == [p["name"] for p in before["people"]]
    known = watch.load_contacts(cfg, store)
    assert not {"Dana Lee", "Sam Ortiz"} & {p["name"] for p in known.everyone}


def test_rounds_profile_notes_a_name_no_round_has_and_forgets_on_an_empty_link(applied, watchlist, capsys):
    _, store, job = applied
    run(watchlist, "rounds", job.key, "--profile", "Pat Kim=linkedin.com/in/example-pat")
    assert "no round of this application names Pat Kim" in capsys.readouterr().out
    run(watchlist, "rounds", job.key, "--profile", "Pat Kim=")
    assert "Forgot Pat Kim's profile link" in capsys.readouterr().out
    assert store.profile_links() == []
    with pytest.raises(SystemExit, match="no profile link is saved for Pat Kim"):
        run(watchlist, "rounds", job.key, "--profile", "Pat Kim=")


def test_a_bad_profile_writes_nothing(applied, watchlist):
    _, store, job = applied
    with pytest.raises(SystemExit, match="LinkedIn link looks like"):
        run(watchlist, "rounds", job.key, "--add", "technical", "--profile",
            "Dana Lee=linkedin.com/in/example-dana", "--profile", "Sam Ortiz=https://example.com/sam")
    assert store.profile_links() == [] and not store.rounds_for([job.key]).get(job.key)
    with pytest.raises(SystemExit, match="--profile"):
        run(watchlist, "rounds", "--backfill", "--profile", "Dana Lee=linkedin.com/in/example-dana")


def test_the_page_card_opens_the_saved_profile(server, watchlist, capsys):
    ok = {"X-Jobwatch-Token": TOKEN}
    request(server, "POST", "/api/fetch", {}, headers=ok)
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    job = next(j for j, _ in store.jobs() if j.display_company == "Acme")
    store.set_status([job.key], "interviewing")
    store.close()
    run(watchlist, "rounds", job.key, "--add", "technical", "--date", "+3", "--with", "Dana Lee",
        "--profile", "Dana Lee=linkedin.com/in/example-dana")
    status, body = request(server, "GET", "/api/applications", headers=ok)
    assert status == 200
    card = next(a for a in json.loads(body)["applications"] if a["key"] == job.key)["card"]
    assert [(p["name"], p["kind"], p["url"]) for p in card["with"]] == [("Dana Lee", "profile", SLUG)]
