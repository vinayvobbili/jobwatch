"""Workday and Eightfold: boards too big to list whole, so they're searched and read in full only when needed."""

import pytest

from jobwatch import config, report, sources, text
from jobwatch.filters import Filters, rejection, search_terms, title_ok
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.watch import fetch_all

from .conftest import FakeWeb

WD = "https://initech.wd5.myworkdayjobs.com/wday/cxs/initech/External"


def wd_posting(n, title, where="2 Locations", posted="Posted Today"):
    return {"title": title, "externalPath": f"/job/{where.replace(' ', '-')}/{title.replace(' ', '-')}_R{n}",
            "locationsText": where, "postedOn": posted, "bulletFields": [f"R{n}"]}


# 25 engineer postings (two pages of 20), one architect; the search answers by term and offset.
ENGINEERS = [wd_posting(100 + n, f"Staff Security Engineer {n}") for n in range(24)] + \
    [wd_posting(200, "Pharmacy Engineer Intern")]
ARCHITECTS = [wd_posting(300, "Principal Architect", "TX - Work from home", "Posted 30+ Days Ago")]


def wd_search(body):
    hits = {"engineer": ENGINEERS, "architect": ARCHITECTS}.get(body["searchText"], ENGINEERS + ARCHITECTS)
    page = hits[body["offset"]:body["offset"] + body["limit"]]
    return {"total": len(hits) if body["offset"] == 0 else 0, "jobPostings": page}  # Workday counts once


def wd_detail(p):
    return {"jobPostingInfo": {
        "title": p["title"], "location": "Work At Home-Texas", "additionalLocations": ["MN - Minneapolis"],
        "remoteType": "Remote", "startDate": "2026-09-01",
        "externalUrl": "https://initech.wd5.myworkdayjobs.com/External" + p["externalPath"],
        "jobDescription": "<p>Detection engineering in <b>Python</b>.</p><p>Pay range: $180,000 - $250,000</p>"}}


def workday_web():
    responses = {f"{WD}/jobs": wd_search}
    for p in ENGINEERS + ARCHITECTS:
        responses[WD + p["externalPath"]] = wd_detail(p)
    return FakeWeb(responses)


def test_workday_searches_titles_and_reads_only_wanted_postings():
    web = workday_web()
    f = Filters(titles=["engineer", "architect"], exclude_titles=["intern"])
    jobs = sources.fetch("workday", "initech.wd5/External", web, search=search_terms(f),
                         wanted=lambda t: title_ok(t, f))
    by_id = {j.id: j for j in jobs}
    assert len(jobs) == 26 and set(by_id) == {f"R{100 + n}" for n in range(24)} | {"R200", "R300"}
    staff = by_id["R100"]
    assert staff.key == "workday:initech.wd5/External:R100" and staff.remote is True
    assert staff.locations == ["Work At Home-Texas", "MN - Minneapolis"]
    assert (staff.salary_min, staff.salary_max) == (180_000, 250_000) and "Python" in staff.description
    assert staff.posted.date().isoformat() == "2026-09-01"
    assert staff.url.startswith("https://initech.wd5.myworkdayjobs.com/External/job/")
    # The intern is listed from the search alone; its posting isn't read.
    intern = by_id["R200"]
    assert intern.description == "" and not any(c.endswith("_R200") for c in web.calls)
    assert by_id["R300"].age_days() is not None  # read: the detail's start date
    detail_calls = [c for c in web.calls if "/job/" in c]
    assert len(detail_calls) == 25


def test_workday_known_postings_are_not_read_again():
    web = workday_web()
    wanted = lambda t: True  # noqa: E731
    first = sources.fetch("workday", "initech.wd5/External", web, search=["architect"], wanted=wanted)
    web.calls.clear()
    again = sources.fetch("workday", "initech.wd5/External", web, search=["architect"], wanted=wanted,
                          known={j.key: j for j in first})
    assert again[0].description == first[0].description and web.calls == [f"{WD}/jobs"]


