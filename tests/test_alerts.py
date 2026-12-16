"""Job-alert emails: parsed per sender, links cleaned, followed only where robots.txt allows, matched to the
company's own board, deduped against what's tracked, and into the digest. No network: boards are canned (the
`web` fixture) and every page jobwatch reads comes from `Pages`."""

import base64
import functools
import io
import json
import re
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import pytest

from jobwatch import alerts, alerts_job, cli, config, sources, watch
from jobwatch import web as ui
from jobwatch.filters import Filters, reject_reason
from jobwatch.store import Store
from jobwatch.watch import build_digest, fetch_all

from .conftest import iso

FIXTURES = Path(__file__).parent / "fixtures" / "alerts"
pytestmark = pytest.mark.usefixtures("alert_week")
PLACEHOLDERS = re.compile(r"TOKEN|TRACKING|VIEWER-ID|ALERT-ID|PREFERENCE-ID|MESSAGE-ID|SIGNATURE|REF-ID|MID-|EMAIL-ID|"
                          r"utm_|trk|gh_src|awstrack|google\.com/url", re.I)

ROBOTS = {
    "https://www.linkedin.com/robots.txt": "User-agent: Googlebot\nAllow: /\n\nUser-agent: *\nDisallow: /\n",
    "https://www.indeed.com/robots.txt": "User-agent: *\nAllow: /jobs\nDisallow: /viewjob\nDisallow: /rc/\n",
    "https://builtin.com/robots.txt": "User-agent: *\nDisallow: /search/\nDisallow: /*?ni=5\n",
}


def posting_page(title, company, description, **extra):
    data = {"@context": "https://schema.org", "@type": "JobPosting", "title": title, "description": description,
            "hiringOrganization": {"@type": "Organization", "name": company}, **extra}
    # Built In writes the script's type with its plus sign escaped, as here.
    return (f'<html><head><script type="application/ld&#x2B;json">{json.dumps({"@graph": [data]})}</script></head>'
            f"<body><h1>{title}</h1></body></html>")


PAGES = {
    "https://builtin.com/job/staff-data-engineer/9000001": posting_page(
        "Staff Data Engineer", "Initech", "<p>Agents, RAG and evaluation.</p>"),
    "https://builtin.com/job/senior-data-engineer/9000002": posting_page(
        "Senior Data Engineer", "Hooli", "<p>Spark pipelines in <b>Python</b>.</p>", datePosted="2026-10-06",
        baseSalary={"@type": "MonetaryAmount", "currency": "USD",
                    "value": {"minValue": 160000, "maxValue": 190000, "unitText": "YEAR"}},
        jobLocation={"@type": "Place", "address": {"addressLocality": "Denver", "addressRegion": "CO"}}),
    # A job site whose page links to the company's own posting (jobs.example.net has no robots.txt: all allowed)
    "https://jobs.example.net/job/12345": '<a href="https://jobs.lever.co/globex/aaaa-1111?lever-source=digest">'
                                         "Apply on the company's site</a>",
}


class Pages:
    """Stands in for sources.get_text when following alert links: robots.txt files and job pages."""

    def __init__(self, pages=None):
        self.pages = {**ROBOTS, **PAGES, **(pages or {})}
        self.calls: list[str] = []

    def __call__(self, url, timeout=30):
        self.calls.append(url)
        if url not in self.pages:
            raise sources.NotFound(url)
        return self.pages[url]


def emails(*names):
    return alerts.read([str(FIXTURES / n) for n in names])


def take(watchlist, names, **kw):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    pages = kw.pop("page", None) or Pages()
    return cfg, store, alerts.intake(cfg, store, emails(*names), page=pages, **kw), pages


def by_title(r):
    return {f.alert.title + " @ " + f.alert.company: f for f in r.found}


# -- Links

def test_links_lose_their_tracking():
    assert alerts.clean_link("https://www.linkedin.com/comm/jobs/view/4100000001/?trackingId=X&refId=Y&otpToken=Z") \
        == "https://www.linkedin.com/jobs/view/4100000001/"
    assert alerts.clean_link("https://www.indeed.com/rc/clk/dl?jk=0a1b2c3d&from=ja&tk=T&alid=A") \
        == "https://www.indeed.com/viewjob?jk=0a1b2c3d"
    assert alerts.clean_link("https://x1.r.us-west-2.awstrack.me/L0/https:%2F%2Fbuiltin.com%2Fjob%2Fstaff%2F9%3Fi=V"
                             "%26utm_source=ses/1/M/S=0") == "https://builtin.com/job/staff/9"
    assert alerts.clean_link("https://job-boards.greenhouse.io/acme/jobs/101?gh_src=abc&utm_medium=email") \
        == "https://job-boards.greenhouse.io/acme/jobs/101"
    assert alerts.clean_link("https://boards.greenhouse.io/embed/job_app?for=acme&gh_jid=101&utm_source=x") \
        == "https://boards.greenhouse.io/embed/job_app?for=acme&gh_jid=101"  # the job's own id stays
    assert alerts.clean_link("https://www.google.com/url?q=https%3A%2F%2Fjobs.lever.co%2Fglobex%2Faaaa-1111%3F"
                             "lever-source%3Dx&sa=D") == "https://jobs.lever.co/globex/aaaa-1111"
    assert alerts.clean_link("https://eur01.safelinks.protection.outlook.com/?url=https%3A%2F%2Fjobs.example.net"
                             "%2Fjob%2F1%3Fref%3Dmail&data=X") == "https://jobs.example.net/job/1"


def test_which_links_are_jobs():
    assert alerts.job_link("https://www.linkedin.com/comm/jobs/view/4100000001/?trk=x")[0] == "linkedin"
    assert alerts.job_link("https://jobs.lever.co/globex/aaaa-1111")[0] == "ats"
    assert alerts.job_link("https://acme.wd5.myworkdayjobs.com/External/job/Austin/Engineer_R123")[0] == "ats"
    assert alerts.job_link("https://jobs.example.net/job/12345")[0] == "other"
    # MyGreenhouse's recommendation emails: an Amazon SES tracking link to my.greenhouse.io/jobs/<board>/<id>
    assert alerts.job_link("https://x1.r.us-east-1.awstrack.me/L0/https:%2F%2Fmy.greenhouse.io%2Fjobs%2Facme%2F101"
                           "/1/M/S=473") == ("ats", "https://my.greenhouse.io/jobs/acme/101")
    for not_a_job in ("https://jobs.lever.co/globex", "https://my.greenhouse.io/dashboard","https://www.indeed.com/jobs?q=Python",
                      "https://www.linkedin.com/comm/jobs/search-results/?keywords=x", "mailto:you@example.com",
                      "https://www.indeed.com/pagead/clk/dl?mo=r&ad=SPONSORED", "https://jobs.example.org/preferences"):
        assert alerts.job_link(not_a_job) is None, not_a_job
    # a tracker's wrapper around something other than a web page: never a job's link
    for wrapped in ("javascript://jobs.example.net/jobs/1", "file:///Users/jobs/1", "vbscript://jobs.example.net/jobs/1"):
        assert alerts.job_link(f"https://www.google.com/url?q={quote(wrapped, safe='')}") is None, wrapped


# -- Parsing each sender

def test_linkedin_alert():
    found = alerts.parse(emails("linkedin.eml")[0])
    assert [(a.title, a.company, a.location, a.pay) for a in found] == [
        ("Senior Software Engineer, Platform", "Acme Inc.", "Austin, TX (Remote)", "$180K - $240K"),
        ("Field Engineer", "Umbrella LLC", "United States (Remote)", ""),
        ("Account Executive", "Acme Inc.", "London, United Kingdom (On-site)", ""),
    ]
    assert found[0].url == "https://www.linkedin.com/jobs/view/4100000001/"
    assert {a.via for a in found} == {"linkedin-alert"} and {a.site for a in found} == {"linkedin"}


def test_linkedin_alert_as_plain_text():
    _, text = alerts.bodies(emails("linkedin.eml")[0])
    cards = alerts.text_cards(text)
    assert [alerts.parse_linkedin(c).company for c in cards] == ["Acme Inc.", "Umbrella LLC", "Acme Inc."]
    assert alerts.parse_linkedin(cards[1]).location == "United States"


