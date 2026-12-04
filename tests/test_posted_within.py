"""Posted within, for a posting with no date: it can't be newer than the day jobwatch first saw it, so that day is
the youngest it can be, on Today's chip, in the saved filters and in the morning brief. Made-up data."""

import json
import shutil
import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from jobwatch import config
from jobwatch.filters import Filters, rejection
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.watch import build_digest

from .test_page_js import page_const, page_function


def _ago(**span) -> str:
    return (datetime.now(UTC) - timedelta(**span)).isoformat()


def _job(**more) -> Job:
    return Job(source="manual", company="initech", id="engineer", title="Engineer", url="", **more)


def test_the_least_age_of_an_undated_posting_is_how_long_ago_it_was_first_seen():
    assert _job().least_age_days(_ago(days=4, hours=1)) == 4
    assert _job().least_age_days(None) is None
    posted = _job(posted=datetime.now(UTC) - timedelta(days=9, hours=1))
    assert posted.least_age_days(_ago(days=4)) == 9  # a date of its own is what counts
    assert _job().age_days() is None                 # and none is ever made up


def test_max_age_days_hides_an_undated_posting_first_seen_before_the_window():
    f = Filters(max_age_days=3)
    assert rejection(_job(), f) is None  # just read, not recorded: nothing to go by
    assert rejection(_job(), f, first_seen=_ago(days=1)) is None
    assert rejection(_job(), f, first_seen=_ago(days=4, hours=1)) == (
        "age", "posted at least 4 days ago (no posting date: first seen then)")
    board = Job(source="greenhouse", company="initech", id="1", title="Engineer", url="")
    assert rejection(board, f, first_seen=_ago(days=40)) is None  # a board's job is open while its board lists it


def test_the_digest_leaves_out_an_undated_job_first_seen_before_max_age_days(watchlist):
    cfg = config.load(watchlist)  # max_age_days: 30
    store = Store(cfg.state)
    old = store.add("Initech", "Platform Engineer", status="new", location="Remote")
    new = store.add("Umbrella", "Platform Engineer", status="new", location="Remote")
    with store.db:
        store.db.execute("UPDATE jobs SET first_seen=? WHERE key=?", (_ago(days=45), old.key))
    got = build_digest(cfg, store, include_seen=True, score_top=0)
    assert [e.job.key for e in got.entries] == [new.key] and got.rejected == {"posted": 1}
    store.close()


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_todays_chip_counts_an_undated_job_from_when_it_was_ingested(tmp_path):
    jobs = {
        "undated_4d": {"age_days": None, "ingested": _ago(days=4, hours=1)},
        "undated_today": {"age_days": None, "ingested": _ago(hours=2)},
        "undated_unknown": {"age_days": None},
        "dated_old": {"age_days": 4, "ingested": _ago(hours=2)},
        "dated_new": {"age_days": 0, "ingested": _ago(days=20)},
    }
    js = tmp_path / "within.js"
    js.write_text("\n".join([page_const("roleShown"), page_const("payShown"), page_function("payTop"),
                             page_const("SOURCE_KINDS"), page_const("fromSource"), page_const("fitValue"),
                             page_function("leastAge"), page_function("quickNarrow"), page_function("undated")]) + f"""
const h = (tag, attrs, ...kids) => ({{ tag, attrs, kids }}), exactTime = iso => "then";
const jobs = {json.dumps(jobs)};
const shown = posted => Object.keys(jobs).filter(k => quickNarrow({{ ...jobs[k], where: [] }},
  {{ where: "any", fit: 0, pay: 0, posted }}));
const said = k => {{ const el = undated(jobs[k]); return el && [el.kids[0], el.attrs.title]; }};
console.log(JSON.stringify({{ any: shown(0), day: shown(1), week: shown(7),
  old: said("undated_4d"), unknown: said("undated_unknown"), dated: said("dated_old"), none: undated({{}}) }}));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["any"] == list(jobs) and got["week"] == list(jobs)
    assert got["day"] == ["undated_today", "undated_unknown", "dated_new"]
    assert got["old"][0] == "date unknown" and "at least 4 days old" in got["old"][1]
    assert got["unknown"][1] == "Posting date unknown: the posting gives none."
    assert got["dated"] is None and got["none"] is None
