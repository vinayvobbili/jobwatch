"""The Applications list carries each application's fit score and the top of its posted pay, so the page can show them
and sort by them: `fit` is the newest score (None with no score or no resume), `salary_max` the top of the posted
band (None with no posted pay). Cold applications (applied, no round) carry them too. The jobs are made up."""

import pytest

from jobwatch import config
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.web import App

from .test_staying_card import FIT

PAID = "Pay: $150,000 - $170,000 a year"


@pytest.fixture
def keys(watchlist, tmp_path):
    cv = watchlist.parent / "cv.md"
    cv.write_text("# Jane Doe")
    config.save(watchlist, {"resume": str(cv)})
    cfg = config.load(watchlist)
    s = Store(cfg.state)
    out = {"cold": s.add("Initech", "Data Lead", status="applied", applied="2026-11-24", description=PAID).key,
           "plain": s.add("Hooli", "SRE", status="applied", applied="2026-11-24").key}
    s.save_score(out["cold"], resume_id(cfg.resume), {**FIT, "score": 82, "flags": []})
    s.close()
    return out


def test_each_application_carries_its_fit_and_the_top_of_its_pay(watchlist, keys):
    got = {a["key"]: a for a in App(watchlist).get_applications({})["applications"]}
    cold, plain = got[keys["cold"]], got[keys["plain"]]
    assert cold["no_contact"] and cold["fit"] == 82 and cold["salary_max"] == 170000
    assert plain["fit"] is None and plain["salary_max"] is None


def test_with_no_resume_there_is_no_fit_and_nothing_breaks(watchlist, keys):
    config.save(watchlist, {"resume": ""})
    got = {a["key"]: a for a in App(watchlist).get_applications({})["applications"]}
    assert got[keys["cold"]]["fit"] is None and got[keys["cold"]]["salary_max"] == 170000