def test_a_linkedin_alert_for_remote_jobs_only_makes_its_jobs_remote(web, watchlist):
    raw = (FIXTURES / "linkedin.eml").read_text()
    plain = raw.replace("United States (Remote)", "United States")  # the card says only the country
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    first = by_title(alerts.intake(cfg, store, [alerts.message(plain)], page=Pages(), follow=False))
    field = first["Field Engineer @ Umbrella LLC"]
    assert field.result == "new" and not field.job.remote
    # The same job from an alert whose search is for remote jobs only (its "See all jobs" link says so)
    remote = plain.replace("keywords=Software%20Engineer", "keywords=Software%20Engineer+Full-time+Remote")
    later = by_title(alerts.intake(cfg, store, [alerts.message(remote)], page=Pages(), follow=False))
    assert later["Field Engineer @ Umbrella LLC"].result == "known" and store.find(field.key)[0].remote
    assert alerts.remote_search('<a href="https://www.linkedin.com/jobs/search/?f_WT=1%2C2&amp;geoId=1">', "")
    assert not alerts.remote_search("", "https://www.linkedin.com/comm/jobs/search-results/?keywords=Remote+Sensing"
                                        "+Engineer+Hybrid&geoId=1")


def test_a_remote_alert_job_found_on_its_board_stays_remote_and_is_noted_when_the_board_isnt_watched(web, watchlist):
    # Umbrella's board lists the job by its country alone; the alert (a remote-only search) is what says remote
    web.responses["https://boards-api.greenhouse.io/v1/boards/umbrella/jobs?content=true"] = {
        "jobs": [{"id": 7, "title": "Field Engineer", "company_name": "Umbrella LLC",
                  "absolute_url": "https://job-boards.greenhouse.io/umbrella/jobs/7",
                  "location": {"name": "United States"}, "offices": [], "metadata": [], "departments": [],
                  "first_published": iso(3), "content": "&lt;p&gt;Fix things in the field.&lt;/p&gt;"}],
        "meta": {"total": 1}}
    raw = (FIXTURES / "linkedin.eml").read_text().replace("United States (Remote)", "United States")
    raw = raw.replace("keywords=Software%20Engineer", "keywords=Software%20Engineer+Full-time+Remote")
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    found = by_title(alerts.intake(cfg, store, [alerts.message(raw)], page=Pages()))["Field Engineer @ Umbrella LLC"]
    assert (found.how, found.key) == ("board", "greenhouse:umbrella:7")
    assert store.find(found.key)[0].remote and found.reason is None
    assert [r["company"] for r in store.unwatched() if r["jobs"]] == ["umbrella"]


def test_a_remote_alert_repairs_a_board_job_tracked_from_an_earlier_alert(web, watchlist):
    web.responses["https://boards-api.greenhouse.io/v1/boards/umbrella/jobs?content=true"] = {
        "jobs": [{"id": 7, "title": "Field Engineer", "company_name": "Umbrella LLC",
                  "absolute_url": "https://job-boards.greenhouse.io/umbrella/jobs/7",
                  "location": {"name": "United States"}, "offices": [], "metadata": [], "departments": [],
                  "first_published": iso(3), "content": "&lt;p&gt;Fix things in the field.&lt;/p&gt;"}],
        "meta": {"total": 1}}
    plain = (FIXTURES / "linkedin.eml").read_text().replace("United States (Remote)", "United States")
    remote = plain.replace("keywords=Software%20Engineer", "keywords=Software%20Engineer+Full-time+Remote")
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    first = by_title(alerts.intake(cfg, store, [alerts.message(remote)], page=Pages()))["Field Engineer @ Umbrella LLC"]
    job = store.find(first.key)[0]
    assert first.key == "greenhouse:umbrella:7" and job.remote
    job.remote = None  # as an earlier version kept it: the alert's remote search was lost on the way to the board
    store.update(job)
    again = by_title(alerts.intake(cfg, store, [alerts.message(remote)], page=Pages()))["Field Engineer @ Umbrella LLC"]
    assert again.result == "known" and again.key == first.key
    assert store.find(first.key)[0].remote


@pytest.mark.parametrize("title, remote", [("Principal Engineer - Agentic Security Operations (remote)", True),
                                           ("Staff Engineer – Remote", True), ("Remote Sensing Engineer", False),
                                           ("Staff Engineer (Hybrid)", False)])
def test_a_title_that_says_remote(title, remote):
    assert bool(alerts.email_job(alerts.Alert(title, "Initech", "Santa Ana, CA")).remote) is remote


def test_builtin_alert():
    found = alerts.parse(emails("builtin.eml")[0])
    assert [(a.title, a.company, a.location, a.pay, a.url) for a in found] == [
        ("Staff Data Engineer", "Initech", "Remote - United States", "$230,000-$300,000",
         "https://builtin.com/job/staff-data-engineer/9000001"),
        ("Senior Data Engineer", "Hooli", "Denver, CO", "", "https://builtin.com/job/senior-data-engineer/9000002"),
    ]
    assert found[0].via == "builtin-alert"


def test_jobright_alert():
    """An Instant Alert: three jobs, then "More Great Matches" (three more), every card inside a link to the job's page.
    The page's other links (recommendations, autofill, preferences, unsubscribe) aren't jobs."""
    found = alerts.parse(emails("jobright.eml")[0])
    page = "https://jobright.ai/jobs/info/6a0b1c2d3e0"
    assert [(a.title, a.company, a.location, a.pay, a.url) for a in found] == [
        ("Staff Platform Engineer", "Initech", "Remote", "$140K - $180K", page + "1"),
        ("Senior Engineering Manager, Data", "Globex", "Remote", "", page + "2"),
        ("Lead Security Research Engineer - Red Team", "Umbrella", "Boulder, CO", "", page + "3"),
        ("Cyber Operate SOC L2 Analyst - Senior Consultant", "Hooli", "Denver, CO (Hybrid)", "", page + "4"),
    ]  # the last one's pay is in CA$: not read as dollars
    assert {a.via for a in found} == {"jobright-alert"} and {a.site for a in found} == {"jobright"}
    assert found[0].posted == "53 minutes ago" and not PLACEHOLDERS.search(found[0].url)
    assert alerts.job_link("https://jobright.ai/jobs/recommend?utm_source=1") is None


def test_indeed_alert_html_and_text():
    found = alerts.parse(emails("indeed.eml")[0])
    assert [(a.title, a.company, a.location, a.pay) for a in found] == [
        ("Machine Learning Engineer", "Globex", "Remote", ""),
        ("Python Developer (Contract)", "Vandelay Industries", "Austin, TX", "$60 - $70 an hour"),
        ("Account Executive", "Acme", "London", "$90,000 - $120,000 a year"),
    ]  # the sponsored listing has no job id: left out
    assert found[0].url == "https://www.indeed.com/viewjob?jk=0a1b2c3d4e5f6a7b"
    _, text = alerts.bodies(emails("indeed.eml")[0])
    assert [(c.lines[0], alerts.parse_indeed(c).company, alerts.parse_indeed(c).location)
            for c in alerts.text_cards(text)] == [("Machine Learning Engineer", "Globex", "Remote"),
                                                  ("Python Developer (Contract)", "Vandelay Industries", "Austin, TX"),
                                                  ("Account Executive", "Acme", "London")]


def test_other_senders_use_the_generic_parser():
    found = alerts.parse(emails("other.eml")[0])
    assert [(a.title, a.company, a.location, a.pay, a.site, a.url) for a in found] == [
        ("Senior Software Engineer, Platform", "Acme", "Remote", "", "ats",
         "https://job-boards.greenhouse.io/acme/jobs/101"),
        ("Machine Learning Engineer", "Globex", "Remote (United States)", "$150,000 - $210,000", "other",
         "https://jobs.example.net/job/12345"),
    ]
    assert found[0].via == "example-alert"


def test_no_tracking_survives_in_any_link():
    for msg in emails("linkedin.eml", "builtin.eml", "indeed.eml", "other.eml"):
        for a in alerts.parse(msg):
            assert not PLACEHOLDERS.search(a.url), a.url


def test_a_pay_line_reads_as_pay():
    assert alerts._pay(["Denver, CO", "We've delivered $100M+ in energy savings to our customers",
                        "$150,000 - $190,000 a year"]) == "$150,000 - $190,000 a year"
    assert alerts._pay(["Helping plants save $2 million a year"]) == ""
    assert alerts._pay(["$180K/yr - $240K/yr"]) == "$180K/yr - $240K/yr"  # LinkedIn's
    assert alerts._pay(["Up to $175,000 a year"]) == "Up to $175,000 a year"  # short: kept to show