@pytest.mark.parametrize("kind, remote", [
    ("Remote", True), ("Remote/Virtual", True), ("Fully Remote", True), ("Virtual", True), ("100% Remote", True),
    ("Hybrid", None), ("Hybrid/Remote", None), ("Non-Remote", None), ("Remote Eligible", None), ("Onsite", None),
    ("", None), (None, None)])
def test_workday_remote_types(kind, remote):
    assert sources._workday_remote(kind) is remote


def office_posting(country="United States of America", kind="Remote/Virtual", title="Widget Engineer (Remote)"):
    """A posting placed at an office whose name says no country: the country is a field of its own."""
    info = {"title": title, "location": "HEADQUARTERS, BOULDER - 4200", "remoteType": kind,
            "startDate": "2026-09-01", "jobDescription": "<p>Build widgets.</p>"}
    if country:
        info["country"] = {"descriptor": country}
    return {"jobPostingInfo": info}


def read_office_posting(**kw):
    listed = wd_posting(900, kw.get("title", "Widget Engineer (Remote)"), "HEADQUARTERS, BOULDER - 4200")
    web = FakeWeb({f"{WD}/jobs": {"total": 1, "jobPostings": [listed]},
                   WD + listed["externalPath"]: office_posting(**kw)})
    return sources.fetch("workday", "initech.wd5/External", web)[0]


@pytest.mark.parametrize("kw", [{}, {"kind": ""}, {"title": "Widget Engineer"}])
def test_a_remote_workday_posting_at_an_office_is_remote_in_its_country(kw):
    j = read_office_posting(**kw)
    assert j.country == "United States of America"
    assert rejection(j, Filters(locations=["remote", "Denver"])) is None


@pytest.mark.parametrize("kw", [{"country": "Canada"}, {"country": ""}, {"kind": "Onsite", "title": "Widget Engineer"}])
def test_a_workday_office_posting_abroad_unplaced_or_on_site_is_not_remote_in_the_us(kw):
    assert rejection(read_office_posting(**kw), Filters(locations=["remote", "Denver"])) == ("place", "location")


def test_a_workday_country_is_kept_with_the_job_and_only_there():
    j = read_office_posting()
    assert Job.from_dict(j.to_dict()).country == "United States of America"
    plain = Job(source="lever", company="globex", id="1", title="Engineer", url="")
    assert "country" not in plain.to_dict() and Job.from_dict(plain.to_dict()).country is None


def stored_wd(n, title, **kw):
    return Job(source="workday", company="initech.wd5/External", id=f"R{n}", title=title, url="",
               description="old text", **kw)


def test_workday_rereads_stored_postings_kept_without_their_country(monkeypatch):
    monkeypatch.setattr(sources, "WORKDAY_BACKFILL", 2)
    titles = {n: f"Engineer {n}" for n in range(1, 7)}
    listed = [wd_posting(n, t) for n, t in titles.items()]
    web = FakeWeb({f"{WD}/jobs": {"total": 6, "jobPostings": listed},
                   **{WD + p["externalPath"]: wd_detail(p) for p in listed[1:]}})  # the first can't be read now
    web.responses[WD + listed[0]["externalPath"]] = {}  # and answers with nothing in it
    stored = [stored_wd(1, titles[1]), stored_wd(2, titles[2]), stored_wd(3, titles[3]),
              stored_wd(4, titles[4], country=""), stored_wd(5, titles[5], country="Canada"), stored_wd(6, titles[6])]
    known = {j.key: j for j in stored}
    jobs = {j.id: j for j in sources.fetch("workday", "initech.wd5/External", web, known=known,
                                           wanted=lambda t: t != titles[6])}
    assert len([c for c in web.calls if "/job/" in c]) == 2  # the cap: 1 and 2; 3 waits for the next run
    assert jobs["R1"] is known["workday:initech.wd5/External:R1"]  # an empty answer never wipes the stored text
    assert jobs["R2"].remote is True and "Python" in jobs["R2"].description and jobs["R2"].country == ""
    assert all(jobs[f"R{n}"] is known[f"workday:initech.wd5/External:R{n}"] for n in (3, 4, 5, 6))


