"""Base pay filed for H-1B hires, from the DOL's LCA disclosure data. The workbook here is a tiny made-up one built in
the test, and nothing reaches the network."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

openpyxl = pytest.importorskip("openpyxl")

from jobwatch import cli, lca, report, sources  # noqa: E402
from jobwatch import web as ui  # noqa: E402
from jobwatch.models import Job  # noqa: E402

from .conftest import FakeWeb, set_posted_pay  # noqa: E402

HEAD = ["CASE_NUMBER", "CASE_STATUS", "FULL_TIME_POSITION", "EMPLOYER_NAME", "JOB_TITLE", "SOC_TITLE",
        "WORKSITE_CITY", "WORKSITE_STATE", "WAGE_RATE_OF_PAY_FROM", "WAGE_RATE_OF_PAY_TO", "WAGE_UNIT_OF_PAY",
        "PW_WAGE_LEVEL", "BEGIN_DATE", "EMPLOYER_POC_EMAIL"]
LINKS = ("""<a href="/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2025_Q3.xlsx">FY25 Q3</a>
<a href="/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2025_Q4.xlsx">FY25 Q4</a>
<a href="https://www.dol.gov//media/LCA_Disclosure_Data_FY2026_Q2.xlsx">FY26 Q2</a>
<a href="/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2024_Q4.xlsx">FY24 Q4</a>
<a href="/sites/dolgov/files/ETA/oflc/pdfs/FY26Q3/CW-1_Disclosure_Data_FY2026_Q3.xlsx">another program</a>""")
ROBOTS = f"{lca.SITE}/robots.txt"
FY26 = "https://www.dol.gov//media/LCA_Disclosure_Data_FY2026_Q2.xlsx"  # the page really links it with two slashes


def filing(n, employer, title, city, state, wage, unit="Year", status="Certified", full="Y", level="II",
           year=2026, high=None):
    return [f"I-200-{n:05d}", status, full, employer, title, "Software Developers", city, state, wage, high, unit,
            level, datetime(year, 3, 1), "someone@example.com"]


def acme(n, title, city, state, wage, **kw):
    return filing(n, "Acme Corp", title, city, state, wage, **kw)


ROWS = [
    acme(1, "Senior Software Engineer", "AUSTIN", "TX", 150_000),
    acme(2, "Senior Software Engineer", "Austin", "TX", 160_000),
    acme(3, "Senior Software Engineer", "Austin", "TX", 170_000, level="III", year=2025),
    acme(4, "Senior Software Engineer", "Austin", "TX", 80, unit="Hour"),
    acme(5, "Senior Software Engineer", "Dallas", "TX", 140_000),
    acme(6, "Senior Software Engineer", "Seattle", "WA", 200_000),
    acme(7, "Senior Software Engineer", "Austin", "TX", 999_000, status="Certified - Withdrawn"),
    acme(8, "Senior Software Engineer", "Austin", "TX", 999_000, full="N"),
    acme(9, "Accounts Clerk", "Austin", "TX", 45_000),
    acme(10, "Software Engineer", "Austin", "TX", 120_000), acme(11, "Software Engineer", "Austin", "TX", 125_000),
    acme(12, "Software Engineer", "Austin", "TX", 130_000),
    filing(13, "Initech, Inc.", "Data Analyst", "Denver", "CO", 90_000),
    filing(14, "Initech, Inc.", "Data Analyst", "Denver", "CO", 95_000),
    filing(15, "Globex Systems, Inc.", "Staff Software Engineer", "Reno", "NV", 15_000, unit="Month"),
    filing(16, "Globex Systems, Inc.", "Staff Software Engineer", "Reno", "NV", 3_500, unit="Week"),
    filing(17, "Globex Systems, Inc.", "Staff Software Engineer", "Reno", "NV", 7_000, unit="Bi-Weekly"),
]


def workbook(path: Path, rows=ROWS, head=HEAD) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(head)
    for r in rows:
        ws.append(r)
    wb.save(path)
    return path


def job(title="Senior Software Engineer", company="Acme", where=("Austin, TX",)):
    return Job(source="greenhouse", company=company.lower(), id="1", title=title, url="u", company_name=company,
               locations=list(where))


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(lca, "PAUSE", 0.0)


@pytest.fixture
def cache(tmp_path):
    """A cache made from the made-up workbook, through update() with the DOL's page and downloads faked."""
    src = workbook(tmp_path / "source.xlsx")
    return update_from(tmp_path / "lca.db", src)


def update_from(path, src, page=None, **kw):
    said = []
    fetched = []

    def fetch(url, dest):
        fetched.append(url)
        dest.write_bytes(src.read_bytes())
        return dest.stat().st_size

    fake = FakeWeb({ROBOTS: "User-agent: *\nAllow: /\n", lca.PAGE: LINKS if page is None else page})
    out = lca.update(path, say=said.append, get_text=fake, fetch=fetch, **kw)
    return path, out, said, fetched, fake


# -- which files, which wages