def test_an_hourly_alert_is_compared_as_a_year():
    job = alerts.email_job(alerts.Alert("Data Architect", "Vandelay Industries", "Denver, CO", "$75–$80/hr"))
    assert (job.salary_min, job.salary_max) == (156_000, 166_400)
    assert reject_reason(job, Filters(min_salary=180_000)) == "pay $75–$80/hr, about $156K–$166K a year"
    page = {"baseSalary": {"currency": "USD", "value": {"unitText": "HOUR", "minValue": 60, "maxValue": 70}}}
    job = alerts.email_job(alerts.Alert("Data Engineer", "Hooli", "Denver, CO"))
    alerts._fill(job, page)
    assert (job.salary_min, job.salary_max) == (124_800, 145_600)


def test_a_part_without_a_charset_is_read_as_utf8():
    for kind in ("plain", "html"):
        raw = (f"From: alerts@example.com\nSubject: Jobs\nContent-Type: text/{kind}\n"
               "Content-Transfer-Encoding: 8bit\n\nSenior Engineer — Platform, Montréal\n").encode()
        html, text = alerts.bodies(alerts.message(raw))
        assert "Senior Engineer — Platform, Montréal" in (html or text)
    latin = b"From: alerts@example.com\nContent-Type: text/plain\n\nMontr\xe9al\n"  # not UTF-8: Latin-1
    assert alerts.bodies(alerts.message(latin))[1].strip() == "Montréal"
    assert alerts.bodies(alerts.message(b"Caf\xc3\xa9 \xe2\x80\x94 jobs"))[1].strip() == "Café — jobs"


@pytest.mark.parametrize("sent, read", [
    ("Security Engineer II (Full-Time) â€“ United States", "Security Engineer II (Full-Time) – United States"),
    ("Ingénieur, MontrÃ©al â€” Ã\xa0distance", "Ingénieur, Montréal — àdistance"),
    ("Café – Montréal, « remote »", "Café – Montréal, « remote »"),  # right as it is: left alone
    ("Pay –— TBD", "Pay –— TBD"),
])
def test_text_a_sender_decoded_with_the_wrong_charset_is_put_right(sent, read):
    """Indeed sends some titles as UTF-8 read as Windows-1252 ("â€“"): they come through as the sender meant."""
    assert alerts.unmangle(sent) == read
    raw = f"From: alert@indeed.com\nContent-Type: text/plain; charset=utf-8\n\n{sent}\n".encode()
    assert alerts.bodies(alerts.message(raw))[1].strip() == read


def _wrapped(path):  # a Built In link inside Amazon SES click tracking, as their emails have it
    return f"https://x1.r.us-west-2.awstrack.me/L0/https:%2F%2Fbuiltin.com{path.replace('/', '%2F')}%3Fi=V/1/M/S=0"


def test_builtin_plain_text_has_each_job_on_one_line():
    """Built In's emails as a mail connector turns them into text: a table row per job, "Company Title Worked-from
    Place Pay" and then the link."""
    body = ("Find top Jobs at Built In\n\n| |\n\n"
            f"| Job Preferences Software Engineer, Remote [](https://x1.r.us-west-2.awstrack.me/L0/https:%2F%2F"
            "builtin.com%2Fprofile%2Fjob-preferences/1/M/S=0) |\n\n| |\n"
            f"| Initech Corp Staff Software Engineer - SOC Platform (Ruby/Rails) Remote United States $175,000-$220,000"
            f" []({_wrapped('/job/staff-software-engineer-soc-platform-ruby-rails/9000011')}) |\n"
            f"| Hooli Software Engineer Level 2 or 3 (AHT) In Office Denver, CO $91,800-$171,000"
            f" []({_wrapped('/job/software-engineer-level-2-or-3-aht/9000012')}) |\n"
            f"| Globex Senior Data Engineer Hybrid Austin, TX []({_wrapped('/job/senior-data-engineer/9000013')}) |\n"
            f"| Get More Recommendations []({_wrapped('/jobs')}) |\n")
    msg = alerts.message(f"From: Built In <support@builtin.com>\nSubject: New matches\n\n{body}")
    found = alerts.parse(msg)
    assert [(a.title, a.company, a.location, a.pay, a.url) for a in found] == [
        ("Staff Software Engineer - SOC Platform (Ruby/Rails)", "Initech Corp", "Remote - United States",
         "$175,000-$220,000", "https://builtin.com/job/staff-software-engineer-soc-platform-ruby-rails/9000011"),
        ("Software Engineer Level 2 or 3 (AHT)", "Hooli", "Denver, CO", "$91,800-$171,000",
         "https://builtin.com/job/software-engineer-level-2-or-3-aht/9000012"),
        ("Senior Data Engineer", "Globex", "Austin, TX (Hybrid)", "", "https://builtin.com/job/senior-data-engineer/9000013"),
    ]
    assert {a.via for a in found} == {"builtin-alert"}
    assert alerts._builtin_line("| Some text that isn't the title [](", "https://builtin.com/job/staff/1") is None


def test_builtin_html_is_preferred_over_its_plain_text():
    msg = emails("builtin.eml")[0]
    assert alerts.bodies(msg)[0] and [a.company for a in alerts.parse(msg)] == ["Initech", "Hooli"]


def test_a_body_without_headers_is_read_by_its_links():
    """What an assistant may pass: just the HTML body. LinkedIn's links pick LinkedIn's parser."""
    markup, _ = alerts.bodies(emails("linkedin.eml")[0])
    msg = alerts.message(markup)
    assert alerts.sender(msg) == "" and [a.via for a in alerts.parse(msg)] == ["linkedin-alert"] * 3
    raw = (FIXTURES / "indeed.eml").read_text()
    assert [a.company for a in alerts.parse(alerts.message(raw))][:1] == ["Globex"]  # a raw message, as a string


def test_reading_files_folders_mbox_and_stdin(tmp_path):
    assert len(alerts.read([str(FIXTURES)])) == len(list(FIXTURES.glob("*.eml")))
    mbox = b"".join(b"From MAILER-DAEMON Thu Oct  8 00:00:00 2026\n" + (FIXTURES / n).read_bytes() + b"\n"
                    for n in ("linkedin.eml", "indeed.eml"))
    (tmp_path / "alerts.mbox").write_bytes(mbox)
    assert [alerts.sender(m) for m in alerts.read([str(tmp_path / "alerts.mbox")])] == [
        "jobalerts-noreply@linkedin.com", "donotreply@jobalert.indeed.com"]
    assert len(alerts.read(["-"], io.BytesIO(mbox))) == 2
    assert len(alerts.read(["-"], io.BytesIO((FIXTURES / "builtin.eml").read_bytes()))) == 1
    with pytest.raises(alerts.AlertError, match="no such file"):
        alerts.read([str(tmp_path / "missing.eml")])


# -- robots.txt

def test_robots_rules():
    text = ("User-agent: Googlebot\nDisallow:\n\nUser-agent: *\nUser-agent: OtherBot\nDisallow: /private\n"
            "Allow: /private/open\nDisallow: /*?ni=5\nDisallow: /*.pdf$\n# comment\nSitemap: https://x/s.xml\n")
    rules = alerts.robots_rules(text)
    assert rules == [(False, "/private"), (True, "/private/open"), (False, "/*?ni=5"), (False, "/*.pdf$")]
    allows = lambda path: alerts.robots_allows(rules, "https://example.com" + path)  # noqa: E731
    assert allows("/job/1") and allows("/private/open/2") and allows("/a.pdf?x=1") and allows("/")
    assert not allows("/private/x") and not allows("/jobs?ni=5") and not allows("/a.pdf")
    assert alerts.robots_rules("User-agent: jobwatch\nDisallow: /x\n\nUser-agent: *\nDisallow: /\n") == [
        (False, "/x")]  # a group naming jobwatch comes first
    assert alerts.robots_allows([(False, "/p"), (True, "/p")], "https://example.com/p")  # a tie: Allow


def test_robots_per_site(monkeypatch):
    def page(url):
        if "broken" in url:
            raise sources.SourceError("HTTP 500")
        if "none" in url:
            raise sources.NotFound(url)
        return "User-agent: *\nDisallow: /\n"
    robots = alerts.Robots(page)
    assert not robots.allowed("https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/1")
    assert robots.allowed("https://none.example.com/job/1")       # no robots.txt: allowed
    assert not robots.allowed("https://broken.example.com/job/1")  # can't tell: not read


# -- Taking them in