def test_workday_listed_ages():
    assert sources._workday_posted("Posted Today").date() == sources.datetime.now(sources.UTC).date()
    def days(text):
        age = sources.datetime.now(sources.UTC) -sources._workday_posted(text)
        return round(age.total_seconds() / 86400)
    assert (days("Posted 30+ Days Ago"), days("Posted 3 Days Ago"), days("Posted Yesterday")) == (30, 3, 1)
    assert sources._workday_posted("") is None


def test_a_search_stops_at_the_cap(monkeypatch):
    web = workday_web()
    jobs = sources.fetch("workday", "initech.wd5/External", web, wanted=lambda t: False, cap=20)
    assert len(jobs) == 20 and len(web.calls) == 1


EF = "https://globex.eightfold.ai/api/pcsx"


@pytest.fixture(autouse=True)
def no_eightfold_gap(monkeypatch):
    monkeypatch.setattr(sources, "EIGHTFOLD_GAP", 0)


def test_requests_are_spaced_out(monkeypatch):
    """A board that rate-limits back-to-back reads is read with a gap between requests."""
    clock, waits = [100.0], []
    monkeypatch.setattr(sources.time, "monotonic", lambda: clock[0])

    def sleep(s):
        waits.append(round(s, 2))
        clock[0] += s
    monkeypatch.setattr(sources.time, "sleep", sleep)
    get = sources._paced(lambda url: url, 0.5)
    assert get("a") == "a"  # the first goes at once
    clock[0] += 0.2
    get("b")
    clock[0] += 2
    get("c")  # long enough since the last: no wait
    assert waits == [0.3]


def test_eightfold_reads_are_paced(monkeypatch):
    monkeypatch.setattr(sources, "EIGHTFOLD_GAP", 0.5)
    waits = []
    monkeypatch.setattr(sources.time, "sleep", waits.append)
    sources.fetch("eightfold", "globex", eightfold_web(), search=["engineer"], wanted=lambda t: False)
    assert waits  # the second search page waited for the first


def ef_position(n, name, locations, where):
    return {"id": n, "name": name, "locations": locations, "workLocationOption": where, "department": "Security",
            "postedTs": "1790000000"}


EF_POSITIONS = [ef_position(1, "Principal Platform Engineer", "['Denver, CO, United States', 'Remote, United States']",
                            "remote_local"),
                ef_position(2, "Field Service Engineer", "['Hsinchu County, Taiwan']", "onsite"),
                *[ef_position(10 + n, f"Security Engineer {n}", ["United States"], "remote") for n in range(9)]]


def eightfold_web():
    responses = {}
    for start in (0, 10):
        responses[f"{EF}/search?domain=globex.com&query=engineer&start={start}&sort_by=timestamp"] = {
            "data": {"count": len(EF_POSITIONS), "positions": EF_POSITIONS[start:start + 10]}}
    for p in EF_POSITIONS:
        responses[f"{EF}/position_details?position_id={p['id']}&domain=globex.com"] = {"data": {
            "jobDescription": "<p>Salary: $150,000 - $250,000 per year</p>",
            "publicUrl": f"https://globex.eightfold.ai/careers/job/{p['id']}"}}
    return FakeWeb(responses)


def test_eightfold():
    web = eightfold_web()
    jobs = sources.fetch("eightfold", "globex", web, search=["engineer"], wanted=lambda t: "Field" not in t)
    by_id = {j.id: j for j in jobs}
    assert len(jobs) == 11
    lead = by_id["1"]
    assert lead.key == "eightfold:globex:1"
    assert lead.locations == ["Denver, CO, United States", "Remote, United States"]
    assert lead.remote is None  # remote_local names its places; they decide
    assert by_id["10"].remote is True and by_id["10"].locations == ["United States"]
    assert (lead.salary_min, lead.url) == (150_000, "https://globex.eightfold.ai/careers/job/1")
    assert by_id["2"].description == "" and lead.posted.year == 2026
    assert lead.description.startswith("Work site: not stated\n")


