"""A careers site in SAP SuccessFactors' shape: job links with the slug first and a long id last, and job pages that
write their schema.org JobPosting as microdata. Every page here is made up."""

import pytest

from jobwatch import sources

from .conftest import FakeWeb

HOST = "jobs.umbrella.com"
MAP = f"https://{HOST}/sitemap.xml"
ENGINEER = f"https://{HOST}/job/Boulder-Senior-Platform-Engineer%2C-Widgets-%28R&D%29-CO-80301/111222333/"
ARCHITECT = f"https://{HOST}/job/Lyon-Data-Architect-69001/111222444/"
GONE = f"https://{HOST}/job/Boulder-Retired-Role-CO-80301/111222555/"
SITEMAP = ('<urlset xmlns="http://www.google.com/schemas/sitemap/0.9">'
           + "".join(f"<url><loc>{u.replace('&', '&amp;')}</loc></url>" for u in (ENGINEER, ARCHITECT, GONE))
           + f"<url><loc>https://{HOST}/content/About/</loc></url></urlset>")


def page(address: str, title: str) -> str:
    return f"""<html><head><title>{title} Job Details | Umbrella</title></head><body>
<div class="jobDisplayShell" itemscope="itemscope" itemtype="http://schema.org/JobPosting"><span itemprop="jobLocation"
itemscope itemtype="http://schema.org/Place"><span itemprop="address" itemscope
itemtype="http://schema.org/PostalAddress">{address}</span></span><meta itemprop="datePosted"
content="Mon Mar 02 00:00:00 UTC 2026"><meta itemprop="hiringOrganization" content="Umbrella Group">
<h1><span itemprop="title" data-careersite-propertyid="title">{title}
</span></h1>
<span itemprop="description" data-careersite-propertyid="description">
<span class="jobdescription"><p>Run the widget platform.</p><ul><li>Terraform</li></ul>
<p>Pay: $150,000 - $190,000 a year.</p></span>
</span><footer>Not part of the posting</footer></div></body></html>"""


US = ('<meta itemprop="addressLocality" content="Boulder"><meta itemprop="addressRegion" content="CO">'
      '<meta itemprop="postalCode" content="80301"><meta itemprop="addressCountry" content="US">')
ONE_LINE = '<meta itemprop="streetAddress" content="Lyon, FR, 69001">'
CLOSED = ('<html><head><title>Job Details | Umbrella</title></head><body><div class="jobDisplayShell" '
          'itemscope="itemscope"><p><strong>This job posting is no longer available to apply.</strong></p></div>'
          + "<p>menu</p>" * 900 + "</body></html>")


def web(**more) -> FakeWeb:
    return FakeWeb({MAP: SITEMAP, ENGINEER: page(US, "Senior Platform Engineer, Widgets (R&amp;D)"),
                    ARCHITECT: page(ONE_LINE, "Data Architect"), GONE: CLOSED, **more})


@pytest.mark.parametrize("url, expected", [
    (ENGINEER, ("111222333", "Boulder Senior Platform Engineer, Widgets (R&D) CO 80301")),
    (ARCHITECT, ("111222444", "Lyon Data Architect 69001")),
    (f"https://{HOST}/job/29-Pines-Welder-CA-92277/111222666/", ("111222666", "29 Pines Welder CA 92277")),
    (f"https://{HOST}/jobs/r-100001/senior-engineer/", ("R-100001", "Senior Engineer")),
    (f"https://{HOST}/job/Boulder-Welder/apply/", None),
])
def test_a_slug_first_link_is_a_job(url, expected):
    assert sources._sitemap_job(url) == expected


def test_a_microdata_posting_is_read_whole():
    jobs = {j.id: j for j in sources.fetch("sitemap", HOST, web(), wanted=lambda t: "Platform" in t)}
    assert set(jobs) == {"111222333", "111222444", "111222555"}
    job = jobs["111222333"]
    assert job.title == "Senior Platform Engineer, Widgets (R&D)" and job.company_name == "Umbrella Group"
    assert job.locations == ["Boulder, CO"] and job.posted.date().isoformat() == "2026-03-02"
    assert (job.salary_min, job.salary_max) == (150_000, 190_000)
    assert "Terraform" in job.description and "Not part of the posting" not in job.description
    assert jobs["111222444"].description == ""  # listed, not wanted: not read


def test_an_address_on_one_line_names_the_country_in_full():
    job = sources.posting(ARCHITECT, web(), hosts=(HOST,))
    assert job.locations == ["Lyon, France"]


@pytest.mark.parametrize("line, expected", [
    ("Boulder, CO, US, 80301", ("Boulder", "CO", "US")), ("Pune, IN", ("Pune", "", "IN")),
    ("100 Widget Way", ("", "", "")), ("Suite 4, Building 2", ("", "", ""))])
def test_a_one_line_address_needs_a_country(line, expected):
    assert sources._one_line_address(line) == expected


def test_a_country_code_that_is_also_a_state_is_spelled_out():
    pune = ('<meta itemprop="addressLocality" content="Pune"><meta itemprop="addressRegion" content="MH">'
            '<meta itemprop="addressCountry" content="IN">')
    job = sources.posting(ARCHITECT, web(**{ARCHITECT: page(pune, "Data Architect")}), hosts=(HOST,))
    assert job.locations == ["Pune, India"]


def test_a_page_that_says_the_posting_is_gone_is_not_found():
    with pytest.raises(sources.NotFound):
        sources.posting(GONE, web(), hosts=(HOST,))


def test_the_board_is_found_from_a_job_link_and_from_the_company_name():
    for asked in (ENGINEER, "Umbrella"):
        fake = web()
        hits = sources.probe(asked, fake, fake)
        assert [(s, b, len(j)) for s, b, j in hits] == [("sitemap", HOST, 3)], asked


def test_a_name_with_no_careers_host_of_its_own_finds_nothing():
    fake = FakeWeb({})
    assert sources.probe("Initech", fake, fake) == []
    assert f"https://{HOST.replace('umbrella', 'initech')}/robots.txt" in fake.calls
    assert "https://careers.initech.com/sitemap.xml" in fake.calls