def test_alerts_become_tracked_jobs(web, watchlist):
    _, store, r, pages = take(watchlist, ["linkedin.eml", "builtin.eml", "indeed.eml"])
    jobs = by_title(r)
    sse = jobs["Senior Software Engineer, Platform @ Acme Inc."]
    assert (sse.how, sse.result, sse.key) == ("board", "new", "greenhouse:acme:101")  # where the application goes
    assert (jobs["Staff Data Engineer @ Initech"].how, jobs["Staff Data Engineer @ Initech"].key) == ("board",
                                                                                                 "ashby:initech:c1")
    assert jobs["Machine Learning Engineer @ Globex"].key == "lever:globex:aaaa-1111"
    hooli = jobs["Senior Data Engineer @ Hooli"]  # no board found: what the job site's page says
    assert hooli.how == "page" and hooli.key == "manual:hooli:senior-data-engineer"
    job, rec = store.find(hooli.key)
    assert job.description == "Spark pipelines in Python." and job.pay() == "$160K–$190K" and job.posted
    assert rec["status"] == "new" and rec["via"] == "builtin-alert"
    umbrella = jobs["Field Engineer @ Umbrella LLC"]
    assert umbrella.how == "email" and store.find(umbrella.key)[0].locations == ["United States (Remote)"]
    assert any("robots.txt doesn't allow" in n for n in umbrella.notes)
    # Filtered out on what the email says: kept (so it's known next time), never followed
    contract = jobs["Python Developer (Contract) @ Vandelay Industries"]
    assert contract.reason and contract.how == "email" and contract.result == "new"
    assert jobs["Account Executive @ Acme Inc."].reason == "location"
    assert jobs["Account Executive @ Acme"].result == "duplicate"  # in LinkedIn's alert first, then Indeed's
    # Robots first: LinkedIn and Indeed postings are never read, Built In's pages are
    assert not [u for u in pages.calls if "linkedin.com/jobs" in u or "indeed.com/viewjob" in u]
    assert "https://builtin.com/job/staff-data-engineer/9000001" in pages.calls
    _, rec = store.find("greenhouse:acme:101")
    assert rec["via"] == "linkedin-alert" and "From a LinkedIn job alert: https://www.linkedin.com/jobs/view/" \
        "4100000001/" in rec["note"]
    assert (r.count(result="new"), r.count(result="duplicate"), r.count(result="known")) == (7, 1, 0)


def test_new_alert_jobs_are_in_the_digest(web, watchlist):
    cfg, store, _, _ = take(watchlist, ["linkedin.eml", "builtin.eml", "indeed.eml"])
    d = build_digest(cfg, store)
    keys = {e.job.key for e in d.entries}
    assert {"greenhouse:acme:101", "ashby:initech:c1", "lever:globex:aaaa-1111", "manual:hooli:senior-data-engineer",
            "manual:umbrella-llc:field-engineer"} == keys
    assert d.rejected == {"title": 1, "location": 1}
    from jobwatch import report
    assert "`greenhouse:acme:101` (via linkedin-alert)" in report.to_markdown(d)
    assert {j["key"]: j["via"] for j in json.loads(report.to_json(d))["jobs"]}["ashby:initech:c1"] == "builtin-alert"