def one_posting_web():
    """position_details for one posting, with the fields the search lists too (as Eightfold sends them)."""
    return FakeWeb({f"{EF}/position_details?position_id=12&domain=globex.com": {"data": {
        **ef_position(12, "Senior Cloud Platform Engineer", "['US, CO, Remote']", "remote"),
        "jobDescription": "<p>150,000 USD – 240,000 USD for Level 4.</p>",
        "publicUrl": "https://jobs.globex.com/careers/job/12"}}})


@pytest.mark.parametrize("link", ["https://globex.eightfold.ai/careers/job/12?domain=globex.com",
                                  "https://globex.eightfold.ai/careers?pid=12&domain=globex.com",
                                  "https://jobs.globex.com/careers/job/12"])  # the company's own domain in front
def test_a_link_to_one_eightfold_posting_reads_just_that_posting(link):
    web = one_posting_web()
    j = sources.posting(link, web)
    assert (j.key, j.title, j.remote, j.salary_min) == ("eightfold:globex:12", "Senior Cloud Platform Engineer", True,
                                                        150_000)
    assert j.url == "https://jobs.globex.com/careers/job/12" and j.description.startswith("Work site:")
    assert web.calls == [f"{EF}/position_details?position_id=12&domain=globex.com"]  # not the whole board


def test_a_careers_job_link_that_isnt_eightfold_is_no_posting():
    """The same path on a site that isn't in front of Eightfold: the tenant it names doesn't have it."""
    assert sources.posting("https://jobs.initech.com/careers/job/12", one_posting_web()) is None
    assert sources.posting("https://jobs.globex.com/careers/team/12", one_posting_web()) is None


def worksite_web(positions, sites, travel=None):
    """A search answering `positions` and details whose efcustomTextWorkSite is sites[id]."""
    responses = {f"{EF}/search?domain=globex.com&query=&start=0&sort_by=timestamp": {
        "data": {"count": len(positions), "positions": positions}}}
    for p in positions:
        data = {"jobDescription": "<p>Build things</p>", "efcustomTextWorkSite": sites[p["id"]]}
        if travel:
            data["efcustomTextRequiredTravel"] = travel
        responses[f"{EF}/position_details?position_id={p['id']}&domain=globex.com"] = {"data": data}
    return FakeWeb(responses)


def test_eightfold_work_site_marks_remote():
    positions = [ef_position(1, "A", ["United States, Multiple Locations"], "onsite"),
                 ef_position(2, "B", ["United States, Multiple Locations"], "onsite"),
                 ef_position(3, "C", ["United States, Multiple Locations"], "remote"),
                 ef_position(4, "D", ["United States, Multiple Locations"], "onsite")]
    sites = {1: ["0 days / week in-office – remote"], 2: ["3 days / week in-office"],
             3: "['1 days / week in-office']", 4: ["Up to 100% work from home"]}
    web = worksite_web(positions, sites, travel=["Less than 25%"])
    by_id = {j.id: j for j in sources.fetch("eightfold", "globex", web)}
    assert by_id["1"].remote is True  # in-office 0 days beats "onsite"
    assert not by_id["2"].remote
    assert not by_id["3"].remote  # in-office days beat workLocationOption "remote"
    assert by_id["4"].remote is True
    assert by_id["1"].description.startswith(
        "Work site: 0 days / week in-office – remote\nRequired travel: Less than 25%\n\nBuild things")


