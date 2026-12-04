"""An on-site job that a search for "remote" tagged remote: what a LinkedIn alert's search says counts only for a
card that names no city and no other workplace, and never against what jobwatch already knows; `jobwatch place`
corrects a record, and `jobwatch text-gaps` lists the ones tagged on a search's word alone. Made-up data."""

import json
import sqlite3

import pytest

from jobwatch import alerts, cli, config
from jobwatch.store import Store

from .test_alerts import FIXTURES, Pages, by_title

pytestmark = pytest.mark.usefixtures("alert_week")
FIELD = "Field Engineer @ Umbrella LLC"
SENIOR = "Senior Software Engineer, Platform @ Acme Inc."
LONDON = "Account Executive @ Acme Inc."


def _email(card: str = "United States", searched: bool = False) -> str:
    """The saved LinkedIn alert, the Field Engineer card at `card`; `searched`: the alert's search has the word
    "remote" among its keywords."""
    raw = (FIXTURES / "linkedin.eml").read_text().replace("United States (Remote)", card)
    if searched:
        raw = raw.replace("keywords=Software%20Engineer", "keywords=%22software+engineer%22+remote")
    return raw


def _take(watchlist, raw: str):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    return store, by_title(alerts.intake(cfg, store, [alerts.message(raw)], page=Pages(), follow=False))


@pytest.mark.parametrize(("place", "left_to_the_search"), [
    ("", True), ("United States", True), ("Colorado, United States", True), ("Boulder, CO", False),
    ("United States (On-site)", False), ("United States (Hybrid)", False),
])
def test_which_cards_leave_remote_to_the_search(place, left_to_the_search):
    assert alerts.unplaced(place) is left_to_the_search


def test_a_search_for_the_word_remote_marks_only_the_cards_that_name_no_place(web, watchlist):
    store, found = _take(watchlist, _email(searched=True))
    assert found[FIELD].job.remote                     # a country alone: the search is what there is
    assert found[SENIOR].job.remote                    # the card says (Remote) itself
    assert not found[LONDON].job.remote                # a city, and (On-site)
    store.close()


def test_a_card_naming_a_city_stays_unmarked_by_such_a_search(web, watchlist):
    store, found = _take(watchlist, _email("Boulder, CO", searched=True))
    assert not found[FIELD].job.remote
    store.close()


def test_a_later_search_alone_never_marks_a_job_known_to_be_in_a_city(web, watchlist):
    store, first = _take(watchlist, _email("Boulder, CO"))
    key = first[FIELD].key
    store.close()
    store, again = _take(watchlist, _email(searched=True))
    assert again[FIELD].result == "known" and not store.find(key)[0].remote
    store.close()


def test_a_job_set_as_on_site_is_not_marked_again_even_by_a_card_saying_remote(web, watchlist, capsys):
    store, first = _take(watchlist, _email(searched=True))
    key = first[FIELD].key
    assert store.find(key)[0].remote
    store.close()
    cli.main(["-c", str(watchlist), "place", key, "Boulder, CO", "Tempe, AZ", "--onsite", "--reason",
              "from the posting"])
    assert "place: United States" in capsys.readouterr().out
    for raw in (_email(searched=True), _email("United States (Remote)")):
        store, again = _take(watchlist, raw)
        job = store.find(key)[0]
        assert again[FIELD].result == "known" and job.remote is False
        assert job.locations == ["Boulder, CO", "Tempe, AZ"]
        store.close()
    store = Store(config.load(watchlist).state)
    assert "Place set to Boulder, CO; Tempe, AZ, on-site, from the posting (it was United States (Remote))" in (
        store.find(key)[1]["note"])
    store.close()


def _older_write(path, key: str, **data):
    """A write as an older jobwatch still running makes it: the job's data replaced, knowing nothing of a place set
    by hand."""
    db = sqlite3.connect(path)
    with db:
        was = json.loads(db.execute("SELECT data FROM jobs WHERE key=?", (key,)).fetchone()[0])
        db.execute("UPDATE jobs SET data=?, slim=NULL WHERE key=?", (json.dumps({**was, **data}), key))
    db.close()


def test_a_place_set_by_hand_holds_against_a_stale_copy_and_an_older_jobwatch(web, watchlist, capsys):
    store, first = _take(watchlist, _email(searched=True))
    key, path = first[FIELD].key, config.load(watchlist).state
    stale = store.find(key)[0]
    assert stale.remote
    cli.main(["-c", str(watchlist), "place", key, "Boulder, CO", "Tempe, AZ", "--onsite"])
    store.update(stale)                                    # read before the correction, written after it
    assert (store.job(key).remote, store.job(key).locations) == (False, ["Boulder, CO", "Tempe, AZ"])
    store.keep(stale)
    assert store.job(key).remote is False
    _older_write(path, key, remote=True, locations=["United States"], department="Field")
    job = store.job(key)
    assert (job.remote, job.locations) == (False, ["Boulder, CO", "Tempe, AZ"])
    assert job.department == "Field"                       # the rest of that write stands
    assert not any("(Remote)" in p for p in job.places)
    cli.main(["-c", str(watchlist), "place", key, "--remote"])  # you can still change your mind
    _older_write(path, key, remote=False, locations=[])
    assert (store.job(key).remote, store.job(key).locations) == (True, ["Boulder, CO", "Tempe, AZ"])
    store.close()


