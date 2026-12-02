"""The job list extractor (chrome-extension/job-lists.js), run in Chromium against made-up LinkedIn and Indeed list
pages (tests/fixtures/lists), and the copy jobwatch ships for `import-list --script`.

The browser tests are skipped unless Playwright and its Chromium are installed:

    pip install playwright && playwright install chromium
"""
# ruff: noqa: E501  (cards' text as the site writes it)

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobwatch import joblist

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "chrome-extension" / "job-lists.js"
FIXTURES = Path(__file__).parent / "fixtures" / "lists"


def test_jobwatch_ships_the_extensions_extractor():
    assert joblist.script() == SCRIPT.read_text(encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_linkedin_cards_text_reads_as_a_record(tmp_path):
    js = tmp_path / "case.js"
    js.write_text(f"""const L = require({json.dumps(str(SCRIPT))});
console.log(JSON.stringify([
  L.parseLinkedIn("Senior Platform Engineer  (Verified job)\\nSenior Platform Engineer \\n\\nInitech\\n\\nBoulder, CO (Remote)\\n\\nPosted 9 minutes ago\\n9 minutes ago\\n\\n · \\n\\nBe an early applicant\\n\\n · \\n\\nEasy Apply", "4100000001"),
  L.parseLinkedIn("Platform Engineer (Verified job)\\nPlatform Engineer \\n\\nGlobex\\n\\nBoulder, CO\\n\\n$120K/yr - $180K/yr\\n\\n401(k) benefit\\n\\n1 connection works here\\n\\nSaved", "4100000002"),
  L.parseLinkedIn("", "4100000003"),
  L.parseLinkedIn("Staff Engineer, Initech Tools - Remote: Selected, Staff Engineer, Initech Tools - Remote\\nStaff Engineer, Initech Tools - Remote with verification\\n\\nGlobex\\n\\nBoulder, CO", "4100000004"),
  L.parseLinkedIn("Selected, Staff Engineer\\nStaff Engineer\\n\\nGlobex\\n\\nBoulder, CO", "4100000005", "Staff Engineer"),
]));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    first, second, empty, selected, hinted = json.loads(r.stdout)
    assert selected["title"] == "Staff Engineer, Initech Tools - Remote" and selected["company"] == "Globex"
    assert hinted["title"] == "Staff Engineer" and hinted["company"] == "Globex"
    assert first == {"source": "linkedin", "id": "4100000001", "title": "Senior Platform Engineer",
                     "company": "Initech", "location": "Boulder, CO (Remote)", "pay": "", "posted": "9 minutes ago"}
    assert second["pay"] == "$120K/yr - $180K/yr" and second["location"] == "Boulder, CO" and not second["posted"]
    assert empty is None


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception as e:  # no Chromium downloaded
            pytest.skip(f"no Chromium for Playwright: {e}")
        yield b
        b.close()


def open_list(browser, name: str):
    page = browser.new_page()
    page.goto((FIXTURES / name).as_uri())
    page.add_script_tag(path=str(SCRIPT))
    return page


def test_linkedin_every_page_is_read_scrolled_to_its_end_and_each_job_once(browser):
    page = open_list(browser, "linkedin_list.html")
    try:
        assert len(page.evaluate("JWList.readList(document)")) == 3  # before scrolling, as LinkedIn renders it
        got = page.evaluate("JWList.readAll({maxPages: 5})")
        assert [r["id"] for r in got] == [f"410000000{i}" for i in range(1, 7)]
        first = got[0]
        assert first == {"source": "linkedin", "id": "4100000001", "title": "Senior Platform Engineer",
                         "company": "Initech", "location": "Boulder, CO (Hybrid)", "pay": "$120K/yr - $180K/yr",
                         "posted": "9 minutes ago"}
        assert got[1]["title"] == "Security Automation Engineer" and got[1]["company"] == "Globex Corporation"
        assert got[3]["posted"] == "2 days ago" and got[4]["pay"] == "$120K/yr"
        assert page.evaluate("JWList.lastRun") == {"pages": 2, "jobs": 6, "nextUrl": None}
    finally:
        page.close()


def test_linkedin_the_page_cap_stops_the_paging(browser):
    page = open_list(browser, "linkedin_list.html")
    try:
        got = page.evaluate("JWList.readAll({maxPages: 1})")
        assert len(got) == 5 and page.evaluate("JWList.lastRun.pages") == 1
    finally:
        page.close()


def test_indeed_cards_read_with_missing_fields_and_next_is_a_link(browser):
    page = open_list(browser, "indeed_list.html")
    try:
        got = page.evaluate("JWList.readPage({source: 'indeed'})")
        assert [r["id"] for r in got] == [f"a1b2c3d4e5f6000{i}" for i in range(1, 5)]
        assert got[0] == {"source": "indeed", "id": "a1b2c3d4e5f60001", "title": "Senior Platform Engineer",
                          "company": "Initech", "location": "Boulder, CO 80301", "pay": "$120,000 - $180,000 a year",
                          "posted": "3 days ago"}
        assert got[1]["title"] == "Security Engineer" and got[1]["posted"].lower() == "just posted"
        assert got[2] == {"source": "indeed", "id": "a1b2c3d4e5f60003", "title": "Data Analyst",
                          "company": "Umbrella Corp", "location": "", "pay": "", "posted": ""}
        assert got[3]["company"] == "Hooli" and got[3]["pay"] == "$60 an hour"
        nxt = page.evaluate("JWList.next({source: 'indeed'})")
        assert nxt.endswith("/jobs?q=engineer&l=Boulder%2C+CO&start=10")
        # readAll stops where a page has to be loaded, and says where
        page.evaluate("JWList.readAll({source: 'indeed'})")
        assert page.evaluate("JWList.lastRun.nextUrl") == nxt
    finally:
        page.close()


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_ladders_cards_text_reads_as_a_record(tmp_path):
    js = tmp_path / "case.js"
    js.write_text(f"""const L = require({json.dumps(str(SCRIPT))});
const link = "https://www.theladders.com/job/staff-platform-engineer-initech-virtual-travel_90000001";
console.log(JSON.stringify([
  L.parseLadders("Staff Platform Engineer\\nInitech\\n•\\n$150K — $190K *\\nRemote\\nRemote\\nReposted 3 days ago\\nLead the team.", "90000001", link),
  L.parseLadders("Principal Engineer\\nUmbrella Corp\\n•\\nBoulder, CO (Boulder County)\\nHybrid\\n2 weeks ago", "90000003", ""),
  L.parseLadders("Senior Engineer\\nGlobex\\n•\\n$130K — $180K *\\nCanada\\nRemote in Canada\\n1 week ago", "90000006", ""),
  L.parseLadders("No Company", "90000005", ""),
  L.ladderLink("/job/x-y_123?utm_source=a#b"), L.ladderLink("https://www.example.com/job/x_1"), L.ladderLink("/jobs/search"),
]));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    first, hybrid, canada, empty, clean, other, search = json.loads(r.stdout)
    assert first == {"source": "ladders", "id": "90000001", "title": "Staff Platform Engineer", "company": "Initech",
                     "location": "Remote", "pay": "$150K — $190K", "posted": "3 days ago",
                     "url": "https://www.theladders.com/job/staff-platform-engineer-initech-virtual-travel_90000001"}
    assert hybrid["location"] == "Boulder, CO (Hybrid)" and hybrid["pay"] == "" and hybrid["posted"] == "2 weeks ago"
    assert canada["location"] == "Canada (Remote in Canada)" and canada["pay"] == "$130K — $180K"
    assert empty is None
    assert clean == "https://www.theladders.com/job/x-y_123" and other == "" and search == ""


def test_ladders_the_cards_are_read_once_each_and_not_the_pane_or_its_similar_jobs(browser):
    page = open_list(browser, "ladders_list.html")
    try:
        assert page.evaluate("JWList.sourceOf({})") == "linkedin"  # a file: no site's address; the caller says
        got = page.evaluate("JWList.readAll({source: 'ladders'})")
        assert [r["id"] for r in got] == ["90000001", "90000002", "90000003", "90000004"]
        assert got[0] == {"source": "ladders", "id": "90000001", "title": "Staff Platform Engineer",
                          "company": "Initech", "location": "Remote", "pay": "$150K — $190K", "posted": "3 days ago",
                          "url": "https://www.theladders.com/job/staff-platform-engineer-initech-virtual-travel_90000001"}
        assert got[1]["location"] == "United States (Remote in United States)" and got[1]["posted"] == "1 week ago"
        assert got[2]["location"] == "Boulder, CO (Hybrid)" and got[2]["pay"] == ""
        assert got[3] == {"source": "ladders", "id": "90000004", "title": "Data Analyst", "company": "Hooli",
                          "location": "Remote", "pay": "", "posted": "Just now",
                          "url": "https://www.theladders.com/job/data-analyst-hooli-remote_90000004"}
        assert page.evaluate("JWList.lastRun") == {"pages": 1, "jobs": 4, "nextUrl": None}
    finally:
        page.close()


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_mygreenhouse_cards_text_reads_as_a_record(tmp_path):
    js = tmp_path / "case.js"
    js.write_text(f"""const L = require({json.dumps(str(SCRIPT))});
console.log(JSON.stringify([
  L.parseMyGreenhouseJob("Senior Platform Engineer\\nInitech\\nRemote\\nBoulder, CO\\n+ 2 more\\n$150,000 - $190,000\\nPosted · 2 weeks ago\\nDismiss", "4100001", "initechinc", "Senior Platform Engineer"),
  L.parseMyGreenhouseJob("Security Engineer\\nGlobex Corporation\\nRemote\\nViewed · Just now", "4100002", "globex", ""),
  L.parseMyGreenhouseJob("Data Analyst\\nUmbrella Corp\\nCanada\\nPosted\\n·\\nYesterday", "4100003", "umbrellacorp", ""),
  L.parseMyGreenhouseJob("Only a title", "1", "x", ""),
  L.parseMyGreenhouseApplication("Staff Security Engineer\\nInitech\\nApplied · 1 day ago\\nChoose Dream Job", "9001", "Staff Security Engineer", true),
  L.parseMyGreenhouseApplication("Principal Engineer\\nHooli\\nNot selected\\n·\\n2 months ago\\nDream Job", "9003", "", false),
  L.mygreenhouseJobLink("/jobs/initechinc/4100001?from_recommendation=true"), L.mygreenhouseJobLink("https://my.greenhouse.io/jobs/globex/7"),
  L.mygreenhouseJobLink("https://example.com/jobs/globex/7"), L.mygreenhouseJobLink("/applications/9001"),
]));""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    first, viewed, split, empty, applied, dream, link, abs_link, other_host, not_job = json.loads(r.stdout)
    assert first == {"source": "mygreenhouse", "id": "4100001", "board": "initechinc", "title": "Senior Platform Engineer",
                     "company": "Initech", "location": "Remote; Boulder, CO", "pay": "$150,000 - $190,000",
                     "posted": "2 weeks ago", "url": "https://my.greenhouse.io/jobs/initechinc/4100001"}
    assert viewed["location"] == "Remote" and viewed["posted"] == ""  # "Viewed" is not when it was posted
    assert split["location"] == "Canada" and split["posted"] == "Yesterday"
    assert empty is None
    assert applied == {"source": "mygreenhouse", "kind": "application", "id": "9001", "title": "Staff Security Engineer",
                       "company": "Initech", "status": "Applied", "applied": "1 day ago", "active": True, "dream": False}
    assert dream["status"] == "Not selected" and dream["applied"] == "2 months ago" and dream["dream"] and not dream["active"]
    assert link == ["initechinc", "4100001"] and abs_link == ["globex", "7"] and other_host is None and not_job is None


QUICK = "pacing: {scrollMs: [120, 120], nextMs: [5, 5], settleMs: [5, 5], pollMs: 5}"


def test_mygreenhouse_the_recommended_jobs_are_read_by_their_links_and_next_swaps_the_page(browser):
    page = open_list(browser, "mygreenhouse_jobs.html")
    try:
        assert page.evaluate("JWList.sourceOf({source: 'mygreenhouse'})") == "mygreenhouse"
        got = page.evaluate("JWList.readAll({source: 'mygreenhouse', " + QUICK + "})")
        assert [(r["board"], r["id"]) for r in got] == [("initechinc", "4100001"), ("globex", "4100002"),
                                                         ("umbrellacorp", "4100003"), ("hooli", "4100004")]
        assert got[0]["title"] == "Senior Platform Engineer" and got[0]["location"] == "Remote; Boulder, CO"
        assert got[0]["pay"] == "$150,000 - $190,000" and got[0]["posted"] == "2 weeks ago"
        assert got[1]["company"] == "Globex Corporation" and got[1]["posted"] == ""
        assert got[3]["company"] == "Hooli" and got[3]["pay"] == "$150,000 - $190,000"
    finally:
        page.close()


def test_mygreenhouse_the_applications_load_as_the_list_scrolls_and_each_is_read_once(browser):
    page = open_list(browser, "mygreenhouse_applications.html")
    try:
        assert len(page.evaluate("JWList.readList(document, {source: 'mygreenhouse'})")) == 3  # before scrolling
        got = page.evaluate("JWList.readAll({source: 'mygreenhouse', " + QUICK + "})")
        assert [r["id"] for r in got] == ["9001", "9002", "9003", "9004", "9005"]
        assert all(r["kind"] == "application" and r["active"] for r in got)
        assert got[0] == {"source": "mygreenhouse", "kind": "application", "id": "9001", "title": "Staff Security Engineer",
                          "company": "Initech", "status": "Applied", "applied": "1 day ago", "active": True, "dream": False}
        assert got[1]["applied"] == "Last week" and got[2]["dream"] and got[3]["applied"] == "4 months ago"
    finally:
        page.close()