def test_eightfold_keeps_the_page_s_clearance_and_telework_fields_in_the_text():
    web = one_posting_web()
    web.responses[f"{EF}/position_details?position_id=12&domain=globex.com"]["data"].update(
        efcustomTextFinalclearancefortherole=["Top Secret"], efcustomTextCustclearancepriortostart=["None"],
        efcustomTextCustteleworklocation="['Employee will Telework Full Time']", efcustomTextTypeofjob=None)
    j = sources.posting("https://globex.eightfold.ai/careers/job/12?domain=globex.com", web)
    assert j.description.startswith("Work site: not stated\nFinal clearance: Top Secret\n"
                                    "Clearance required to start: None\n"
                                    "Telework: Employee will Telework Full Time\n\n")


RATE_LIMITED = sources.SourceError("https://globex.eightfold.ai/api/pcsx/search: HTTP 429")


def test_reading_a_board_again_keeps_the_text_of_a_job_it_could_not_read(tmp_path):
    path = tmp_path / "watchlist.yaml"
    path.write_text("companies:\n  - eightfold:globex\nfilters:\n  titles: [engineer]\n", encoding="utf-8")
    store = Store(tmp_path / "state.db")
    store.sync("eightfold", "globex", [Job(source="eightfold", company="globex", id="1", url="u",
                                           title="Principal Platform Engineer", description="Work site: x\n\nkept")])
    web = eightfold_web()
    web.responses[f"{EF}/position_details?position_id=1&domain=globex.com"] = RATE_LIMITED
    report = fetch_all(config.load(path), store, get=web, reread=("eightfold:globex",))
    assert not report.errors, report.errors
    assert store.find("eightfold:globex:1")[0].description == "Work site: x\n\nkept"


def test_a_board_rate_limited_partway_keeps_the_newest_roles():
    web = eightfold_web()
    web.responses[f"{EF}/search?domain=globex.com&query=engineer&start=10&sort_by=timestamp"] = RATE_LIMITED
    with pytest.raises(sources.Partial, match="HTTP 429; kept the 10 newest roles") as got:
        sources.fetch("eightfold", "globex", web, search=["engineer"], wanted=lambda t: True)
    assert [j.id for j in got.value.jobs] == [str(p["id"]) for p in EF_POSITIONS[:10]]
    assert not any("position_details" in c for c in web.calls)  # postings are read next run, not while limited


def test_a_board_rate_limited_from_the_start_fails():
    web = eightfold_web()
    web.responses[f"{EF}/search?domain=globex.com&query=engineer&start=0&sort_by=timestamp"] = RATE_LIMITED
    with pytest.raises(sources.SourceError) as got:
        sources.fetch("eightfold", "globex", web, search=["engineer"])
    assert not isinstance(got.value, sources.Partial)


def test_a_partial_read_adds_new_roles_and_closes_nothing(tmp_path, monkeypatch):
    path = tmp_path / "watchlist.yaml"
    path.write_text("companies:\n  - eightfold:globex\nfilters:\n  titles: [engineer]\n", encoding="utf-8")
    cfg = config.load(path)
    store = Store(tmp_path / "state.db")
    old = Job(source="eightfold", company="globex", id="999", title="Older Engineer", url="u", description="x")
    store.sync("eightfold", "globex", [old])
    web = eightfold_web()
    web.responses[f"{EF}/search?domain=globex.com&query=engineer&start=10&sort_by=timestamp"] = RATE_LIMITED
    report = fetch_all(cfg, store, get=web)
    assert not report.errors, report.errors
    assert "read partway" in report.warnings.get("eightfold:globex", ""), report.warnings
    assert len(report.new) == 10
    assert [k for k, _ in store.open_board_jobs("eightfold", "globex") if k.id == "999"]  # not taken as closed


@pytest.mark.parametrize("site, expected", [
    ("Up to 100% work from home", True), ("Up to 50% work from home", False), ("Fully remote", True),
    ("2 days per week in-office", False), ("0 days / week in-office", True), ("", None), ("Hybrid", None)])
def test_worksite_remote(site, expected):
    assert sources._worksite_remote(site) is expected


