"""A company's own posting on Zoho Recruit (<tenant>.zohorecruit.com/jobs/Careers/<id>/<slug>): its page carries the job
as data in a script, so jobwatch reads it without a browser; its pay is a bare "Salary" figure. A job from LinkedIn
whose real posting is there takes the link as its own, with the text and the pay, and keeps LinkedIn as the second link.
No network; the page is a made-up one in Zoho's layout."""

from pathlib import Path

import pytest

from jobwatch import boardfirst, sources, watch
from jobwatch.store import Store

from .conftest import FakeWeb

PAGE = (Path(__file__).parent / "fixtures" / "zoho_job.html").read_text(encoding="utf-8")
HOST = "initech.zohorecruit.com"
BARE = f"https://{HOST}/jobs/Careers/900000000000001/Solutions-Engineer-Embedded"
LINK = f"{BARE}?source=LinkedIn-Basic&embedsource=LinkedIn%2BLimited%2BListings"
ROBOTS = "User-agent: *\nAllow: /jobs\nAllow: /jobs/*\nDisallow: /\n"
GONE = "<html><head><title>Job</title></head><body>The job you are looking for is no longer available.</body></html>"
LI = "https://www.linkedin.com/jobs/view/4100000001/"
LINKEDIN_TEXT = "Read from LinkedIn: build integrations with customers. " * 8


def web(**more) -> FakeWeb:
    return FakeWeb({f"https://{HOST}/robots.txt": ROBOTS, LINK: PAGE, **more})


@pytest.mark.parametrize("url, expected", [
    (LINK, (HOST, "900000000000001")),
    (BARE, (HOST, "900000000000001")),
    (f"{HOST}/jobs/Careers/900000000000001", (HOST, "900000000000001")),
    ("https://globex.zohorecruit.eu/jobs/Careers/12345/Data-Analyst", ("globex.zohorecruit.eu", "12345")),
])
def test_a_zoho_recruit_posting_link_is_recognised(url, expected):
    assert sources.zoho_job(url) == expected


@pytest.mark.parametrize("url", [
    f"https://{HOST}/jobs/Careers",  # the list of roles, not one
    f"https://{HOST}/recruit/Portal.na",
    f"https://{HOST}/",
    "https://zohorecruit.com/jobs/Careers/12345/x",
    "https://initech.example.com/jobs/Careers/12345/x",
    "https://initech.zohorecruit.com.example.com/jobs/Careers/12345/x",
    "https://www.linkedin.com/jobs/view/4100000001/",
])
def test_other_links_are_not(url):
    assert sources.zoho_job(url) is None


def test_the_posting_is_read_from_the_data_in_its_page():
    get = web()
    job = sources.posting(LINK, get)
    assert (job.title, job.company_name, job.url) == ("Solutions Engineer (Embedded)", "Initech Staffing", LINK)
    assert job.locations == ["Boulder, Colorado"] and job.remote is None
    assert (job.salary_min, job.salary_max, job.currency, job.pay_per) == (150_000, 150_000, "USD", "")
    assert job.posted.date().isoformat() == "2026-11-23"
    assert "Python and SQL" in job.description and "Work directly with customers" in job.description
    assert "you’ll do" in job.description and "<" not in job.description  # the page's markup and escapes, read
    assert "Salary\n150000" in job.description and "Compensation varies by opportunity." in job.description
    assert "80301" not in job.description  # the zip code is not part of the text
    assert get.calls == [f"https://{HOST}/robots.txt", LINK]


def test_a_link_without_its_query_is_read_with_one():
    # Zoho answers "no longer available" to a posting's bare link: the address read always has a source
    read = f"{BARE}?source=Careers"
    get = web(**{read: PAGE})
    job = sources.posting(BARE, get)
    assert job.url == read and job.title == "Solutions Engineer (Embedded)"
    assert get.calls[-1] == read


def test_a_page_that_says_it_is_gone_is_not_found():
    with pytest.raises(sources.NotFound):
        sources.posting(LINK, web(**{LINK: GONE}))


def test_a_page_with_no_posting_data_is_unreadable():
    with pytest.raises(sources.SourceError) as e:
        sources.posting(LINK, web(**{LINK: "<html><body><div id='app'></div></body></html>"}))
    assert not isinstance(e.value, sources.NotFound)


def test_robots_txt_is_respected():
    with pytest.raises(sources.SourceError, match=r"robots\.txt"):
        sources.posting(LINK, web(**{f"https://{HOST}/robots.txt": "User-agent: *\nDisallow: /\n"}))