def test_the_newest_file_of_the_last_two_fiscal_years_is_found_on_the_page():
    assert lca.find_files(LINKS) == [
        (2026, 2, "https://www.dol.gov//media/LCA_Disclosure_Data_FY2026_Q2.xlsx"),
        (2025, 4, "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2025_Q4.xlsx")]
    assert lca.find_files("<p>nothing</p>") == []


def test_wages_become_yearly():
    assert lca.yearly(80, "Hour") == 166_400 and lca.yearly("3,500", "week") == 182_000
    assert lca.yearly(7000, "Bi-Weekly") == 182_000 and lca.yearly(15000, "Month") == 180_000
    assert lca.yearly(150_000, "Year") == 150_000
    assert lca.yearly(5, "Hour") is None and lca.yearly("n/a", "Year") is None and lca.yearly(100_000, "") is None


def test_a_job_outside_the_us_gets_no_estimate_from_us_filings():
    def job(*places, country=None):
        return Job(source="greenhouse", company="globex", id="1", title="Platform Engineer", url="https://example.com",
                   locations=list(places), country=country)
    assert lca.for_job(object(), job("Berlin, Germany")) is None  # the index isn't even read
    assert lca.abroad(job("Remote", country="Canada")) and lca.abroad(job("Remote - India"))
    for here in (job("Boulder, CO"), job("Remote - US"), job("Remote"), job("Toronto"),
                 job("London, UK", "Boulder, CO"), job("Remote - EMEA")):
        assert not lca.abroad(here), here.locations


def test_employer_names_match_the_boards_names():
    for filed, board in (("Initech Systems, Inc.", "Initech"), ("Umbrella, Inc.", "Umbrella"),
                         ("Hooli USA, Inc.", "Hooli"), ("ACME CORP", "Acme"), ("Globex Systems, Inc.", "globex")):
        assert lca.employer_key(filed) == lca.employer_key(board), (filed, board)
    assert lca.job_keys(job(company="Initech Systems")) == ["initech"]


# -- the cache

def test_update_keeps_certified_full_time_rows_only(cache):
    path, out, said, fetched, _ = cache
    # The page names FY2026 Q2 and FY2025 Q4; the same workbook is read for both, so each case is kept once.
    assert fetched == [FY26, "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2025_Q4.xlsx"]
    assert [(f["fy"], f["quarter"], f["rows"]) for f in out["files"]] == [(2026, 2, 15), (2025, 4, 0)]
    assert out["rows"] == 15 and out["bytes"] == path.stat().st_size
    assert any("filings kept" in s for s in said) and said[-1].startswith("Done: 15 filings")
    assert not list(path.parent.glob("lca-download*")) and not list(path.parent.glob("*.new"))
    index = lca.Index.open(path)
    assert index.info()["rows"] == 15 and index.info()["years"] == {2026: 15}
    stored = [tuple(r) for r in index.db.execute("SELECT * FROM filings WHERE case_no='I-200-00004'")]
    assert stored[0][2:5] == ("Acme Corp", "acme", "Senior Software Engineer") and stored[0][7] == 166_400
    assert "someone@example.com" not in json.dumps([tuple(r) for r in index.db.execute("SELECT * FROM filings")])
    index.close()


def test_robots_txt_is_obeyed(tmp_path):
    src = workbook(tmp_path / "source.xlsx")
    fake = FakeWeb({ROBOTS: "User-agent: *\nDisallow: /agencies/\n", lca.PAGE: LINKS})
    with pytest.raises(lca.LcaError, match="robots"):
        lca.update(tmp_path / "lca.db", say=lambda s: None, get_text=fake, fetch=lambda u, d: 0)
    assert fake.calls == [ROBOTS] and not (tmp_path / "lca.db").exists() and src.exists()


def test_a_page_without_files_or_a_changed_layout_is_said_plainly(tmp_path):
    with pytest.raises(lca.LcaError, match="links no LCA disclosure files"):
        update_from(tmp_path / "lca.db", workbook(tmp_path / "s.xlsx"), page="<p>moved</p>")
    bad = workbook(tmp_path / "bad.xlsx", rows=[], head=["CASE_NUMBER", "EMPLOYER_NAME"])
    with pytest.raises(lca.LcaError, match="no CASE_STATUS"):
        update_from(tmp_path / "lca.db", bad)


def test_a_failed_update_keeps_the_old_cache(cache, tmp_path):
    path, *_ = cache
    before = path.read_bytes()
    bad = workbook(tmp_path / "bad.xlsx", rows=[], head=["CASE_NUMBER"])
    with pytest.raises(lca.LcaError):
        update_from(path, bad)
    assert path.read_bytes() == before and not list(path.parent.glob("*.new"))


def test_the_cache_is_stale_after_30_days_only_once_it_exists(cache, tmp_path):
    path, *_ = cache
    now = datetime.now(UTC)
    assert not lca.stale(path, now) and lca.stale(path, now + timedelta(days=31))
    assert not lca.stale(tmp_path / "never.db")
    assert lca.Index.open(tmp_path / "never.db") is None