def test_eightfold_backfills_stored_jobs_without_a_work_site(monkeypatch):
    monkeypatch.setattr(sources, "EIGHTFOLD_BACKFILL", 2)
    positions = [ef_position(n, f"Engineer {n}", ["United States"], "onsite") for n in range(1, 6)]
    web = worksite_web(positions, {n: ["0 days / week in-office – remote"] for n in range(1, 6)})

    def stored(n, description):
        return Job(source="eightfold", company="globex", id=str(n), title=f"Engineer {n}", url="",
                   description=description)
    known = {j.key: j for j in [stored(1, "old text"), stored(2, "old text"), stored(3, "old text"),
                                stored(4, "Work site: 3 days / week in-office\n\nold"), stored(5, "old text")]}
    jobs = {j.id: j for j in sources.fetch("eightfold", "globex", web, known=known,
                                           wanted=lambda t: t != "Engineer 5")}
    details = [c for c in web.calls if "position_details" in c]
    assert len(details) == 2  # the cap; 4 already has its work site, 5 is not a wanted title
    assert jobs["1"].remote and jobs["2"].remote and jobs["1"].description.startswith("Work site:")
    assert jobs["3"] is known["eightfold:globex:3"] and jobs["3"].description == "old text"  # next run
    assert jobs["4"].description.startswith("Work site: 3 days") and jobs["5"].description == "old text"


@pytest.mark.parametrize("url, expected", [
    ("https://acme.wd1.myworkdayjobs.com/en-US/Acme_Careers/job/AZ---Phoenix/Staff_R1",
     ("workday", "acme.wd1/Acme_Careers")),
    ("https://initech.wd5.myworkdayjobs.com/External", ("workday", "initech.wd5/External")),
    ("https://wd5.myworkdaysite.com/recruiting/acme/Careers/job/x", ("workday", "acme.wd5/Careers")),
    ("https://wd1.myworkdaysite.com/en-US/recruiting/acme/Careers/job/CO---Denver/Director_123?shared_id=x",
     ("workday", "acme.wd1/Careers")),
    ("https://initech.wd1.myworkdayjobs.com/", None),
    ("https://globex.eightfold.ai/careers?domain=globex.com", ("eightfold", "globex")),
    ("https://acme.eightfold.ai/careers/job/12?domain=acme-careers.com", ("eightfold", "acme/acme-careers.com")),
])
def test_detect_big_boards(url, expected):
    assert sources.detect(url) == expected


def test_careers_urls():
    assert sources.careers_url("workday", "initech.wd5/External") == "https://initech.wd5.myworkdayjobs.com/External"
    assert sources.careers_url("eightfold", "globex") == "https://globex.eightfold.ai/careers?domain=globex.com"
    assert sources.careers_url("lever", "globex") == "https://jobs.lever.co/globex"


@pytest.mark.parametrize("url, expected", [
    ("https://acme.wd1.myworkdayjobs.com/en-US/Acme_Careers/job/AZ---Phoenix/Staff_R1",
     "https://acme.wd1.myworkdayjobs.com/Acme_Careers/userHome"),
    ("https://wd5.myworkdaysite.com/recruiting/acme/Careers/job/x", "https://acme.wd5.myworkdayjobs.com/Careers/userHome"),
    ("https://job-boards.greenhouse.io/initech/jobs/123", None),
    ("https://globex.eightfold.ai/careers/job/1", None),
    ("", None),
])
def test_candidate_home(url, expected):
    assert sources.candidate_home(url) == expected


def test_applications_list_links_the_workday_status_page():
    wd = Job("workday", "acme.wd1/Careers", "R1", "Staff Engineer", "https://acme.wd1.myworkdayjobs.com/Careers/job/x_R1")
    gh = Job("greenhouse", "initech", "9", "Staff Engineer", "https://job-boards.greenhouse.io/initech/jobs/9")
    rec = {"status": "applied", "applied_at": "2026-01-05"}
    out = report.applications_markdown([(wd, rec), (gh, rec)], today="2026-01-06")
    assert out.count("Status page (sign in): https://acme.wd1.myworkdayjobs.com/Careers/userHome") == 1
    assert out.count("Status page") == 1