def test_only_what_was_set_by_hand_holds(web, watchlist, capsys):
    store, first = _take(watchlist, _email("Boulder, CO"))
    key, path = first[FIELD].key, config.load(watchlist).state
    cli.main(["-c", str(watchlist), "place", key, "--onsite"])  # nothing about the places
    _older_write(path, key, remote=True, locations=["Tempe, AZ"])
    assert (store.job(key).remote, store.job(key).locations) == (False, ["Tempe, AZ"])
    store.close()


def test_a_place_set_by_hand_goes_along_when_two_entries_are_merged(web, watchlist, capsys):
    store, first = _take(watchlist, _email("Boulder, CO"))
    key = first[FIELD].key
    other = store.add("Umbrella LLC", "Field Engineer II", status="new")
    cli.main(["-c", str(watchlist), "place", key, "Tempe, AZ", "--onsite"])
    store.set_description(other.key, "Fix things in the field. " * 5)
    copy = store.job(other.key)
    copy.remote = True
    store.update(copy)
    store.merge_jobs(key, other.key, old_leads=False)
    assert (store.job(other.key).remote, store.job(other.key).locations) == (False, ["Tempe, AZ"])
    held = store.db.execute("SELECT key FROM place_by_hand").fetchall()
    assert [r["key"] for r in held] == [other.key]
    with store.db:
        store.db.execute("DELETE FROM jobs WHERE key=?", (other.key,))
    assert not store.db.execute("SELECT 1 FROM place_by_hand").fetchone()  # gone with its job
    store.close()


def test_on_site_takes_the_remote_words_off_the_places_it_has(web, watchlist, capsys):
    store, first = _take(watchlist, _email("Boulder, CO (Remote)"))
    key = first[FIELD].key
    store.close()
    cli.main(["-c", str(watchlist), "place", key, "--onsite"])
    store = Store(config.load(watchlist).state)
    job = store.find(key)[0]
    assert job.locations == ["Boulder, CO"] and job.remote is False
    store.close()
    capsys.readouterr()
    cli.main(["-c", str(watchlist), "place", key, "--onsite"])
    assert "is already Boulder, CO, on-site" in capsys.readouterr().out


def test_place_needs_something_to_set_and_leaves_a_boards_job_to_its_board(web, watchlist, capsys):
    store, first = _take(watchlist, _email("Boulder, CO"))
    key = first[FIELD].key
    store.close()
    cli.main(["-c", str(watchlist), "fetch"])
    capsys.readouterr()
    for args, why in ((["place", key], "give the places"),
                      (["place", "greenhouse:acme:101", "--onsite"], "comes from its board")):
        with pytest.raises(SystemExit) as stopped:
            cli.main(["-c", str(watchlist), *args])
        assert why in str(stopped.value.code) + capsys.readouterr().err


def test_text_gaps_lists_the_jobs_remote_on_a_searchs_word_alone(web, watchlist, capsys):
    store, first = _take(watchlist, _email("Boulder, CO"))
    field, senior = first[FIELD].key, first[SENIOR].key
    for key in (field, senior):
        store.set_description(key, "Fix things in the field, from our workshop. " * 5)
    store.set_place(field, ["Boulder, CO"], True)  # as an earlier version kept it
    store.close()
    cli.main(["-c", str(watchlist), "text-gaps", "--all", "--format", "json"])
    got = json.loads(capsys.readouterr().out)["alert"]
    assert [(r["key"], r["found"]) for r in got] == [(field, "Boulder, CO")]  # the other card itself says (Remote)
    store = Store(config.load(watchlist).state)
    store.set_description(field, "Fix things in the field. This role is fully remote. " * 5)
    store.close()
    cli.main(["-c", str(watchlist), "text-gaps", "--all"])
    assert "Tagged remote on a LinkedIn alert's word alone, a city named: 0" in capsys.readouterr().out


def test_text_gaps_lists_a_job_a_linkedin_search_tagged_after_it_came_another_way(web, watchlist, capsys):
    store = Store(config.load(watchlist).state)
    job = store.add("Initech", "Field Engineer", status="new")
    store.set_description(job.key, "Fix things in the field, from our workshop. " * 5)
    tagged = store.job(job.key)
    tagged.locations, tagged.remote = ["Boulder, CO"], True
    store.update(tagged)
    cli.main(["-c", str(watchlist), "text-gaps", "--all", "--format", "json"])
    assert not json.loads(capsys.readouterr().out)["alert"]  # no alert named it
    store.saw(job.key, "linkedin-alert")
    cli.main(["-c", str(watchlist), "text-gaps", "--all", "--format", "json"])
    assert [r["key"] for r in json.loads(capsys.readouterr().out)["alert"]] == [job.key]
    store.close()