def test_jobs_already_tracked_are_left_alone(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    fetch_all(cfg, store)  # the watched boards first: Acme's two roles are known
    store.set_status(["greenhouse:acme:101"], "queued")
    pages = Pages()
    r = alerts.intake(cfg, store, emails("linkedin.eml"), page=pages)
    jobs = by_title(r)
    assert jobs["Senior Software Engineer, Platform @ Acme Inc."].result == "known"
    assert jobs["Account Executive @ Acme Inc."].key == "greenhouse:acme:102"  # the same job seen on its board
    assert store.find("greenhouse:acme:101")[1]["status"] == "queued" and not store.find(
        "greenhouse:acme:101")[1]["via"]
    again = alerts.intake(cfg, store, emails("linkedin.eml"), page=pages)
    assert {f.result for f in again.found} == {"known"}


def test_a_direct_board_link_and_a_page_that_links_to_the_board(web, watchlist):
    cfg, store, r, pages = take(watchlist, ["other.eml"])
    jobs = by_title(r)
    assert (jobs["Senior Software Engineer, Platform @ Acme"].how,
            jobs["Senior Software Engineer, Platform @ Acme"].key) == ("posting", "greenhouse:acme:101")
    globex = jobs["Machine Learning Engineer @ Globex"]
    assert (globex.how, globex.key) == ("posting", "lever:globex:aaaa-1111")
    assert store.find(globex.key)[1]["via"] == "example-alert"
    # The same jobs from LinkedIn and Indeed later: already tracked from their boards
    later = alerts.intake(cfg, store, emails("linkedin.eml", "indeed.eml"), page=pages)
    assert by_title(later)["Senior Software Engineer, Platform @ Acme Inc."].result == "known"
    assert by_title(later)["Machine Learning Engineer @ Globex"].result == "known"


def test_a_job_the_email_names_no_place_for_is_read_from_its_board(web, watchlist):
    """MyGreenhouse's emails give a title and a company only: kept as emailed, the job would fail the location
    filter, so it's read from its board, which says where it is."""
    _, store, r, _ = take(watchlist, ["mygreenhouse.eml"])
    (found,) = r.found
    assert (found.how, found.key, found.reason) == ("posting", "greenhouse:acme:101", None)
    assert store.find("greenhouse:acme:101")[1]["via"] == "greenhouse-jobs-alert"


def test_dry_run_records_nothing(web, watchlist):
    _, store, r, _ = take(watchlist, ["linkedin.eml", "builtin.eml", "indeed.eml"], dry_run=True)
    assert r.count(result="new") == 7 and r.dry_run
    assert store.jobs(include_closed=True) == []
    assert alerts.summary(r).startswith("Dry run: nothing recorded. Read 3 email(s): 8 job(s)")


def test_no_follow_reads_nothing(web, watchlist):
    _, store, r, pages = take(watchlist, ["linkedin.eml", "builtin.eml", "indeed.eml"], follow=False)
    assert pages.calls == [] and web.calls == []
    assert {f.how for f in r.found} == {"email"}
    assert store.find("manual:acme-inc:senior-software-engineer-platform")[0].pay() == "$180K–$240K"


# -- Indeed company alerts: every link is a redirect with no job id

class Redirects:
    """Stands in for alerts.resolve_redirect: the posting each redirect leads to (by its first token)."""

    def __init__(self, fail=()):
        self.fail, self.calls = set(fail), []

    def __call__(self, url, timeout=10):
        self.calls.append(url)
        token = url.split("/f/a/")[1].split("~")[0]
        if token in self.fail:
            raise sources.SourceError(f"{url}: timed out")
        jk = {"TOKEN-A1": "aa11bb22cc33dd44", "TOKEN-A2": "ee55ff66aa77bb88", "TOKEN-B1": "aa11bb22cc33dd44"}[token]
        return f"https://www.indeed.com/viewjob?jk={jk}&from=ja&tk=TOKEN"


def test_an_indeed_redirect_is_a_job_link_whose_id_is_found_by_following_it():
    link = "https://engage.indeed.com/f/a/TOKEN-A1~~/TOKEN-A1~/LONG-TOKEN-A1"
    assert alerts.job_link(link) == ("indeed", link)
    assert alerts.job_link("https://engage.indeed.com/f/unsubscribe/TOKEN") is None
    found = alerts.parse(emails("indeed_company.eml")[0])
    assert [(a.title, a.company, a.location, a.pay) for a in found] == [
        ("Data Platform Engineer", "Soylent", "Denver, CO", "$130,000 - $190,000 a year"),
        ("Machine Learning Engineer", "Soylent", "Remote", "$150,000 - $210,000 a year"),
    ]
    assert alerts.indeed_redirect(found[0].url)


def test_indeed_company_alert_jobs_are_keyed_by_the_posting(web, watchlist):
    redirect = Redirects()
    _, store, r, _ = take(watchlist, ["indeed_company.eml"], redirect=redirect)
    assert r.count(result="new") == 2 and r.empty == []
    assert [f.alert.url for f in r.found] == ["https://www.indeed.com/viewjob?jk=aa11bb22cc33dd44",
                                              "https://www.indeed.com/viewjob?jk=ee55ff66aa77bb88"]
    assert {j.url for j, _ in store.jobs(include_closed=True)} == {f.alert.url for f in r.found}
    assert {f.alert.via for f in r.found} == {"indeed-alert"}


def test_the_same_job_in_a_later_indeed_company_alert_is_not_tracked_again(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    first = alerts.intake(cfg, store, emails("indeed_company.eml"), page=Pages(), redirect=Redirects())
    again = alerts.intake(cfg, store, emails("indeed_company_again.eml"), page=Pages(), redirect=Redirects())
    assert first.count(result="new") == 2
    assert again.count(result="known") == 1 and again.count(result="new") == 0  # another token, the same jk
    assert len(store.jobs(include_closed=True)) == 2
    both = alerts.intake(cfg, Store(cfg.state), emails("indeed_company.eml", "indeed_company_again.eml"),
                         page=Pages(), redirect=Redirects(), dry_run=True)
    assert both.count(result="known") == 2 and both.count(result="duplicate") == 1


def test_an_indeed_redirect_that_cant_be_followed_skips_that_job(web, watchlist):
    redirect = Redirects(fail={"TOKEN-A1"})
    _, store, r, _ = take(watchlist, ["indeed_company.eml"], redirect=redirect)
    skipped, new = r.found
    assert skipped.result == "skipped" and "couldn't follow the Indeed redirect" in skipped.reason
    assert new.result == "new" and new.alert.url.endswith("jk=ee55ff66aa77bb88")
    assert len(store.jobs(include_closed=True)) == 1
    text = alerts.summary(r)
    assert "Skipped 1: couldn't follow the Indeed redirect" in text
    assert alerts.to_dict(r)["skipped"] == 1


def test_an_indeed_redirect_to_something_else_is_not_a_job(web, watchlist):
    def redirect(url, timeout=10):
        return "https://www.indeed.com/legal" if "TOKEN-A1" in url else Redirects()(url)

    _, _, r, _ = take(watchlist, ["indeed_company.eml"], redirect=redirect)
    assert [f.alert.title for f in r.found] == ["Machine Learning Engineer"] and r.count(result="skipped") == 0


def test_no_follow_skips_indeed_redirects_without_following_them(web, watchlist):
    redirect = Redirects()
    _, store, r, _ = take(watchlist, ["indeed_company.eml"], follow=False, redirect=redirect)
    assert redirect.calls == [] and r.count(result="skipped") == 2
    assert "--no-follow" in r.found[0].reason and store.jobs(include_closed=True) == []


def test_resolving_a_redirect_reads_no_posting(monkeypatch):
    """Each hop's Location is read from the 3xx reply; the walk stops at the first link that isn't a redirect."""
    import email.message
    import urllib.error
    hops = {"https://engage.indeed.com/f/a/T~~/T~/L": "https://engage.indeed.com/f/a/T2~~/T2~/L2",
            "https://engage.indeed.com/f/a/T2~~/T2~/L2": "https://www.indeed.com/viewjob?jk=aa11bb22cc33dd44&from=ja"}
    asked = []

    class Opener:
        def open(self, req, timeout=None):
            asked.append((req.full_url, timeout))
            headers = email.message.Message()
            headers["Location"] = hops[req.full_url]
            raise urllib.error.HTTPError(req.full_url, 302, "Found", headers, None)

    monkeypatch.setattr(alerts.urllib.request, "build_opener", lambda *handlers: Opener())
    assert alerts.resolve_redirect("https://engage.indeed.com/f/a/T~~/T~/L", timeout=3) \
        == "https://www.indeed.com/viewjob?jk=aa11bb22cc33dd44&from=ja"
    assert [u for u, _ in asked] == list(hops) and {t for _, t in asked} == {3}


# -- Indeed job-match emails: the Indeed app's job notifications, by email

def test_an_indeed_match_email_is_one_job_and_only_its_view_job_link_is_followed(web, watchlist):
    [a] = alerts.parse(emails("indeed_match.eml")[0])
    assert (a.title, a.company, a.location, a.pay, a.via) == (
        "Staff Detection Engineer", "Initech", "Remote", "$150,000 - $190,000 a year", "indeed-alert")
    assert a.url == "https://cts.indeed.com/v3/TOKEN-M1/VIEW-M1"
    assert alerts.job_link("https://cts.indeed.com/v3/TOKEN-M7/UNSUBSCRIBE-M7") is None  # never a job card
    followed = []

    def redirect(url, timeout=10):
        followed.append(url)
        return "https://www.indeed.com/rc/clk?jk=aa11bb22cc33dd44&from=match"

    _, _, r, _ = take(watchlist, ["indeed_match.eml"], redirect=redirect)
    assert followed == ["https://cts.indeed.com/v3/TOKEN-M1/VIEW-M1"]  # not the feedback or unsubscribe links
    assert [f.alert.url for f in r.found] == ["https://www.indeed.com/viewjob?jk=aa11bb22cc33dd44"]
    assert r.count(result="new") == 1 and r.empty == []


def test_an_indeed_match_email_in_html_takes_its_view_job_button():
    raw = ("From: Indeed <donotreply@match.indeed.com>\nSubject: Staff Detection Engineer @ Initech\n"
           "Content-Type: text/html; charset=UTF-8\n\n"
           '<p><a href="https://cts.indeed.com/v3/T1/A1">Staff Detection Engineer</a></p><p>Initech</p>'
           "<p>Remote</p><p>Salary: $150,000 - $190,000 a year</p>"
           '<p><a href="https://cts.indeed.com/v3/T2/A2">Apply now</a> '
           '<a href="https://cts.indeed.com/v3/T3/A3">View job</a></p>'
           '<p><a href="https://cts.indeed.com/v3/T4/A4">Unsubscribe</a></p>')
    [a] = alerts.parse(alerts.message(raw))
    assert (a.title, a.company, a.location, a.pay, a.url) == (
        "Staff Detection Engineer", "Initech", "Remote", "$150,000 - $190,000 a year", "https://cts.indeed.com/v3/T3/A3")
    assert alerts.parse(alerts.message(raw.replace(">View job<", ">See details<"))) == []  # no button: nothing
    assert alerts.parse(alerts.message(raw.replace(" @ Initech", " at Initech"))) == []  # not a match email


def test_summary_and_json(web, watchlist):
    _, _, r, _ = take(watchlist, ["linkedin.eml", "builtin.eml", "indeed.eml"])
    text = alerts.summary(r)
    assert "Read 3 email(s): 8 job(s), 0 already tracked, 1 repeated, 7 new." in text
    assert "5 pass your filters and are in the digest." in text
    assert "greenhouse:acme:101  Acme: Senior Software Engineer, Platform  (found on the company's board; via " \
           "linkedin-alert)" in text
    # A new job the filters leave out is only named, with why: a second run can't list it once it's tracked
    left = next(line for line in text.splitlines() if line.startswith("Left out by your filters: "))
    assert "Vandelay" in left and not any("Vandelay" in line and line.startswith("  ") for line in text.splitlines())
    assert "Left out" not in alerts.summary(r, every=True) and "Vandelay" in alerts.summary(r, every=True)
    d = alerts.to_dict(r)
    assert (d["new"], d["new_passing_filters"], d["repeated"]) == (7, 5, 1)


# -- The command and the MCP tool

def test_cli(web, watchlist, capsys, monkeypatch):
    cli.main(["-c", str(watchlist), "alerts", str(FIXTURES / "linkedin.eml"), "--no-follow"])
    out = capsys.readouterr().out
    assert "Read 1 email(s): 3 job(s), 0 already tracked, 0 repeated, 3 new." in out
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO((FIXTURES / "linkedin.eml").read_bytes())))
    cli.main(["-c", str(watchlist), "alerts", "-", "--no-follow", "--format", "json"])
    assert json.loads(capsys.readouterr().out)["known"] == 3
    with pytest.raises(SystemExit, match="give the alert emails"):
        cli.main(["-c", str(watchlist), "alerts"])
    with pytest.raises(SystemExit, match=r"alerts\.imap"):
        cli.main(["-c", str(watchlist), "alerts", "--imap"])