# -- the estimate

def test_a_title_in_the_jobs_city_comes_first(cache):
    path, *_ = cache
    index = lca.Index.open(path)
    est = lca.for_job(index, job())
    assert (est.where, est.count, est.median, est.p25, est.p75) == ("Austin, TX", 4, 163_200, 157_500, 167_300)
    assert est.levels == {"II": 3, "III": 1} and est.company == "Acme Corp"
    assert [(e["wage"], e["year"]) for e in est.examples] == [(166_400, 2026), (160_000, 2026), (150_000, 2026)]
    assert est.line() == "H-1B filings by Acme Corp: median $163K base (25th–75th $158K–$167K), 4 filings (Austin, TX)"
    assert est.market is False and est.to_dict()["note"] is None
    assert est.credit == "Data: U.S. DOL LCA disclosures" and "not total compensation" in est.label
    assert est.to_dict()["line"] == est.line() and "rows" not in est.to_dict()
    # the senior filings at other worksites stay out of an Austin estimate, and withdrawn or part-time ones everywhere
    assert max(r["wage"] for r in est.rows) == 170_000
    index.close()


def test_with_too_few_in_the_city_the_state_then_the_country_is_used(cache):
    index = lca.Index.open(cache[0])
    assert lca.for_job(index, job(where=("Houston, TX",))).where == "TX"
    assert lca.for_job(index, job(where=("Houston, TX",))).count == 5
    us = lca.for_job(index, job(where=("Remote - United States",)))
    assert (us.where, us.count, us.median) == (lca.US, 6, 163_200)
    assert lca.for_job(index, job(where=("Remote (United States)",))).count == 6
    index.close()


def test_with_a_home_state_only_its_filings_count(cache):
    """A remote job listed in Seattle is worked from the home state: its filings, never Washington's or the
    whole country's. The employer's there first, else every employer's there for the same work (its market)."""
    index = lca.Index.open(cache[0])
    remote = lca.for_job(index, job(where=("Seattle, WA (Remote)",)), home_state="TX")
    assert (remote.where, remote.count) == ("TX", 5)
    assert lca.for_job(index, job(where=("Austin, TX",)), home_state="TX").where == "Austin, TX"
    # Umbrella filed nothing: Texas's market for a senior software engineer, Acme's filings there
    market = lca.for_job(index, job(company="Umbrella", where=("Remote - United States",)), home_state="TX")
    assert (market.where, market.count) == ("TX, all employers", 5)
    # said plainly, in the line every plain-text and Details view shows: none are this employer's
    assert market.market and market.line().startswith("H-1B filings, all employers (none by this employer): median $")
    assert market.line().endswith("5 filings (TX)")
    assert market.to_dict()["market"] is True and market.to_dict()["note"] == lca.MARKET_NOTE
    assert report.lca_lines(market)[1] == f"  {lca.MARKET_NOTE}"  # the plain-text report says it too
    assert lca.MARKET_NOTE not in "\n".join(report.lca_lines(lca.for_job(index, job(where=("Austin, TX",)), "TX")))
    # one filing in Washington, two in Colorado: no falling back to the whole US
    assert lca.for_job(index, job(where=("Seattle, WA (Remote)",)), home_state="WA") is None
    assert lca.for_job(index, job(title="Data Analyst", where=("Remote",)), home_state="CO") is None
    index.close()


def test_a_trading_name_is_the_employers_own_filings_not_its_market(tmp_path):
    assert lca.employer_key("Hooli Holdings, LLC d/b/a Hooli") == lca.employer_key("Hooli") == "hooli"
    assert lca.employer_key("Hooli Holdings DBA Hooli") == "hooli"
    assert lca.employer_key("Hooli DBA") == "hooli dba"
    rows = [filing(n, "Hooli Holdings, LLC d/b/a Hooli", "Senior Software Engineer", "Reno", "NV", 150_000)
            for n in range(3)]
    path = tmp_path / "lca.db"
    update_from(path, workbook(tmp_path / "s.xlsx", rows=rows))
    remote = job(company="Hooli", where=("Remote - United States",))
    index = lca.Index.open(path)
    assert index.employer_rows(["hooli"]) and lca.for_job(index, remote, home_state="NV").where == "NV"
    index.close()
    # a cache built before trading names were read keeps the old key: still this employer's, found by its name
    db = sqlite3.connect(path)
    db.execute("UPDATE filings SET ekey = 'hooli holdings d b a hooli'")
    db.commit()
    db.close()
    index = lca.Index.open(path)
    assert not index.employer_rows(["hooli"])
    assert lca.for_job(index, remote, home_state="NV").where == "NV"
    index.close()


def test_a_market_estimate_names_how_many_employers_filed(cache):
    index = lca.Index.open(cache[0])
    two = lca.Index.estimate(index, [], "Senior Software Engineer", states=["TX"], anywhere=False, market=True)
    assert two.why[0].startswith("5 certified full-time LCA filings by Acme")
    index.close()