def test_the_text_of_a_posting_outside_the_us_has_no_dollar_pay():
    page = PAGE.replace("United States", "Israel")
    job = sources.posting(LINK, web(**{LINK: page}))
    assert job.salary_min is None and "Salary\n150000" in job.description


def test_a_salary_written_as_a_range_is_read():
    page = PAGE.replace(r"\x22Salary\x22:\x22150000\x22", r"\x22Salary\x22:\x22$140,000 - $170,000\x22")
    job = sources.posting(LINK, web(**{LINK: page}))
    assert (job.salary_min, job.salary_max) == (140_000, 170_000)


def test_a_job_with_no_salary_has_no_pay():
    page = PAGE.replace(r"\x22Salary\x22:\x22150000\x22,", "")
    job = sources.posting(LINK, web(**{LINK: page}))
    assert job.salary_min is None and "Salary" not in job.description


# -- a job from LinkedIn takes the company's posting

@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    yield s
    s.close()


def linkedin_job(store, text=LINKEDIN_TEXT):
    """A job as the extension left it: LinkedIn's link, the text the page showed (no pay), queued."""
    return store.add("Initech", "Solutions Engineer (Embedded)", url=LI, status="queued", description=text)


def test_a_job_added_with_a_pasted_page_has_its_pay(store):
    pasted = "Job Information\nJob Type\nFull time\nSalary\n150000\nCity\nBoulder\nZip/Postal Code\n80301\n" + "x " * 90
    job = store.add("Initech", "Solutions Engineer", status="queued", description=pasted)
    assert (job.salary_min, job.salary_max) == (150_000, 150_000)
    assert store.find(job.key)[0].pay() == "$150K"


def test_the_company_s_link_gives_a_linkedin_job_its_text_pay_and_link(store):
    job = linkedin_job(store)
    assert job.salary_min is None and job.pay() == ""
    said = watch.set_link(store, job.key, LINK, get=web())
    job, rec = store.find(job.key)
    assert job.url == LINK and rec["alert_url"] == LI
    assert "Python and SQL" in job.description and "Read from LinkedIn" not in job.description
    assert (job.salary_min, job.salary_max, job.currency) == (150_000, 150_000, "USD")
    assert "Posting found on the company's board" in rec["note"] and LI in rec["note"]
    assert "read" in said and "LinkedIn" in said
    assert boardfirst.company_posting(job, rec) == LINK  # the card's title link; LinkedIn is the second


def test_a_company_page_that_cannot_be_read_keeps_the_text_and_both_links(store):
    job = linkedin_job(store)
    said = watch.set_link(store, job.key, LINK, get=web(**{LINK: GONE}))
    job, rec = store.find(job.key)
    assert job.url == LINK and rec["alert_url"] == LI
    assert "Read from LinkedIn" in job.description and job.salary_min is None
    assert "couldn't read" in said and "stays" in said


def test_a_zoho_link_given_without_its_query_is_kept_with_one(store):
    # the title link opens the page: Zoho says "no longer available" to a bare link
    job = store.add("Initech", "Solutions Engineer", status="queued", description="Pasted by hand. " * 20)
    watch.set_link(store, job.key, BARE, get=web())
    assert store.find(job.key)[0].url == f"{BARE}?source=Careers"
    assert sources.zoho_link(LINK) == LINK and sources.zoho_link("https://jobs.lever.co/globex/a") == \
        "https://jobs.lever.co/globex/a"


def test_the_daily_check_sees_a_zoho_posting_open_and_gone(store):
    job = linkedin_job(store)
    watch.set_link(store, job.key, LINK, get=web())
    job = store.find(job.key)[0]
    assert watch.still_open(job, page=web()) is True
    assert watch.still_open(job, page=web(**{LINK: GONE})) is False


def test_a_link_to_another_linkedin_page_leaves_the_text_alone(store):
    job = linkedin_job(store)
    watch.set_link(store, job.key, "https://www.linkedin.com/jobs/view/4100000002/", get=web())
    assert "Read from LinkedIn" in store.find(job.key)[0].description


def test_a_job_whose_text_was_pasted_keeps_it_when_given_a_link(store):
    job = store.add("Initech", "Solutions Engineer", status="queued", description="Pasted by hand. " * 20)
    said = watch.set_link(store, job.key, LINK, get=web())
    assert store.find(job.key)[0].description.startswith("Pasted by hand.") and said == "link saved"
