"""A posted pay never shows "$0K": a minimum under the plausibility floor (a typo like "$95" for $95,000, a zero,
a missing figure) is dropped, and a posting that gives only a top shows "up to $190K"."""

import json

from jobwatch import cli, config, sources
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.text import pay_label, sane_pay


def salary(low, high, interval="1 YEAR", currency="USD"):
    return {"compensationType": "Salary", "interval": interval, "currencyCode": currency,
            "minValue": low, "maxValue": high}


EQUITY = {"compensationType": "EquityPercentage", "interval": "NONE", "currencyCode": None,
          "minValue": None, "maxValue": None}


def board_posting(*tiers, summary="", job_id="p1"):
    """One posting on a hosted board whose compensation has these tiers, each a list of components."""
    return {"jobs": [{
        "id": job_id, "title": "Platform Engineer", "location": "Denver, CO", "isListed": True,
        "workplaceType": "Remote", "jobUrl": f"https://jobs.ashbyhq.com/initech/{job_id}",
        "descriptionPlain": "Build things.",
        "compensation": {"scrapeableCompensationSalarySummary": summary,
                         "compensationTiers": [{"components": list(t)} for t in tiers]}}]}


def pay_of(data):
    job = sources.parse_ashby(data, "initech")[0]
    return job.salary_min, job.salary_max, job.pay()


def test_ashby_normal_range():
    assert pay_of(board_posting([salary(115_000, 165_000), EQUITY], [salary(140_000, 190_000)])) == \
        (115_000, 190_000, "$115K–$190K")


def test_ashby_tier_with_a_zero_minimum_is_not_the_range_start():
    assert pay_of(board_posting([salary(120_000, 190_000)], [salary(0, 175_000)])) == (120_000, 190_000, "$120K–$190K")


def test_ashby_tier_with_a_null_minimum_is_not_the_range_start():
    assert pay_of(board_posting([salary(125_000, 185_000)], [salary(None, 170_000)])) == \
        (125_000, 185_000, "$125K–$185K")


def test_ashby_typo_minimum_in_one_tier_uses_the_real_tiers():
    """One tier says $95 – $175,000 (a missing "K"); the others are real."""
    data = board_posting([salary(115_000, 165_000), EQUITY], [EQUITY, salary(95, 175_000)],
                         [salary(140_000, 190_000)], summary="$95 - $190,000")
    assert pay_of(data) == (115_000, 190_000, "$115K–$190K")


def test_ashby_only_a_maximum_is_up_to():
    assert pay_of(board_posting([salary(None, 190_000), EQUITY])) == (0, 190_000, "up to $190K")
    assert pay_of(board_posting([salary(95, 190_000)])) == (0, 190_000, "up to $190K")


def test_ashby_nothing_plausible_has_no_pay():
    job = sources.parse_ashby(board_posting([salary(0, 0)], [salary(150, 200)], [EQUITY]), "initech")[0]
    assert (job.salary_min, job.salary_max, job.pay()) == (None, None, "")


def test_ashby_an_hourly_tier_is_still_a_year():
    assert pay_of(board_posting([salary(60, 80, interval="1 HOUR")]))[:2] == (124_800, 166_400)


def test_sane_pay_is_shared_by_every_source():
    assert sane_pay(150_000, 180_000) == (150_000, 180_000)
    assert sane_pay(150_000, None) == (150_000, 150_000)
    assert sane_pay(0, 190_000) == (0, 190_000)
    assert sane_pay(95, 175_000) == (0, 175_000)
    assert sane_pay(19_999, 19_999) is None
    assert sane_pay(150, 200) is None
    assert sane_pay(0, 0) is None


def test_set_pay_drops_a_minimum_under_the_floor():
    job = Job(source="greenhouse", company="initech", id="1", title="Engineer", url="https://x.example/1")
    job.set_pay(95, 175_000, "USD")
    assert (job.salary_min, job.salary_max, job.pay()) == (0, 175_000, "up to $175K")
    job.set_pay(150, 200, "USD")
    assert (job.salary_min, job.salary_max, job.pay()) == (None, None, "")