def test_seniority_and_the_kind_of_work_have_to_match(cache):
    index = lca.Index.open(cache[0])
    plain = lca.for_job(index, job(title="Software Engineer, Payments"))
    assert (plain.count, plain.median) == (3, 125_000)  # not the senior filings
    assert lca.for_job(index, job(title="Principal Software Engineer")) is None
    assert lca.for_job(index, job(title="Account Executive")) is None
    assert lca.for_job(index, job(title="Senior Software Engineer", company="Hooli")) is None
    staff = lca.for_job(index, job(title="Staff Software Engineer", company="Globex", where=("Remote",)))
    assert (staff.where, staff.count, staff.median) == (lca.US, 3, 182_000)  # month, week and bi-week, as years
    index.close()


def test_title_readings_drop_the_team_ids_and_filler():
    sw = frozenset({"software", "engineer"})
    team = frozenset({"software", "engineer", "platform"})
    assert lca.title_words("Senior Software Engineer, Platform") == [sw, team]
    assert lca.title_words("Software Engineer Hybrid 48213") == [sw]
    # the role can come after the team: "Fraud Analytics, Sr Staff Engineer"
    after = lca.title_words("Fraud Analytics, Sr Staff Engineer")
    assert after[-1] == frozenset({"fraud", "analytic", "engineer"})  # a plural read as its singular
    assert lca.title_words("SDE III") == [frozenset({"software", "engineer"})]
    assert lca.same_work([sw], [frozenset({"software", "development", "engineer"})])
    assert not lca.same_work([sw], [frozenset({"software", "quality", "assurance", "engineer", "lead"})])


def test_a_specialty_word_survives_and_a_bare_role_title_does_not_win(tmp_path):
    sw, sec = frozenset({"software", "engineer"}), frozenset({"security", "system", "engineer"})
    assert not lca.same_work([sec], lca.title_words("Systems Engineer"))  # "Security" can't be dropped
    assert not lca.same_work([frozenset({"security", "engineer"})], lca.title_words("Engineer II"))
    assert not lca.same_work([sw], lca.title_words("Engineer II"))
    assert not lca.same_work([sw], lca.title_words("Machine Learning Software Engineer"))
    assert lca.same_work([frozenset({"security", "engineer"})], lca.title_words("Network Security Engineer"))
    assert lca.same_work([frozenset({"engineer"})], lca.title_words("Engineer II"))
    rows = [filing(i, "Umbrella Corp", t, "Boulder", "CO", w + i % 3 * 1_000)
            for i, (t, w) in enumerate(3 * [("Systems Engineer", 100_000), ("Engineer II", 120_000),
                                            ("Network Security Engineer", 140_000)])]
    rows += [filing(50 + i, "Globex Corp", t, "Boulder", "CO", 110_000)
             for i, t in enumerate(3 * ["Systems Engineer", "Engineer II"])]
    index = lca.Index.open(update_from(tmp_path / "lca.db", workbook(tmp_path / "u.xlsx", rows))[0])
    where = ("Boulder, CO",)
    systems = lca.for_job(index, job("Security Systems Engineer", "Umbrella", where))
    assert systems.title == "Network Security Engineer"  # a security title, never the plain "Systems Engineer"
    assert lca.for_job(index, job("Security Systems Engineer", "Globex", where)) is None  # only the plain titles
    assert lca.for_job(index, job("Systems Engineer", "Umbrella", where)).median == 100_000
    incident = lca.for_job(index, job("Security Engineer, Incident Response", "Umbrella", where))
    assert (incident.title, incident.count, incident.median) == ("Network Security Engineer", 3, 142_000)
    index.close()


def test_fewer_than_three_filings_is_no_estimate(cache):
    index = lca.Index.open(cache[0])
    assert lca.for_job(index, job(title="Data Analyst", company="Initech")) is None
    assert index.estimate(["initech"], "Data Analyst") is None
    assert lca.for_job(None, job()) is None
    assert index.titles(["acme"])[0] == {"title": "senior software engineer", "count": 6, "median": 163_200}
    index.close()


# -- which filings, which file, which links

FY25 = "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Disclosure_Data_FY2025_Q4.xlsx"


def two_files(tmp_path):
    """A cache made from two different files: Acme's first two Austin filings in FY2026 Q2, the third in FY2025 Q4."""
    by_url = {FY26: workbook(tmp_path / "fy26.xlsx", rows=ROWS[:2]),
              FY25: workbook(tmp_path / "fy25.xlsx", rows=ROWS[2:3])}

    def fetch(url, dest):
        dest.write_bytes(by_url[url].read_bytes())
        return dest.stat().st_size
    fake = FakeWeb({ROBOTS: "User-agent: *\nAllow: /\n", lca.PAGE: LINKS})
    path = tmp_path / "lca.db"
    lca.update(path, say=lambda s: None, get_text=fake, fetch=fetch)
    return path