def test_mcp_tool(web, watchlist, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    raw = [(FIXTURES / n).read_text() for n in ("linkedin.eml", "indeed.eml")]
    out = mcp.import_job_alerts(raw, follow_links=False)
    assert (out["emails"], out["new"], out["repeated"]) == (2, 5, 1)
    assert out["found"][0]["link"] == "https://www.linkedin.com/jobs/view/4100000001/"
    assert mcp.import_job_alerts(raw, follow_links=False)["known"] == 5


# -- IMAP, optional

IMAP_WATCHLIST = "\nalerts:\n  imap:\n    host: imap.example.com\n    user: you@example.com\n"


class FakeIMAP:
    """Stands in for imaplib.IMAP4_SSL; the last one made is `FakeIMAP.last`."""

    last = None

    def __init__(self, host, port, ssl_context=None):
        self.host, self.port, self.calls = host, port, []
        FakeIMAP.last = self

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def select(self, folder, readonly=False):
        self.calls.append(("select", folder, readonly))
        return "OK", [b"2"]

    def search(self, charset, *criteria):
        self.calls.append(("search", *criteria))
        return "OK", [b"1 2" if "linkedin" in criteria[-1] else b"2"]

    def store(self, i, command, flags):
        self.calls.append(("store", i, command, flags))
        return "OK", [i]

    def fetch(self, i, what):
        self.calls.append(("fetch", i, what))
        name = {b"1": "linkedin.eml", b"2": "indeed.eml"}[i]
        return "OK", [(b"1 (BODY[] {100}", (FIXTURES / name).read_bytes()), b")"]

    def logout(self):
        self.calls.append(("logout",))


def test_imap_settings(tmp_path, watchlist):
    for extra, error in (("    password: hunter2\n", "doesn't take a password"),
                         ("", "needs password_env .* or keychain"),
                         ("    password_env: X\n    color: blue\n", "unknown alerts.imap setting")):
        path = tmp_path / "w.yaml"
        path.write_text(watchlist.read_text() + IMAP_WATCHLIST + extra)
        with pytest.raises(config.ConfigError, match=error):
            config.load(path)
    path.write_text(watchlist.read_text() + IMAP_WATCHLIST + "    password_env: JOBWATCH_IMAP_PASSWORD\n")
    cfg = config.load(path)
    assert cfg.imap.host == "imap.example.com" and cfg.imap.senders == config.ALERT_SENDERS
    assert config.load(watchlist).imap is None  # off unless set


def test_imap_reads_without_marking_anything(tmp_path, watchlist, web, capsys, monkeypatch):
    path = tmp_path / "w.yaml"
    path.write_text(watchlist.read_text() + IMAP_WATCHLIST + "    password_env: JOBWATCH_IMAP_PASSWORD\n")
    monkeypatch.setenv("JOBWATCH_IMAP_PASSWORD", "not-a-real-password")
    monkeypatch.setattr(alerts.imaplib, "IMAP4_SSL", FakeIMAP)
    msgs = alerts.imap_messages(config.load(path).imap, today=date(2026, 10, 8))
    assert [alerts.sender(m) for m in msgs] == ["jobalerts-noreply@linkedin.com", "donotreply@jobalert.indeed.com"]
    calls = FakeIMAP.last.calls
    assert ("login", "you@example.com", "not-a-real-password") in calls and calls[-1] == ("logout",)
    assert ("select", '"INBOX"', True) in calls  # read-only
    assert {c[2] for c in calls if c[0] == "fetch"} == {"(BODY.PEEK[])"}  # PEEK: nothing marked read
    assert not [c for c in calls if c[0] == "store"]
    assert ("search", "SINCE", "05-Oct-2026", "FROM", '"jobalerts-noreply@linkedin.com"') in calls
    cli.main(["-c", str(path), "alerts", "--imap", "--no-follow"])
    out = capsys.readouterr()
    assert "Read 2 email(s)" in out.out and "not-a-real-password" not in out.out + out.err


def test_alerts_imap_days_and_sender_widen_one_read_and_a_dry_run_marks_nothing(tmp_path, watchlist, monkeypatch):
    path = tmp_path / "w.yaml"
    path.write_text(watchlist.read_text() + IMAP_WATCHLIST + "    password_env: JOBWATCH_IMAP_PASSWORD\n"
                    "    mark_read: true\n")
    monkeypatch.setenv("JOBWATCH_IMAP_PASSWORD", "not-a-real-password")
    monkeypatch.setattr(alerts.imaplib, "IMAP4_SSL", FakeIMAP)
    cli.main(["-c", str(path), "alerts", "--imap", "--no-follow", "--dry-run", "--days", "60",
              "--sender", "jobalert.indeed.com"])
    calls = FakeIMAP.last.calls
    assert ("select", '"INBOX"', True) in calls and not [c for c in calls if c[0] == "store"]  # dry run: read-only
    searches = [c for c in calls if c[0] == "search"]
    assert len(searches) == 1 and searches[0][-1] == '"jobalert.indeed.com"'  # only the sender asked for
    day = date.today() - timedelta(days=60)
    assert searches[0][1:3] == ("SINCE", f"{day.day:02d}-{alerts._MONTHS[day.month - 1]}-{day.year}")
    cli.main(["-c", str(path), "alerts", "--imap", "--no-follow"])  # a real run still marks them read
    assert [c for c in FakeIMAP.last.calls if c[0] == "store"]


def test_the_daily_alerts_job_reads_one_sender_over_a_week_at_a_clock_time(tmp_path, watchlist, monkeypatch, capsys):
    job = alerts_job.definition(tmp_path / "w.yaml")
    args = job["ProgramArguments"]
    assert args[args.index("alerts"):][:2] == ["alerts", "--imap"]
    assert args[args.index("--days") + 1] == "7" and args[args.index("--sender") + 1] == "builtin.com"
    assert job["StartCalendarInterval"] == {"Hour": 9, "Minute": 15} and str(tmp_path / "w.yaml") in args
    assert "--sender" not in alerts_job.definition(tmp_path / "w.yaml", ())["ProgramArguments"]  # none: all senders
    ran = []
    monkeypatch.setattr(alerts_job, "_mac", lambda: None)
    monkeypatch.setattr(alerts_job, "_launchctl", lambda *a, check=True: ran.append(a))
    monkeypatch.setattr(alerts_job.Path, "home", lambda: tmp_path)
    with pytest.raises(SystemExit, match="there's none"):
        cli.main(["-c", str(watchlist), "alerts", "--install"])  # no alerts.imap: nothing to read
    path = tmp_path / "w.yaml"
    path.write_text(watchlist.read_text() + IMAP_WATCHLIST + "    password_env: X\n")
    cli.main(["-c", str(path), "alerts", "--install"])
    assert "daily at 9:15" in capsys.readouterr().out and ran[-1][0] == "bootstrap"
    assert alerts_job.plist_path().exists()
    cli.main(["-c", str(path), "alerts", "--uninstall"])
    assert not alerts_job.plist_path().exists()


def test_mark_read_marks_each_alert_it_read_as_read(tmp_path, watchlist, monkeypatch):
    path = tmp_path / "w.yaml"
    path.write_text(watchlist.read_text() + IMAP_WATCHLIST + "    password_env: JOBWATCH_IMAP_PASSWORD\n"
                    "    mark_read: true\n")
    monkeypatch.setenv("JOBWATCH_IMAP_PASSWORD", "not-a-real-password")
    cfg = config.load(path)
    assert cfg.imap.mark_read and config.defaults()["alerts"]["imap"]["mark_read"] is False
    msgs = alerts.imap_messages(cfg.imap, today=date(2026, 10, 8), connect=FakeIMAP)
    calls = FakeIMAP.last.calls
    assert len(msgs) == 2 and ("select", '"INBOX"', False) in calls  # read-write, to set the flag
    assert [c[1:] for c in calls if c[0] == "store"] == [(b"1", "+FLAGS", "\\Seen"), (b"2", "+FLAGS", "\\Seen")]
    assert {c[2] for c in calls if c[0] == "fetch"} == {"(BODY.PEEK[])"}  # flagged on purpose, not by the fetch


def test_every_check_reads_the_mailbox_too(tmp_path, watchlist, web, monkeypatch):
    """With alerts.imap set, a check for new jobs (the schedule's, the page's button, `jobwatch fetch`) reads the
    alert emails too, so LinkedIn's and Indeed's jobs come in with the boards'; a mailbox it can't read is
    reported like a failed board, and the boards are still checked."""
    path = tmp_path / "w.yaml"
    path.write_text(watchlist.read_text() + IMAP_WATCHLIST + "    password_env: JOBWATCH_IMAP_PASSWORD\n")
    monkeypatch.setenv("JOBWATCH_IMAP_PASSWORD", "not-a-real-password")
    monkeypatch.setattr(alerts, "intake", functools.partial(alerts.intake, follow=False))  # no links read
    cfg = config.load(path)
    store = Store(cfg.state)
    r = fetch_all(cfg, store, mail=FakeIMAP)
    assert r.emails == 2 and r.boards == 3 and not r.errors
    from_mail = [k for k in r.new if k.startswith("manual:")]
    assert from_mail and all(store.find(k)[1]["via"] for k in from_mail)
    from jobwatch import report
    assert "(with 2 job-alert email(s) from the mailbox)." in report.fetch_summary(r)
    assert store.last_fetch()["new"] == len(r.new)

    monkeypatch.delenv("JOBWATCH_IMAP_PASSWORD")
    r = fetch_all(cfg, store, mail=FakeIMAP)
    assert r.boards == 3 and r.emails is None and "JOBWATCH_IMAP_PASSWORD" in r.errors[watch.MAILBOX]
    assert config.load(watchlist).imap is None and fetch_all(config.load(watchlist), store).emails is None


def test_how_often_the_mailbox_is_read_alone(tmp_path, watchlist):
    path = tmp_path / "w.yaml"
    base = watchlist.read_text() + IMAP_WATCHLIST + "    password_env: X\n"
    path.write_text(base)
    assert config.load(path).imap.every is None  # with each check only, unless set
    for every, want in (("2h", timedelta(hours=2)), ("90m", timedelta(minutes=90)), ("off", None), ("0", None)):
        path.write_text(base + f"    every: {every}\n")
        assert config.load(path).imap.every == want
    for every, error in (("5m", "at least 15m"), ("soon", "looks like 2h")):
        path.write_text(base + f"    every: {every}\n")
        with pytest.raises(config.ConfigError, match=error):
            config.load(path)


def test_the_page_reads_the_mailbox_between_checks(tmp_path, watchlist, web, monkeypatch):
    """alerts.imap.every: the emails' jobs come in without asking any board, and it doesn't count as a check, so the
    boards' schedule stays as it is."""
    path = tmp_path / "w.yaml"
    path.write_text(f"{watchlist.read_text()}{IMAP_WATCHLIST}    password_env: JOBWATCH_IMAP_PASSWORD\n    every: 2h\n")
    monkeypatch.setenv("JOBWATCH_IMAP_PASSWORD", "not-a-real-password")
    monkeypatch.setattr(alerts.imaplib, "IMAP4_SSL", FakeIMAP)
    monkeypatch.setattr(alerts, "intake", functools.partial(alerts.intake, follow=False))  # no links read
    monkeypatch.setattr(ui, "fetch_all", lambda *a, **k: pytest.fail("checked the boards"))
    refresher = ui.Refresher(ui.App(path, background=False))
    start = datetime.now(UTC)
    assert refresher.mail_due(start)  # none read yet
    assert refresher.read_mail(start) > 0
    assert not refresher.mail_due(start + timedelta(hours=1, minutes=59))
    assert refresher.mail_due(start + timedelta(hours=2))
    assert Store(config.load(path).state).last_fetch() is None  # not a check


def test_a_check_counts_as_a_read_of_the_mailbox(tmp_path, watchlist, web, monkeypatch):
    path = tmp_path / "w.yaml"
    path.write_text(f"{watchlist.read_text()}{IMAP_WATCHLIST}    password_env: JOBWATCH_IMAP_PASSWORD\n    every: 2h\n")
    monkeypatch.setenv("JOBWATCH_IMAP_PASSWORD", "not-a-real-password")
    monkeypatch.setattr(alerts.imaplib, "IMAP4_SSL", FakeIMAP)
    monkeypatch.setattr(alerts, "intake", functools.partial(alerts.intake, follow=False))
    refresher = ui.Refresher(ui.App(path, background=False))
    refresher.fetch()
    assert not refresher.mail_due()
    assert refresher.mail_due(datetime.now(UTC) + timedelta(hours=2))


def test_without_every_the_mailbox_waits_for_a_check(tmp_path, watchlist):
    path = tmp_path / "w.yaml"
    path.write_text(watchlist.read_text() + IMAP_WATCHLIST + "    password_env: JOBWATCH_IMAP_PASSWORD\n")
    assert not ui.Refresher(ui.App(path, background=False)).mail_due()
    assert not ui.Refresher(ui.App(watchlist, background=False)).mail_due()  # no mailbox at all


def test_imap_password_from_the_keychain(monkeypatch):
    settings = config.Imap(host="imap.example.com", user="you@example.com", keychain="jobwatch-imap")
    seen = []

    def run(args, **kw):
        seen.append(args)
        return subprocess.CompletedProcess(args, 0, stdout="from-keychain\n", stderr="")
    monkeypatch.setattr(alerts.subprocess, "run", run)
    assert alerts.imap_password(settings) == "from-keychain"
    assert seen == [["security", "find-generic-password", "-s", "jobwatch-imap", "-a", "you@example.com", "-w"]]
    monkeypatch.setattr(alerts.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 44, "", ""))
    with pytest.raises(alerts.AlertError, match="no password in the keychain item 'jobwatch-imap'"):
        alerts.imap_password(settings)
    with pytest.raises(alerts.AlertError, match="set the environment variable NOPE"):
        alerts.imap_password(config.Imap(host="h", user="u", password_env="NOPE"))