def test_lever_minimum_under_the_floor_is_not_shown_as_zero():
    data = [{"id": "l1", "text": "Engineer", "hostedUrl": "https://jobs.lever.co/globex/l1", "categories": {},
             "descriptionPlain": "Build.", "salaryRange": {"currency": "USD", "interval": "per-year-salary",
                                                           "min": 150, "max": 160_000}}]
    job = sources.parse_lever(data, "globex")[0]
    assert (job.salary_min, job.salary_max, job.pay()) == (0, 160_000, "up to $160K")


def test_posting_text_with_a_small_minimum_is_not_a_range():
    greenhouse = {"jobs": [{"id": 7, "title": "Engineer", "absolute_url": "https://x.example/7",
                            "content": "Pay: $95 - $190,000 a year"}]}
    assert sources.parse_greenhouse(greenhouse, "acme")[0].pay() == ""


def test_pay_label_for_a_maximum_only():
    assert pay_label(0, 190_000) == "up to $190K"
    assert pay_label(0, 190_000, currency="CAD") == "up to $190K CAD"
    assert pay_label(150_000, 196_000) == "$150K–$196K"


def test_posting_text_shows_up_to_not_zero():
    job = Job(source="ashby", company="initech", id="1", title="Engineer", url="https://x.example/1")
    job.set_pay(0, 190_000, "USD")
    assert "Pay: up to $190K" in job.to_text() and "$0K" not in job.to_text()


def make_store(watchlist):
    return Store(config.load(watchlist).state)


def test_a_refetch_replaces_a_stored_wrong_pay(watchlist):
    stored = Job(source="ashby", company="initech", id="p1", title="Platform Engineer",
                 url="https://jobs.ashbyhq.com/initech/p1", locations=["Denver, CO"])
    stored.salary_min, stored.salary_max = 95, 190_000  # what an older jobwatch kept
    store = make_store(watchlist)
    store.sync("ashby", "initech", [stored])
    assert store.find("ashby:initech:p1")[0].pay() == "$0K–$190K"
    store.sync("ashby", "initech", sources.parse_ashby(board_posting([salary(95, 190_000)]), "initech"))
    assert store.find("ashby:initech:p1")[0].pay() == "up to $190K"
    store.sync("ashby", "initech", sources.parse_ashby(
        board_posting([salary(120_000, 190_000)], [salary(95, 175_000)]), "initech"))
    assert store.find("ashby:initech:p1")[0].pay() == "$120K–$190K"
    store.close()


def test_pay_check_lists_stored_pay_under_the_floor_and_changes_nothing(watchlist, capsys):
    store = make_store(watchlist)
    jobs = []
    for id_, low, high in (("a1", 95, 190_000), ("a2", 150_000, 180_000), ("a3", 0, 190_000), ("a4", 150, 200)):
        job = Job(source="ashby", company="initech", id=id_, title=f"Role {id_}", company_name="Initech",
                  url=f"https://jobs.ashbyhq.com/initech/{id_}")
        job.salary_min, job.salary_max = low, high
        jobs.append(job)
    store.sync("ashby", "initech", jobs)
    store.close()
    cli.main(["-c", str(watchlist), "pay-check"])
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("2 job(s) show a posted pay under $20K")
    assert "ashby:initech:a1" in out and "ashby:initech:a4" in out
    assert "ashby:initech:a2" not in out and "ashby:initech:a3" not in out
    store = make_store(watchlist)
    assert store.find("ashby:initech:a1")[0].salary_min == 95  # read-only: not corrected, only the next fetch does
    store.close()


def test_pay_check_json(watchlist, capsys):
    store = make_store(watchlist)
    job = Job(source="ashby", company="initech", id="a1", title="Role", url="https://jobs.ashbyhq.com/initech/a1")
    job.salary_min, job.salary_max = 95, 190_000
    store.sync("ashby", "initech", [job])
    store.close()
    cli.main(["-c", str(watchlist), "pay-check", "--format", "json"])
    found = json.loads(capsys.readouterr().out)
    assert found["count"] == 1 and found["jobs"][0]["key"] == "ashby:initech:a1"