def test_each_filing_keeps_the_file_it_came_from_and_the_estimate_links_that_file(tmp_path):
    path = two_files(tmp_path)
    index = lca.Index.open(path)
    assert index.files() == {(2026, 2): FY26, (2025, 4): FY25}
    est = lca.for_job(index, job())
    assert est.count == 3 and est.url == FY26  # the newest file the filings are in
    assert [(f["label"], f["url"]) for f in est.files] == [("FY2026 Q2", FY26), ("FY2025 Q4", FY25)]
    assert [(e["case"], e["file"]) for e in est.examples] == [
        ("I-200-00002", "FY2026 Q2"), ("I-200-00001", "FY2026 Q2"), ("I-200-00003", "FY2025 Q4")]
    assert est.examples[0]["case_url"] == "https://h1bdata.info/details.php?id=I-200-00002"
    assert (est.examples[0]["employer"], est.examples[0]["level"]) == ("Acme Corp", "II")
    assert est.search_url == ("https://h1bdata.info/index.php?em=Acme+Corp&job=Senior+Software+Engineer"
                              "&city=&year=All+Years")
    d = est.to_dict()
    assert d["url"] == FY26 and d["files"][1]["label"] == "FY2025 Q4" and d["search_url"] == est.search_url
    assert "Examples: Senior Software Engineer, Austin TX, $160,000 (2026), level II, case I-200-00002 in FY2026 Q2" \
        in est.why[-1]
    index.close()


def test_an_estimate_in_one_file_names_only_that_file(cache):
    index = lca.Index.open(cache[0])
    est = lca.for_job(index, job())
    assert [f["label"] for f in est.files] == ["FY2026 Q2"] and est.url == FY26
    index.close()


def forget_files(path, built=None):
    """Make `path` a cache from before the files were kept: no quarter per filing and no file addresses; `built`
    (an ISO time) is when it says it was made."""
    db = sqlite3.connect(path)
    db.execute("ALTER TABLE filings DROP COLUMN q")
    db.execute("DELETE FROM meta WHERE k='files'")
    if built:
        db.execute("UPDATE meta SET v=? WHERE k='updated'", (built,))
    db.commit()
    db.close()


def test_a_cache_from_before_files_were_kept_has_no_file_and_never_links_the_dols_page(cache):
    path, *_ = cache
    forget_files(path)
    index = lca.Index.open(path)
    assert index.files() == {}
    est = lca.for_job(index, job())
    assert est.url is None and est.files == [] and est.count == 4  # still an estimate, just no file to open
    assert [e["file"] for e in est.examples] == [None] * 3 and est.examples[0]["case"]
    assert est.search_url and "Examples: " in est.why[-1] and " in FY" not in est.why[-1]
    assert lca.PAGE not in json.dumps(est.to_dict()) and lca.PAGE not in "\n".join(report.lca_lines(est))
    last = report.lca_lines(est)[-1]  # the credit, then h1bdata.info as a third-party site: no DOL file to download
    assert last == f"  {lca.CREDIT}; browse the filings on h1bdata.info, a third-party site that republishes it " \
                   f"(not the DOL): {est.search_url}"
    assert est.downloads() == []
    assert index.info()["unlinked"] == 15
    index.close()


# -- `lca update --links`: the files of a cache from before they were kept, from one read of the DOL's page

def link(path, page=None, **kw):
    fake = FakeWeb({ROBOTS: "User-agent: *\nAllow: /\n", lca.PAGE: LINKS if page is None else page})
    said = []
    out = lca.link_files(path, say=said.append, get_text=fake, pause=0, **kw)
    return out, said, fake


def test_links_are_filled_in_from_one_read_of_the_page_and_nothing_is_downloaded(cache):
    path, *_ = cache
    forget_files(path)
    out, said, fake = link(path)
    assert fake.calls == [ROBOTS, lca.PAGE]  # robots.txt, then the one page; no file was asked for
    assert out == {"fetched": 1, "unlinked": [], "linked": [{"fy": 2026, "quarter": 2, "url": FY26, "rows": 15}]}
    assert any("FY2026 Q2: 15 filings linked" in s for s in said)
    index = lca.Index.open(path)
    assert index.files() == {(2026, 2): FY26} and index.info()["unlinked"] == 0 and index.info()["rows"] == 15
    est = lca.for_job(index, job())
    assert est.url == FY26 and [f["label"] for f in est.files] == ["FY2026 Q2"]
    assert est.examples[0]["file"] == "FY2026 Q2" and est.search_url
    index.close()
    again, _, quiet = link(path)  # nothing left to fill in: not even the robots.txt is asked for
    assert again == {"fetched": 0, "linked": [], "unlinked": []} and quiet.calls == []


def test_a_cache_with_files_already_known_is_left_alone(cache):
    path, *_ = cache
    before = path.read_bytes()
    out, _, fake = link(path)
    assert out["fetched"] == 0 and fake.calls == [] and path.read_bytes() == before