def test_probe_finds_the_workday_data_center_and_site():
    """422: not in this data center; 404: here, but the site has another name; 200: found."""
    def site(board_site):
        def answer(body):
            return {"total": 1, "jobPostings": [wd_posting(1, "Staff Engineer")]}
        return answer
    responses = {}
    for pod in sources.WORKDAY_PODS:
        if pod != "wd12":
            for s in sources._workday_sites("initech"):
                responses[f"https://initech.{pod}.myworkdayjobs.com/wday/cxs/initech/{s}/jobs"] = \
                    sources.SourceError("HTTP 422")
    responses["https://initech.wd12.myworkdayjobs.com/wday/cxs/initech/Initech_Careers/jobs"] = site("Initech_Careers")
    hits = sources.probe("Initech", FakeWeb(responses))
    assert [(s, b, sources.open_roles(j)) for s, b, j in hits] == [("workday", "initech.wd12/Initech_Careers", "1")]
    assert sources.open_roles([None] * sources.PROBE_CAP) == f"{sources.PROBE_CAP}+"


def test_titles_to_search_and_to_read():
    f = Filters(titles=["engineer", "data platform", r"\bSRE\b"], exclude_titles=["intern"])
    assert search_terms(f) == ["engineer", "data platform"]
    assert title_ok("Staff Engineer", f) and not title_ok("Engineer Intern", f) and not title_ok("Designer", f)
    assert title_ok("Anything", Filters())


def test_work_from_home_is_remote():
    for place in ("Work At Home-Texas", "TX - Work from home", "NY - Work from hom", "Telecommute"):
        assert text.is_remote(place), place
    assert not text.is_remote("Homestead, FL")


def test_fetch_all_reads_a_posting_once(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies:\n  - {source: workday, board: initech.wd5/External, name: Initech}\n"
                    "filters:\n  titles: [architect]\nstate: state.db\n")
    cfg, web = config.load(path), workday_web()
    store = Store(cfg.state)
    report = fetch_all(cfg, store, get=web)
    assert (report.boards, report.jobs, len(report.new)) == (1, 1, 1) and not report.errors
    # the board's own read of the posting, and the daily check of it (a searched board's listing can't close it)
    assert sum("/job/" in c for c in web.calls) == 2
    web.calls.clear()
    fetch_all(cfg, store, get=web)
    assert web.calls == [f"{WD}/jobs"]  # the search only: the posting is in the store
    [(job, _)] = store.jobs()
    assert job.display_company == "Initech" and job.remote is True


def test_a_posting_the_board_refuses_is_read_on_the_next_fetch(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies:\n  - {source: workday, board: initech.wd5/External, name: Initech}\n"
                    "filters:\n  titles: [architect]\nstate: state.db\n")
    cfg, web = config.load(path), workday_web()
    detail = WD + ARCHITECTS[0]["externalPath"]
    web.responses[detail] = sources.SourceError(f"{detail}: HTTP 429")
    store = Store(cfg.state)
    report = fetch_all(cfg, store, get=web)
    assert not report.errors and len(report.new) == 1  # the board still counts; the job is listed, unread
    [(job, _)] = store.jobs()
    assert job.title == "Principal Architect" and job.description == ""
    web.responses[detail] = wd_detail(ARCHITECTS[0])
    assert fetch_all(cfg, store, get=web).new == []
    [(job, _)] = store.jobs()
    assert "Detection engineering" in job.description


# -- Jibe: a careers site on the company's own domain, listing every role 100 a page