# -- The fixtures themselves

def test_fixtures_hold_no_personal_data():
    """Sample alerts are made up: example.com addresses, placeholder tokens, made-up companies."""
    for f in FIXTURES.iterdir():
        text = f.read_text()
        addresses = set(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text))
        assert addresses <= {"you@example.com", "jobalerts-noreply@linkedin.com", "support@builtin.com",
                             "donotreply@jobalert.indeed.com", "digest@jobs.example.org", "alert-0001@example.com",
                             "alert-0002@example.com", "alert-0003@example.com", "alert-0004@example.com",
                             "alert-0005@example.com", "alert-0006@example.com", "alert-0007@example.com",
                             "alert-0008@example.com", "alert-0009@example.com", "noreply@jobright.ai",
                             "donotreply@match.indeed.com",
                             "no-reply@us.greenhouse-jobs.com"}, f
        # No real tracking tokens: long opaque runs of letters and digits
        assert not re.search(r"(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{20,}", text), f


def test_a_base64_raw_message_is_decoded():
    """Gmail's API gives a raw message base64url-encoded, unpadded; a connector may pass that along as is."""
    raw = (FIXTURES / "indeed.eml").read_bytes()
    want = [a.company for a in alerts.parse(alerts.message(raw))]
    gmail = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    assert [a.company for a in alerts.parse(alerts.message(gmail))] == want
    wrapped = base64.encodebytes(raw)  # standard alphabet, line-wrapped
    assert [a.company for a in alerts.parse(alerts.message(wrapped))] == want
    # Text that merely looks like base64 stays text.
    plain = "Engineers wanted for remote roles at Hooli and Globex this week apply soon thanks a lot"
    assert alerts.bodies(alerts.message(plain))[1].strip() == plain


# -- Boards already found for a company, and looking again for jobs saved with no posting text

def posting_of(job_id, title, company="Umbrella Corp", content="&lt;p&gt;Build &lt;b&gt;Rust&lt;/b&gt; services. Pay "
               "$150,000 &amp;mdash; $190,000 USD&lt;/p&gt;"):
    return {"id": job_id, "title": title, "company_name": company, "content": content,
            "absolute_url": f"https://job-boards.greenhouse.io/umbrellacorp/jobs/{job_id}",
            "location": {"name": "Remote, United States"}, "offices": [], "metadata": [], "departments": []}


def umbrella_board(web, *jobs):
    web.responses["https://boards-api.greenhouse.io/v1/boards/umbrellacorp/jobs?content=true"] = {"jobs": list(jobs)}


def emailed(store, company="Umbrella", title="Platform Engineer", via="linkedin-alert"):
    """A job saved as an alert email has it: title, company and place only."""
    job = alerts.email_job(alerts.Alert(title, company, "United States", url="https://www.linkedin.com/jobs/view/1/",
                                        site="linkedin", via=via))
    store.keep(job)
    store.set_via(job.key, via)
    return job.key


def test_the_board_already_found_for_a_company_is_used(web, watchlist):
    """The slug isn't the name ("umbrellacorp"): probing "umbrella" finds nothing, but the store knows it."""
    umbrella_board(web, posting_of(7, "Platform Engineer"))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    assert alerts._Resolver(cfg.boards, None, store).on_board("Platform Engineer", "Umbrella", "") is None
    store.note_unwatched("umbrella", "Umbrella", "manual:umbrella:x", "greenhouse:umbrellacorp", "posting")
    found = alerts._Resolver(cfg.boards, None, store).on_board("Platform Engineer", "Umbrella", "")
    assert found.key == "greenhouse:umbrellacorp:7" and found.company_name == "Umbrella Corp"


def test_the_board_another_of_the_companys_jobs_links_to_is_used(web, watchlist):
    """No board was found for the company by name, but a job there added by hand links to its posting on one."""
    umbrella_board(web, posting_of(7, "Platform Engineer"))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    store.note_unwatched("umbrella", "Umbrella", "x", "", None)  # looked up by name: nothing found
    store.add("Umbrella", "Sales Lead", url="https://job-boards.greenhouse.io/umbrellacorp/jobs/9")
    found = alerts._Resolver(cfg.boards, None, store).on_board("Platform Engineer", "Umbrella", "")
    assert found.key == "greenhouse:umbrellacorp:7"