def test_a_year_the_page_no_longer_lists_stays_unlinked_and_is_said(cache):
    path, *_ = cache
    forget_files(path)
    out, said, _ = link(path, page=LINKS.replace("FY2026_Q2", "FY2027_Q1"))
    assert out["linked"] == [] and out["unlinked"][0]["fy"] == 2026 and out["unlinked"][0]["rows"] == 15
    assert "page lists no FY2026 file" in out["unlinked"][0]["why"] and any("left unlinked" in s for s in said)
    index = lca.Index.open(path)
    assert index.files() == {} and lca.for_job(index, job()).url is None
    index.close()


def test_a_newer_file_than_the_cache_could_have_read_is_not_matched_to_it(cache):
    """The cache says it was made in January 2026; the page's FY2026 file is for the quarter that ends in March, which
    did not exist then: it can't be the file those filings were read from, so they stay unlinked."""
    path, *_ = cache
    forget_files(path, built="2026-01-15T00:00:00+00:00")
    out, _, _ = link(path)
    assert out["linked"] == [] and "ended after this cache was made" in out["unlinked"][0]["why"]
    index = lca.Index.open(path)
    assert lca.for_job(index, job()).files == []
    index.close()
    assert lca.quarter_ends(2026, 1).date().isoformat() == "2025-12-31"
    ends = [lca.quarter_ends(2026, q).date().isoformat() for q in (2, 3, 4)]
    assert ends == ["2026-03-31", "2026-06-30", "2026-09-30"]


def test_robots_txt_is_obeyed_when_linking_and_a_missing_cache_is_said(cache, tmp_path):
    path, *_ = cache
    forget_files(path)
    fake = FakeWeb({ROBOTS: "User-agent: *\nDisallow: /agencies/\n", lca.PAGE: LINKS})
    with pytest.raises(lca.LcaError, match="robots"):
        lca.link_files(path, say=lambda s: None, get_text=fake, pause=0)
    assert fake.calls == [ROBOTS] and lca.Index.open(path).files() == {}
    with pytest.raises(lca.LcaError, match="lca update"):
        lca.link_files(tmp_path / "never.db", say=lambda s: None, get_text=fake, pause=0)


def test_the_cli_links_a_cache_with_one_page_read_and_says_what_it_filled(web, watchlist, tmp_path, capsys,
                                                                         monkeypatch):
    cli.main(["-c", str(watchlist), "fetch"])
    path, *_ = _cache_next_to_state(watchlist, tmp_path)
    forget_files(path)
    fake = FakeWeb({ROBOTS: "User-agent: *\nAllow: /\n", lca.PAGE: LINKS})
    monkeypatch.setattr(sources, "get_text", fake)
    capsys.readouterr()
    cli.main(["-c", str(watchlist), "lca"])
    assert "15 filings have no file address kept" in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "lca", "update", "--links"])
    out = capsys.readouterr().out
    assert "FY2026 Q2: 15 filings linked" in out and fake.calls == [ROBOTS, lca.PAGE]
    cli.main(["-c", str(watchlist), "lca"])
    assert "no file address kept" not in capsys.readouterr().out
    with pytest.raises(SystemExit, match="--links goes with update"):
        cli.main(["-c", str(watchlist), "lca", "acme", "--links"])


def test_other_employers_filings_get_the_titles_search_never_an_employers(cache):
    index = lca.Index.open(cache[0])
    # a remote posting names no city: the title's search over every state (h1bdata.info has no state field)
    market = lca.for_job(index, job(company="Umbrella", where=("Remote - United States",)), home_state="TX")
    assert market.where.endswith(lca.MARKET) and market.url == FY26 and market.search_city == ""
    assert market.search_url == "https://h1bdata.info/index.php?em=&job=Senior+Software+Engineer&city=&year=All+Years"
    assert market.downloads()[0]["url"] == FY26 and market.downloads()[0]["label"] == "FY2026 Q2"
    # a posting in a city of the home state: the search is limited to that city, by name alone
    here = lca.for_job(index, job(company="Umbrella", where=("Austin, TX",)), home_state="TX")
    assert here.where.endswith(lca.MARKET) and here.search_city == "Austin"
    assert here.search_url == ("https://h1bdata.info/index.php?em=&job=Senior+Software+Engineer&city=Austin"
                               "&year=All+Years")
    index.close()
    forget_files(cache[0])  # with no file known the search is the same
    index = lca.Index.open(cache[0])
    bare = lca.for_job(index, job(company="Umbrella", where=("Remote - United States",)), home_state="TX")
    assert bare.where.endswith(lca.MARKET) and bare.url is None and bare.files == [] and bare.downloads() == []
    assert bare.search_url == market.search_url
    index.close()


