"""Taleo career sections: the search page's portal number, its JSON search, then each posting's own page."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from jobwatch import sources
from jobwatch.models import Job
from jobwatch.watch import still_open

from .conftest import FakeWeb

FIXTURES = Path(__file__).parent / "fixtures"
# A made-up Initech career section in Taleo's shapes: its search page, a search's answer (three roles, each list
# with its own columns), the first role's page and the page of a role that has closed.
SEARCH = (FIXTURES / "taleo_search.html").read_text(encoding="utf-8")
LIST = json.loads((FIXTURES / "taleo_list.json").read_text(encoding="utf-8"))
POSTING = (FIXTURES / "taleo_job.html").read_text(encoding="utf-8")
GONE = (FIXTURES / "taleo_gone.html").read_text(encoding="utf-8")

SITE = "https://initech.taleo.net/careersection/ex"
PAGE = f"{SITE}/jobsearch.ftl?lang=en"
API = "https://initech.taleo.net/careersection/rest/jobboard/searchjobs?lang=en&portal=1000200030"
JOB = f"{SITE}/jobdetail.ftl?job=240011&lang=en"


@pytest.fixture(autouse=True)
def no_gap(monkeypatch):
    monkeypatch.setattr(sources, "TALEO_GAP", 0)


def initech_web(**more) -> FakeWeb:
    return FakeWeb({PAGE: SEARCH, API: lambda body: LIST, JOB: POSTING, **more})


def test_a_section_is_listed_and_wanted_roles_read():
    web = initech_web()
    jobs = {j.id: j for j in sources.fetch("taleo", "initech/ex", web, wanted=lambda t: "Platform" in t)}
    assert set(jobs) == {"240011", "240012", "700103"}  # by contest number, else the job id
    lead = jobs["240011"]
    assert lead.key == "taleo:initech/ex:240011" and lead.url == JOB and lead.company_name == "initech"
    assert lead.title == "Senior Platform Engineer & Lead – Up to $5k Bonus"
    assert lead.locations == ["Austin, Texas, US", "Boulder, Colorado, US", "Remote, US"] and lead.remote is True
    assert lead.department == "Engineering"
    assert lead.posted == datetime(2026, 3, 2, tzinfo=UTC)  # the list's date that has come, not its closing date
    assert (lead.salary_min, lead.salary_max, lead.currency) == (150_000, 190_000, "USD")
    assert "Terraform: daily" in lead.description and "We're 100% widgets." in lead.description
    assert "is $150,000 - $190,000" in lead.description and "12" not in lead.description
    analyst = jobs["240012"]  # listed, not read: title, places and date are the list's
    assert analyst.description == "" and analyst.posted == datetime(2026, 3, 1, tzinfo=UTC)
    assert analyst.locations == ["Boulder, Colorado, US", "Bonn, Germany"]
    other = jobs["700103"]  # columns in another order, a day-first date, a hyphen that is no hierarchy
    assert (other.title, other.locations) == ("Field Technician", ["Winston-Salem"])
    assert other.posted == datetime(2026, 2, 24, tzinfo=UTC)
    assert web.calls == [PAGE, API, JOB]


def test_a_search_asks_for_each_word_a_page_at_a_time():
    asked = []

    def answer(body):
        word, number = body["fieldData"]["fields"]["KEYWORD"], body["pageNo"]
        asked.append((word, number))
        row = {"contestNo": f"{word}-{number}", "column": ["Engineer"], "linkedColumn": 0}
        return {"requisitionList": [row], "pagingData": {"pageSize": 1, "totalCount": 3 if word == "data" else 1}}

    web = initech_web(**{API: answer})
    jobs = sources.fetch("taleo", "initech/ex", web, search=["data", "cloud"], wanted=lambda t: False, cap=2)
    assert sorted(j.id for j in jobs) == ["cloud-1", "data-1", "data-2"]
    assert sorted(asked) == [("cloud", 1), ("data", 1), ("data", 2)]
    assert jobs.cut and jobs.cut_terms == ("data",)
    assert sources.search_totals("taleo", "initech/ex", ["data"], web) == {"data": 3}


def test_known_postings_are_not_read_again_and_unreadable_ones_stay_listed():
    known = Job(source="taleo", company="initech/ex", id="240011", title="Senior Platform Engineer", url=JOB,
                description="read before")
    web = initech_web()
    jobs = sources.fetch("taleo", "initech/ex", web, known={known.key: known})
    assert next(j for j in jobs if j.id == "240011") is known and JOB not in web.calls
    web = initech_web(**{JOB: sources.SourceError("HTTP 500")})
    lead = next(j for j in sources.fetch("taleo", "initech/ex", web) if j.id == "240011")
    assert lead.description == "" and lead.title == "Senior Platform Engineer" and lead.locations == []


@pytest.mark.parametrize("answer", [
    {"requisitionList": [], "careerSectionUnAvailable": True},
    {"message": "An Error Occurred"},
])
def test_an_answer_that_is_no_list_fails_the_read_rather_than_emptying_the_board(answer):
    with pytest.raises(sources.Unreadable):
        sources.fetch("taleo", "initech/ex", initech_web(**{API: lambda body: answer}))


def test_a_search_page_without_a_portal_number_is_unreadable():
    with pytest.raises(sources.Unreadable):
        sources.fetch("taleo", "initech/ex", initech_web(**{PAGE: "<title>Job Search</title>"}))


def test_the_search_is_sent_with_a_time_zone(monkeypatch):
    sent = {}

    def read(url, timeout, body, accept, headers=None, cookies=None):
        sent.update(headers or {})
        return b"{}"

    monkeypatch.setattr(sources, "_read", read)
    sources.default_get("taleo")(API, body={"pageNo": 1})
    assert sent["tz"] and sent["tzname"]


@pytest.mark.parametrize("url, expected, pid", [
    (JOB, ("taleo", "initech/ex"), "240011"),
    (f"{SITE}/jobapply.ftl?job=240011", ("taleo", "initech/ex"), "240011"),
    (PAGE, ("taleo", "initech/ex"), None),
    ("initech.taleo.net/careersection/10020/moresearch.ftl", ("taleo", "initech/10020"), None),
    ("https://initech.taleo.net/careersection/rest/jobboard/searchjobs?portal=1", None, None),
    ("https://abc.tbe.taleo.net/abc01/ats/careers/requisition.jsp?org=INITECH", None, None),
    ("https://www.taleo.net/careersection/ex/jobsearch.ftl", None, None),
])
def test_taleo_links(url, expected, pid):
    assert sources.detect(url) == expected
    if expected:
        assert sources._posting_id("taleo", url) == pid


def test_a_link_is_read_from_its_page_and_a_closed_one_says_so():
    web = initech_web()
    job = sources.posting(f"{SITE}/jobapply.ftl?job=240011", web)
    assert job.url == JOB and job.salary_max == 190_000 and job.posted == datetime(2026, 3, 2, tzinfo=UTC)
    assert web.calls == [JOB]
    assert sources.posting(PAGE, web) is None
    closed = f"{SITE}/jobdetail.ftl?job=999999&lang=en"
    with pytest.raises(sources.NotFound):
        sources.posting(closed, initech_web(**{closed: GONE}))
    with pytest.raises(sources.SourceError) as e:  # a page with neither a posting nor the notice isn't closed
        sources.posting(closed, initech_web(**{closed: "<title>Job Search</title>"}))
    assert not isinstance(e.value, sources.NotFound)
    assert still_open(job, web) is True
    job.url = closed
    assert still_open(job, initech_web(**{closed: GONE})) is False


def test_a_section_is_found_by_name():
    web = initech_web()
    assert [(b, len(j)) for b, j in sources.probe_taleo("initech", web)] == [("initech/ex", 3)]
    other = {u.replace("/ex/", "/2/"): v for u, v in ((PAGE, SEARCH),)}
    web = FakeWeb({**other, API: lambda body: LIST,
                   PAGE: sources.Unavailable("the page says 'try again later'")})
    assert [b for b, _ in sources.probe_taleo("initech", web)] == ["initech/2"]
    web = FakeWeb({PAGE: sources.Unreachable("no such host")})
    assert sources.probe_taleo("initech", web) == [] and web.calls == [PAGE]
    assert sources.careers_url("taleo", "initech/ex") == f"{SITE}/jobsearch.ftl"
    with pytest.raises(sources.SourceError):
        sources.fetch("taleo", "initech", web)