def test_backfill_fills_in_a_job_saved_with_no_text(web, watchlist):
    umbrella_board(web, posting_of(7, "Platform Engineer"), posting_of(8, "Sales Lead"))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    key = emailed(store)
    store.set_status([key], "queued", "referral asked")
    store.note_unwatched("umbrella", "Umbrella", key, "greenhouse:umbrellacorp", "posting")
    assert store.find(key)[0].description == ""
    dry = alerts.backfill(cfg, store, dry_run=True)
    assert (dry.tried, [j.key for j in dry.filled]) == (1, ["greenhouse:umbrellacorp:7"])
    assert store.find(key)[0].description == "" and "dry run" in alerts.backfill_summary(dry).lower()
    r = alerts.backfill(cfg, store)
    job, rec = store.find(key)  # still the same job: its key, status and note stay
    assert len(r.filled) == 1 and job.key == key and rec["status"] == "queued" and "referral asked" in rec["note"]
    assert "Rust services" in job.description and job.url == "https://job-boards.greenhouse.io/umbrellacorp/jobs/7"
    assert job.pay() == "$150K–$190K" and "linkedin.com/jobs/view/1" in rec["note"]
    assert store.textless_alert_jobs() == []
    assert not any("linkedin.com" in c for c in web.calls)


def test_backfill_keeps_a_link_the_board_can_be_read_by(web, watchlist):
    """A board embedded on the company's careers page gives that page as the posting's link, which names no board:
    the job gets the board's own page instead, so the daily posting check can still read it."""
    embedded = {**posting_of(7, "Platform Engineer"), "absolute_url": "https://umbrella.example/careers?gh_jid=7"}
    umbrella_board(web, embedded)
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    key = emailed(store)
    store.note_unwatched("umbrella", "Umbrella", key, "greenhouse:umbrellacorp", "posting")
    alerts.backfill(cfg, store)
    assert store.find(key)[0].url == "https://job-boards.greenhouse.io/umbrellacorp/jobs/7"


def test_backfill_tries_a_missing_job_once_a_day_and_only_so_many(web, watchlist):
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    for n in range(3):
        emailed(store, "Initech", f"Quality Analyst {n}")
    assert alerts.backfill(cfg, store, limit=2).tried == 2  # the cap
    r = alerts.backfill(cfg, store, limit=2)  # the two tried are left for a day; the third is next
    assert (r.tried, r.waiting) == (1, 2)
    assert alerts.backfill(cfg, store).tried == 0
    with store.db:
        store.db.execute("UPDATE backfill_tried SET tried_at='2020-01-01T00:00:00+00:00'")
    assert alerts.backfill(cfg, store).tried == 3


def test_backfill_leaves_other_jobs_alone(web, watchlist):
    umbrella_board(web, posting_of(7, "Platform Engineer"))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    store.note_unwatched("umbrella", "Umbrella", "x", "greenhouse:umbrellacorp", "posting")
    store.add("Umbrella", "Platform Engineer", url="https://example.com/x")  # added by hand, not from an alert
    done = emailed(store, "Umbrella", "Platform Engineer", via="indeed-alert")
    store.set_description(done, "Already pasted.")
    assert alerts.backfill(cfg, store).tried == 0


def test_the_regular_check_fills_in_alert_jobs(web, watchlist):
    umbrella_board(web, posting_of(7, "Platform Engineer"))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    key = emailed(store)
    store.note_unwatched("umbrella", "Umbrella", key, "greenhouse:umbrellacorp", "posting")
    fetch_all(cfg, store)
    assert "Rust services" in store.find(key)[0].description
    assert any("own board" in a["text"] for a in store.activity())


# -- A job its company took down and posted again (a new id, the same title): an alert for the live one

def closed_umbrella(watchlist, status="new"):
    """(store, key) for an Umbrella job added from an alert, whose own link was a posting that has since closed."""
    store = Store(config.load(watchlist).state)
    job = store.add("Umbrella", "Platform Engineer", url="https://job-boards.greenhouse.io/umbrellacorp/jobs/9",
                    status=status)
    store.set_closed(job.key, True)
    return store, job.key


def umbrella_alert():
    return alerts.Alert("Platform Engineer", "Umbrella", "United States", "$180,000 - $230,000",
                        "https://www.linkedin.com/jobs/view/2/", "linkedin", "linkedin-alert")


def umbrella_taker(watchlist, store, **kw):
    return alerts.Taker(config.load(watchlist), store, alerts.Intake(), page=Pages(), **kw)


def test_an_alert_for_a_closed_job_posted_again_tracks_the_live_posting(web, watchlist):
    umbrella_board(web, posting_of(7, "Platform Engineer"))
    store, old = closed_umbrella(watchlist)
    f = umbrella_taker(watchlist, store).take(umbrella_alert())
    assert (f.result, f.how, f.key) == ("new", "board", "greenhouse:umbrellacorp:7")
    job, rec = store.find(f.key)
    assert rec["status"] == "new" and not rec["closed"] and job.url.endswith("/jobs/7")
    assert f.repost == old and f"Posted again: {old}" in rec["note"] and "closed" in rec["note"]
    assert store.find(old)[1]["closed"]  # the old record stays as it was
    # The next alert for it finds the live one tracked: no third record, and the closed one isn't matched again
    g = umbrella_taker(watchlist, store).take(umbrella_alert())
    assert (g.result, g.key, g.repost) == ("known", f.key, None)
    assert [j.key for j, _ in store.jobs()] == [f.key]


def test_a_closed_job_the_board_does_not_list_stays_closed(web, watchlist):
    umbrella_board(web, posting_of(8, "Sales Lead"))
    store, old = closed_umbrella(watchlist)
    f = umbrella_taker(watchlist, store).take(umbrella_alert())
    assert (f.result, f.key, f.repost) == ("known", old, None) and store.find(old)[1]["closed"]
    assert store.jobs() == []


def test_a_closed_job_the_alert_finds_on_its_board_under_its_own_key_is_reopened(web, watchlist):
    umbrella_board(web, posting_of(7, "Platform Engineer"))
    store = Store(config.load(watchlist).state)
    job = sources.posting("https://job-boards.greenhouse.io/umbrellacorp/jobs/7")
    store.keep(job)
    store.set_closed(job.key, True)
    store.note_unwatched("umbrella", "Umbrella", job.key, "greenhouse:umbrellacorp", "posting")
    f = umbrella_taker(watchlist, store).take(umbrella_alert())
    assert (f.result, f.key, f.repost) == ("known", job.key, None) and not store.find(job.key)[1]["closed"]


def test_a_job_applied_to_that_was_posted_again_comes_in_flagged_as_the_repost(web, watchlist):
    umbrella_board(web, posting_of(7, "Platform Engineer"))
    store, old = closed_umbrella(watchlist, status="applied")
    f = umbrella_taker(watchlist, store).take(umbrella_alert())
    assert (f.result, f.key, f.repost) == ("new", "greenhouse:umbrellacorp:7", old)
    assert f.same and f.same.other.key == old and store.find(old)[1]["status"] == "applied"


def test_no_follow_leaves_a_closed_job_closed(web, watchlist):
    umbrella_board(web, posting_of(7, "Platform Engineer"))
    store, old = closed_umbrella(watchlist)
    f = umbrella_taker(watchlist, store, follow=False).take(umbrella_alert())
    assert (f.result, f.key) == ("known", old) and web.calls == []


def test_alerts_backfill_command(web, watchlist, capsys):
    umbrella_board(web, posting_of(7, "Platform Engineer"))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    key = emailed(store)
    store.note_unwatched("umbrella", "Umbrella", key, "greenhouse:umbrellacorp", "posting")
    cli.main(["--config", str(watchlist), "alerts", "--backfill", "--dry-run"])
    assert "1 would be filled in" in capsys.readouterr().out and store.find(key)[0].description == ""
    missing = emailed(store, "Initech", "Quality Analyst")
    cli.main(["--config", str(watchlist), "alerts", "--backfill"])
    assert "1 filled in" in capsys.readouterr().out and store.find(key)[0].description
    cli.main(["--config", str(watchlist), "alerts", "--backfill"])  # the one not found waits a day...
    assert "Looked for 0 job(s)" in capsys.readouterr().out
    cli.main(["--config", str(watchlist), "alerts", "--backfill", "--again"])  # ...unless asked again
    assert "Looked for 1 job(s)" in capsys.readouterr().out and not store.find(missing)[0].description


def test_sitemap_places_reads_a_country_written_as_an_object():
    data = {"jobLocation": {"@type": "Place", "address": {
        "addressCountry": {"@type": "Country", "name": "US"}, "addressLocality": "Remote", "addressRegion": "OR,US"}}}
    assert sources._sitemap_places(data)