def test_third_party_links_are_encoded_and_only_built_from_what_is_known():
    assert lca.search_url("Initech, Inc.", "Sr. Engineer & Analyst/ML #2") == (
        "https://h1bdata.info/index.php?em=Initech%2C+Inc.&job=Sr.+Engineer+%26+Analyst%2FML+%232&city=&year=All+Years")
    assert lca.search_url("  Globex   Corp ", " Data  Analyst ").startswith(
        "https://h1bdata.info/index.php?em=Globex+Corp&job=Data+Analyst&")
    assert lca.search_url("", "Data Analyst") is None and lca.search_url("Globex", None) is None
    # every employer's filings for a title: the site's city field takes the city's name alone ("Boulder, CO" finds none)
    assert lca.title_search_url("  Data   Analyst ", "Boulder, CO") == (
        "https://h1bdata.info/index.php?em=&job=Data+Analyst&city=Boulder&year=All+Years")
    assert lca.title_search_url("Data Analyst") == "https://h1bdata.info/index.php?em=&job=Data+Analyst&city=&year=All+Years"
    assert lca.title_search_url("", "Boulder") is None and lca.title_search_url(None) is None
    assert lca.case_url("I-200-26044-639140") == "https://h1bdata.info/details.php?id=I-200-26044-639140"
    assert lca.case_url(" I-200-26044-639140 ") == "https://h1bdata.info/details.php?id=I-200-26044-639140"
    for bad in ("", None, "not a case", "I-200-26044-639140/../x", "javascript:alert(1)", "I-200-1&x=2"):
        assert lca.case_url(bad) is None, bad
    assert lca.file_label(2026, 4) == "FY2026 Q4"


# -- where it shows

def _cache_next_to_state(watchlist, tmp_path):
    src = workbook(tmp_path / "source.xlsx")
    return update_from(tmp_path / "lca.db", src)


def test_lookups_without_a_cache_say_how_to_make_one(web, watchlist, capsys):
    cli.main(["-c", str(watchlist), "fetch"])
    set_posted_pay(watchlist, "101")  # the H-1B estimate is only for a job with no posted pay
    capsys.readouterr()
    with pytest.raises(SystemExit, match="jobwatch lca update"):
        cli.main(["-c", str(watchlist), "lca", "acme"])
    cli.main(["-c", str(watchlist), "show", "101"])
    out = capsys.readouterr().out
    assert "H-1B filings: median" not in out
    assert "LCA off (no H-1B filings cache yet; run jobwatch lca update)" in " ".join(out.split())


def test_lca_shows_wherever_expected_pay_does(web, watchlist, tmp_path, capsys, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    cli.main(["-c", str(watchlist), "fetch"])
    set_posted_pay(watchlist, "101")  # the H-1B estimate is only for a job with no posted pay
    _cache_next_to_state(watchlist, tmp_path)
    store_path = tmp_path / "lca.db"
    assert store_path.is_file()
    capsys.readouterr()

    cli.main(["-c", str(watchlist), "show", "101"])
    out = capsys.readouterr().out
    assert "H-1B filings by Acme" in out and ": median $" in out and "Data: U.S. DOL LCA disclosures" in out
    assert "not total compensation" in out
    cli.main(["-c", str(watchlist), "lca", "acme", "senior", "software", "engineer"])
    out = capsys.readouterr().out
    assert "6 filings (US-wide)" in out and "Senior Software Engineer, Austin TX: $170,000 (level III) 2025" in out
    cli.main(["-c", str(watchlist), "lca", "acme"])
    assert "senior software engineer" in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "lca"])
    assert "15 certified full-time filings" in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "lca", "jobs"])
    out = capsys.readouterr().out
    assert "Acme" in out and "`greenhouse:acme:101`" in out and " open jobs have H-1B filings" in out

    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    got = mcp.get_job("101")
    assert got["lca_pay"]["count"] == 4 and got["lca_pay"]["credit"] == lca.CREDIT and "expected_pay" not in got
    from jobwatch.config import load
    from jobwatch.store import Store
    store = Store(load(watchlist).state)
    store.set_status(["greenhouse:acme:101"], "queued")
    store.close()
    assert mcp.list_queued_jobs()[0]["lca_pay"]["median"] == got["lca_pay"]["median"]
    cli.main(["-c", str(watchlist), "queue"])
    assert "H-1B filings by Acme" in capsys.readouterr().out
    assert report.lca_lines(None) == []


def test_the_page_gets_lca_pay_with_or_without_levels(web, watchlist, tmp_path, monkeypatch):
    cli.main(["-c", str(watchlist), "fetch"])
    set_posted_pay(watchlist, "101")  # the H-1B estimate is only for a job with no posted pay
    _cache_next_to_state(watchlist, tmp_path)
    app = ui.App(watchlist)
    job_ = app.get_job({"key": ["101"]})
    assert job_["lca_pay"]["count"] == 4 and "expected_pay" not in job_  # pay.levels is off
    today = {j["key"]: j for j in app.get_digest({})["jobs"]}
    assert today["greenhouse:acme:101"]["lca_pay"]["where"] == "Austin, TX"
    assert "lca_pay" not in today["lever:globex:aaaa-1111"]  # filed by no one the cache knows
    # with Levels.fyi refusing (or off), the H-1B estimate is all there is, and it's still there
    watchlist.write_text(watchlist.read_text() + "pay: {levels: true}\n")
    monkeypatch.setattr(sources, "get_text", FakeWeb({}))
    both = ui.App(watchlist).post_pay({"keys": ["greenhouse:acme:101"]})
    assert both["enabled"] and both["pay"]["greenhouse:acme:101"] is not None


