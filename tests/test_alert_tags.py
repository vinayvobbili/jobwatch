"""The remote tag a LinkedIn alert's search put on jobs that name a city: a new alert can't set it that way (a metro
area is a city too), and `jobwatch place --alert-tags` corrects the ones tagged before. Made-up data."""

import pytest

from jobwatch import alerts, cli, config
from jobwatch.store import Store

from .test_alerts import by_title
from .test_remote_place import FIELD, _email, _take

pytestmark = pytest.mark.usefixtures("alert_week")


@pytest.mark.parametrize("place", ["Boulder, CO", "Greater Boulder Area", "Denver Metropolitan Area",
                                   "Boulder-Longmont Area", "New York City Metropolitan Area"])
def test_a_new_alert_for_remote_jobs_never_tags_a_card_that_names_a_city(web, watchlist, place):
    store, found = _take(watchlist, _email(place, searched=True))
    assert not found[FIELD].job.remote
    store.close()


def _tagged(store: Store, title: str, location: str, text: str = "", status: str = "new"):
    """A job as an older jobwatch left it: seen in a LinkedIn alert, naming a city, tagged remote."""
    job = store.add("Initech", title, status=status, location=location)
    store.saw(job.key, "linkedin-alert", "")
    copy = store.job(job.key)
    copy.remote, copy.description = True, text
    store.update(copy)
    return job.key


def test_place_alert_tags_sets_what_a_jobs_own_words_say_and_otherwise_only_drops_the_tag(watchlist, capsys):
    store = Store(config.load(watchlist).state)
    keys = {
        "place": _tagged(store, "Data Engineer", "Boulder, CO (Hybrid)", "Build pipelines."),
        "title": _tagged(store, "On-Campus Instructor", "Boulder, CO", "Teach two courses.", status="queued"),
        "text": _tagged(store, "Platform Engineer", "Tempe, AZ", "This is a hybrid role: 3 days a week in the office."),
        "silent": _tagged(store, "Site Engineer", "Tempe, AZ", "You will run our hybrid cloud for on-site customers."),
        "blank": _tagged(store, "QA Engineer", "Tempe, AZ"),
        "says": _tagged(store, "Cloud Engineer", "Tempe, AZ", "A remote position."),  # its posting says remote: kept
        "header": _tagged(store, "Network Engineer", "Tempe, AZ", "Network Engineer. Tempe, AZ, on-site, full-time."),
    }

    def state():
        return {name: (store.job(k).remote, store.job(k).locations) for name, k in keys.items()}

    before = state()
    cli.main(["-c", str(watchlist), "place", "--alert-tags"])
    said = capsys.readouterr().out
    assert "a city named: 6" in said and "--alert-tags --apply" in said and keys["says"] not in said
    assert state() == before  # a dry run
    cli.main(["-c", str(watchlist), "place", "--alert-tags", "--apply"])
    capsys.readouterr()
    assert state() == {
        "place": (False, ["Boulder, CO (Hybrid)"]), "title": (False, ["Boulder, CO"]),
        "text": (False, ["Tempe, AZ (Hybrid)"]), "silent": (None, ["Tempe, AZ"]), "blank": (True, ["Tempe, AZ"]),
        "says": (True, ["Tempe, AZ"]), "header": (False, ["Tempe, AZ"]),
    }
    held = {r["key"] for r in store.db.execute("SELECT key FROM place_by_hand")}
    # what was said holds; a dropped tag claims nothing
    assert held == {keys["place"], keys["title"], keys["text"], keys["header"]}
    assert "Remote tag dropped" in store.find(keys["silent"])[1]["note"]
    assert "its title says on-site" in store.find(keys["title"])[1]["note"]
    assert store.find(keys["title"])[1]["status"] == "queued"
    cli.main(["-c", str(watchlist), "place", "--alert-tags", "--apply"])  # again: nothing left to change
    assert "a city named: 1" in capsys.readouterr().out
    store.close()


def test_a_dropped_tag_stays_off_when_the_search_names_the_job_again(web, watchlist):
    store, first = _take(watchlist, _email("Boulder, CO"))
    key = first[FIELD].key
    copy = store.job(key)
    copy.remote = True
    store.update(copy)
    store.drop_remote(key)
    again = by_title(alerts.intake(config.load(watchlist), store, [alerts.message(_email(searched=True))],
                                   follow=False))
    assert again[FIELD].result == "known" and not store.job(key).remote
    store.close()


@pytest.mark.parametrize("args", [["place"], ["place", "--apply"], ["place", "some-key", "--onsite", "--apply"],
                                  ["place", "--alert-tags", "--onsite"]])
def test_place_refuses_a_mix_of_one_job_and_all(watchlist, args):
    with pytest.raises(SystemExit) as stopped:
        cli.main(["-c", str(watchlist), *args])
    assert "--alert-tags" in str(stopped.value)