def jibe_job(n, title, where="US Remote", tags=("Remote",)):
    return {"data": {"slug": str(n), "req_id": str(n), "title": title, "location_name": where,
                     "full_location": "United States" if "US" in where else where, "tags6": list(tags),
                     "hiring_organization": "Hooli, Inc.", "categories": [{"name": "Engineering"}],
                     "posted_date": "2026-09-29T21:03:00+0000",
                     "description": "<p>Build agents.</p><p>USD $120,000.00 - USD $180,000.00 /Yr.</p>",
                     "responsibilities": "<ul><li>Ship evals</li></ul>", "qualifications": "<p>Python</p>"}}


JIBE_JOBS = [jibe_job(1, "Staff Software Engineer, Data Platform"), jibe_job(2, "Principal Engineer"),
             jibe_job(3, "Staff Engineer", "London, England, United Kingdom", ())]


def jibe_web():
    def page(n):
        return {"totalCount": len(JIBE_JOBS), "jobs": JIBE_JOBS[(n - 1) * 2:n * 2]}
    return FakeWeb({f"https://careers.hooli.test/api/jobs?page={n}&limit=2": page(n) for n in (1, 2)})


def test_jibe_reads_every_page(monkeypatch):
    monkeypatch.setattr(sources, "JIBE_PAGE", 2)
    web = jibe_web()
    jobs = sources.fetch("jibe", "careers.hooli.test", web)
    assert [j.id for j in jobs] == ["1", "2", "3"] and len(web.calls) == 2
    j = jobs[0]
    assert (j.key, j.url) == ("jibe:careers.hooli.test:1", "https://careers.hooli.test/careers-home/jobs/1")
    assert j.remote is True and j.locations == ["United States"] and j.department == "Engineering"
    assert (j.salary_min, j.salary_max) == (120_000, 180_000)
    assert "Build agents." in j.description and "- Ship evals" in j.description and "Python" in j.description
    assert jobs[2].remote is None and j.posted.year == 2026


def test_jibe_sections_already_in_the_description_are_not_repeated():
    job = jibe_job(4, "Staff Engineer")
    job["data"]["description"] = "<p>Build agents.</p><p>Responsibilities</p><ul><li>Ship evals</li></ul>"
    job["data"]["responsibilities"] = "<ul><li>Ship evals</li></ul>"
    web = FakeWeb({"https://careers.hooli.test/api/jobs?page=1&limit=100": {"totalCount": 1, "jobs": [job]}})
    [j] = sources.fetch("jibe", "careers.hooli.test", web)
    assert j.description.count("Ship evals") == 1 and j.description.endswith("Python")


def test_a_jibe_role_listed_under_its_country_is_remote_when_its_text_says_so():
    def job(n, text, where="United States of America"):
        j = jibe_job(n, "Principal Architect", where, ())
        j["data"].update(full_location="United States", country="United States", description=f"<p>{text}</p>")
        return j
    jobs = [job(5, "This is a remote opportunity with Hooli based in the United States."),
            job(6, "Build agents.</p><p>Remote"), job(7, "Ships #LI-Remote"),
            job(8, "This is not a remote role: Fernhollow office."), job(9, "Build agents."),
            job(10, "A remote role.", "Fernhollow, Oregon")]
    for j in jobs[5:]:
        j["data"]["full_location"] = "Fernhollow, Oregon"
    web = FakeWeb({"https://careers.hooli.test/api/jobs?page=1&limit=100": {"totalCount": len(jobs), "jobs": jobs}})
    assert [j.remote for j in sources.fetch("jibe", "careers.hooli.test", web)] == [True, True, True, None, None, None]


def test_a_jibe_link_is_detected_and_read(monkeypatch):
    monkeypatch.setattr(sources, "JIBE_PAGE", 2)
    assert sources.detect("https://careers.acme.com/careers-home/jobs/5710?lang=en-us") == \
        ("jibe", "careers.acme.com")
    assert sources.careers_url("jibe", "careers.acme.com") == "https://careers.acme.com/careers-home/jobs"
    job = sources.posting("https://careers.hooli.test/careers-home/jobs/2?lang=en-us", jibe_web())
    assert job.title == "Principal Engineer"