def _lists(watchlist, today=False):
    """What each list gives per job, as the page reads it: the Queue and Company payloads (and Today's, while the
    job is not queued yet)."""
    app = ui.App(watchlist)
    out = {"Today": {j["key"]: j for j in app.get_digest({})["jobs"]}} if today else {}
    out["Queue"] = {j["key"]: j for j in app.get_queue({})}
    out["Company"] = {j["key"]: j for j in app.get_company({"q": ["acme"]})["jobs"]}
    return out


def _queue(watchlist, key):
    from jobwatch.config import load
    from jobwatch.store import Store
    store = Store(load(watchlist).state)
    store.set_status([key], "queued")
    store.close()


def _sources(job_):
    return [s["key"] for s in job_["pay_sources"]]


def test_a_job_with_posted_pay_gets_no_lca_estimate_anywhere(web, watchlist, tmp_path, monkeypatch):
    """LCA is only an estimate: Acme's job lists its pay, so the cache has an estimate for it that nothing shows
    (no lca_pay, no LCA source) in Today, the Queue, the Company page, the job's details or MCP; a one-sided
    posted figure hides it too; with the posted pay gone it is back everywhere."""
    mcp = pytest.importorskip("jobwatch.mcp_server")
    cli.main(["-c", str(watchlist), "fetch"])
    _cache_next_to_state(watchlist, tmp_path)
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    key = "greenhouse:acme:101"
    today = _lists(watchlist, today=True)  # Today first: queueing the job takes it off that list
    _queue(watchlist, key)
    for name, jobs in {**today, **_lists(watchlist)}.items():
        assert "lca_pay" not in jobs[key], name
        assert _sources(jobs[key]) == ["posted", "recruiter", "ask"], name
    got = mcp.get_job("101")
    assert "lca_pay" not in got and "lca" not in got["pay_sources"]
    assert "lca_pay" not in mcp.list_queued_jobs()[0]
    assert "lca_pay" not in ui.App(watchlist).get_job({"key": [key]})
    # one-sided posted pay (a single figure) is still posted pay
    set_posted_pay(watchlist, "101", 300_000)
    assert "lca_pay" not in ui.App(watchlist).get_job({"key": [key]})
    assert "lca" not in mcp.get_job("101")["pay_sources"]
    # the posting's pay goes away: the estimate is back, on every list
    set_posted_pay(watchlist, "101")
    for name, jobs in _lists(watchlist).items():
        assert jobs[key]["lca_pay"]["count"] == 4, name
        assert _sources(jobs[key]) == ["posted", "levels", "lca", "recruiter", "glassdoor", "ask"], name
        assert next(s for s in jobs[key]["pay_sources"] if s["key"] == "lca")["value"], name
    assert mcp.get_job("101")["lca_pay"]["count"] == 4
    assert mcp.list_queued_jobs()[0]["lca_pay"]["count"] == 4


def test_the_estimate_is_still_computed_for_a_posted_job_by_the_lca_command(web, watchlist, tmp_path, capsys):
    cli.main(["-c", str(watchlist), "fetch"])
    _cache_next_to_state(watchlist, tmp_path)
    capsys.readouterr()
    cli.main(["-c", str(watchlist), "lca", "jobs"])  # `jobwatch lca` works over every job, posted pay or not
    assert "`greenhouse:acme:101`" in capsys.readouterr().out
    index = lca.Index.open(tmp_path / "lca.db")
    from jobwatch.config import load
    from jobwatch.store import Store
    store = Store(load(watchlist).state)
    posted, _ = store.find("101")
    store.close()
    assert posted.pay() and lca.for_job(index, posted).count == 4
    assert lca.for_job(index, posted, unposted_only=True) is None
    index.close()


# -- the schedule

def test_the_schedule_refreshes_an_old_cache_once_a_day_at_most(cache, watchlist, monkeypatch, tmp_path):
    app = ui.App(watchlist, background=False)
    refresher = ui.Refresher(app)
    calls = []
    monkeypatch.setattr(lca, "update", lambda path, say=print, **kw: calls.append(path) or {"rows": 7})
    now = datetime.now(UTC)
    assert not refresher.refresh_lca(now) and calls == []  # fresh
    assert refresher.refresh_lca(now + timedelta(days=31)) and calls == [tmp_path / "lca.db"]
    assert not refresher.refresh_lca(now + timedelta(days=31, hours=2))  # not again within a day
    monkeypatch.setattr(sources, "get_text", FakeWeb({}))


def test_without_a_cache_the_schedule_downloads_nothing(watchlist, monkeypatch):
    refresher = ui.Refresher(ui.App(watchlist, background=False))
    monkeypatch.setattr(lca, "update", lambda *a, **k: pytest.fail("downloaded without being asked"))
    assert not refresher.refresh_lca(datetime.now(UTC) + timedelta(days=90))
