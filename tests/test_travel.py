"""Travel (travel.py): a stated requirement above filters.max_travel leaves a job out, a ceiling only flags it. A wrong
hide costs the most, so the readings that must not count are tested as closely as the ones that must."""

import pytest

from jobwatch import config, knockout, travel
from jobwatch.advice import History, advise
from jobwatch.applynext import order
from jobwatch.store import Store
from jobwatch.travel import read
from jobwatch.watch import queue, save_job

STATED = [
    ("This role requires 50% travel.", 50),
    ("Travel: 50%", 50),
    ("Travel 50% of the time to client sites", 50),
    ("You will spend 75 percent of your time traveling.", 75),
    ("Ability to travel at least 60% for customer work", 60),
    ("40%+ travel", 40),
    ("Travel requirement:\n30%", 30),
    ("Willing to travel approximately 35% of the time", 35),
    ("Travel Percentage: 45", 45),
    ("50% domestic and international travel", 50),
]
CEILING = [
    ("Travel up to 50%.", 50),
    ("Travel up to 50% as customers need it.", 50),
    ("Travel up to 30% with some nights away", 30),
    ("Up to 25% travel", 25),
    ("10-25% travel", 25),
    ("Travel: 10% - 25%", 25),
    ("Travel between 20 and 40% of the time", 40),
    ("Required travel: Less than 25%", 25),
    ("Occasional travel (<10%)", 10),
    ("This job may require 30% travel", 30),
    ("Travel is expected to be no more than 20%", 20),
    ("Travel 50% maximum", 50),
    ("Travel: 50%\nExpect to travel up to 50% in busy seasons.", 50),
]
NOT_TRAVEL = [
    "We match 4% of your 401k.",
    "A 15% annual bonus and paid travel.",
    "Join the travel industry, where revenue grew 30% last year.",
    "100% travel reimbursement for offsites",
    "A 25% travel discount for staff",
    "This position is 100% remote. Some travel.",
    "Travel: 100% remote",
    "We cover travel, 100% of premiums and more.",
    "Online travel, up 30% this year",
    "Frequent travel required",
    "Benefits include travel, 4% match and equity",
    "Our travel platform handles 40% of bookings",
    "",
]


@pytest.mark.parametrize("text,percent", STATED)
def test_a_requirement_reads_as_stated(text, percent):
    got = read(text)
    assert got and (got.percent, got.ceiling) == (percent, False)


@pytest.mark.parametrize("text,percent", CEILING)
def test_up_to_and_ranges_read_as_a_ceiling(text, percent):
    got = read(text)
    assert got and (got.percent, got.ceiling) == (percent, True)


@pytest.mark.parametrize("text", NOT_TRAVEL)
def test_other_percentages_are_not_travel(text):
    assert read(text) is None


def test_the_limit_takes_a_percentage_or_off():
    assert [travel.limit(v) for v in (None, "off", False, 0, "25%", 50)] == [None, None, None, 0, 25, 50]
    for bad in ("lots", 120, -5, True):
        with pytest.raises(ValueError):
            travel.limit(bad)


def test_only_a_requirement_above_the_limit_leaves_a_job_out_and_apply_anyway_brings_it_back(watchlist):
    watchlist.write_text(watchlist.read_text() + "filters:\n  max_travel: 25\n")
    cfg = config.load(watchlist)
    assert cfg.filters.max_travel == 25
    store = Store(cfg.state)
    keys = {name: save_job(store, company=name, title="Solutions Engineer", location="Remote", text=text)[0].key
            for name, text in (("Initech", "This role requires 50% travel."), ("Globex", "Travel up to 50%."),
                               ("Umbrella", "Build services in Python."))}
    entries = {e.job.key: e for e in queue(cfg, store)}
    assert [k for k, e in entries.items() if knockout.flagged(e)] == [keys["Initech"]]
    said = advise(cfg, entries[keys["Initech"]], History(store))
    assert said.action == "skip" and "it requires 50% travel, over your 25% limit" in said.reasons
    assert travel.as_dict(entries[keys["Globex"]].job, cfg.filters)["ask"]
    got = order(cfg, store, list(entries.values()))
    assert [p.entry.job.key for p in got.not_now] == [keys["Initech"]]
    assert got.not_now[0].not_now.startswith("Over your travel limit: 50% travel")

    store.keep_knockout(keys["Initech"])
    assert not any(knockout.flagged(e) for e in queue(cfg, store))
    store.close()


def test_with_no_limit_nothing_is_left_out(watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    job, _ = save_job(store, company="Initech", title="Consultant", location="Remote", text="90% travel required.")
    assert not any(knockout.flagged(e) for e in queue(cfg, store))
    assert travel.line(job, cfg.filters) == "Travel: 90% travel"
    store.close()
