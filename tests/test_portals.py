"""The weekly portal check: open applications grouped by the applicant portal that holds them."""

import json
from datetime import date

import pytest

from jobwatch import cli, portals
from jobwatch import store as store_module
from jobwatch.models import Job
from jobwatch.store import Store

TODAY = date(2026, 11, 30)
WD_BOARD = "initech.wd5/External"
HINT = 'jobwatch mark rejected KEY --add-note "Portal shows it closed" --next none --follow-up none'


class Frozen(date):
    @classmethod
    def today(cls):
        return TODAY


@pytest.fixture(autouse=True)
def frozen(monkeypatch):
    for module in (store_module, portals):
        monkeypatch.setattr(module, "date", Frozen)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    yield s
    s.close()


def put(store, source, board, id_, company, title, url, status="applied", applied="2026-10-20"):
    job = Job(source=source, company=board, id=id_, title=title, url=url, company_name=company)
    store.sync(source, board, [job])
    store.set_status([job.key], status, on=applied)
    return job.key


def workday_url(path, tenant="initech", site="External"):
    return f"https://{tenant}.wd5.myworkdayjobs.com/en-US/{site}/job/Austin-TX/{path}"


@pytest.fixture
def seeded(store):
    return {
        "wd": put(store, "workday", WD_BOARD, "P748680", "Initech", "Platform Engineer",
                  workday_url("Platform-Engineer_P748680")),
        "wd_copy": put(store, "workday", WD_BOARD, "R0123456-1", "Initech", "Data Engineer",
                       workday_url("Data-Engineer_R0123456-1"), applied="2026-11-20"),
        "wd_other": put(store, "workday", "umbrella.wd1/Careers", "R-777888", "Umbrella", "SRE",
                        workday_url("SRE_R-777888", "umbrella", "Careers"), status="screening"),
        "gh": put(store, "greenhouse", "globex", "4412345", "Globex", "Backend Engineer",
                  "https://boards.greenhouse.io/globex/jobs/4412345", applied="2026-11-01"),
        "ic": put(store, "icims", "umbrella", "20481", "Umbrella", "Analyst",
                  "https://careers-umbrella.icims.com/jobs/20481/analyst/job", status="interviewing"),
        "lv": put(store, "lever", "hooli", "0a1b2c3d-1111-2222-3333-444455556666", "Hooli", "Developer",
                  "https://jobs.lever.co/hooli/0a1b2c3d-1111-2222-3333-444455556666"),
        "ab": put(store, "ashby", "soylent", "9f8e7d6c-aaaa-bbbb-cccc-ddddeeeeffff", "Soylent", "Designer",
                  "https://jobs.ashbyhq.com/soylent/9f8e7d6c-aaaa-bbbb-cccc-ddddeeeeffff"),
        "done": put(store, "greenhouse", "globex", "5550001", "Globex", "Old Role",
                    "https://boards.greenhouse.io/globex/jobs/5550001", status="rejected"),
        "offer": put(store, "greenhouse", "globex", "5550002", "Globex", "Offered Role",
                     "https://boards.greenhouse.io/globex/jobs/5550002", status="offer"),
    }


def by_id(view):
    return {g["id"]: g for g in view["portals"]}


def apps_of(view):
    return {a["key"]: a for g in view["portals"] for a in g["applications"]}


def test_applications_group_by_the_portal_that_holds_them(store, seeded):
    view = portals.build(store, today=TODAY)
    assert [g["id"] for g in view["portals"]] == ["workday:initech.wd5", "workday:umbrella.wd1", "greenhouse",
                                                  "icims:umbrella", "lever", "ashby"]
    assert view["count"] == 7  # not the rejected one, nor the offer
    groups = by_id(view)
    initech = groups["workday:initech.wd5"]
    assert {a["key"] for a in initech["applications"]} == {seeded["wd"], seeded["wd_copy"]}
    assert initech["link"] == "https://initech.wd5.myworkdayjobs.com/External/userHome"
    assert groups["workday:umbrella.wd1"]["link"].endswith("/Careers/userHome")
    assert groups["greenhouse"]["link"] == "https://my.greenhouse.io/applications"
    assert groups["icims:umbrella"]["link"] == "https://careers-umbrella.icims.com/jobs/login"
    assert groups["lever"]["link"] is None and groups["ashby"]["link"] is None
    assert "Inactive" in initech["look"] and "Process Completed" in initech["look"]
    assert "Status column" in groups["greenhouse"]["look"]


def test_the_requisition_is_the_id_the_portal_shows(store, seeded):
    apps = apps_of(portals.build(store, today=TODAY))
    assert apps[seeded["wd"]]["req"] == "P748680"  # a Workday P-number
    assert apps[seeded["wd_copy"]]["req"] == "R0123456"  # a copy's -1 is not part of it
    assert apps[seeded["wd_other"]]["req"] == "R-777888"
    assert apps[seeded["gh"]]["req"] == "4412345"  # Greenhouse's numeric id
    assert apps[seeded["ic"]]["req"] == "20481"


def test_a_job_added_by_hand_is_placed_by_its_link(store):
    wd = store.add("Hooli", "Analyst", url=workday_url("Analyst_JR12345-2", "hooli", "Jobs"), applied="2026-11-10")
    gh = store.add("Pied Piper", "Engineer", url="https://my.greenhouse.io/jobs/piedpiper/778899",
                   applied="2026-11-11")
    titled = store.add("Soylent", "Engineer (Req 55123)", applied="2026-11-12")
    groups = by_id(portals.build(store, today=TODAY))
    assert list(groups) == ["workday:hooli.wd5", "greenhouse", "other"]
    assert [(a["key"], a["req"]) for a in groups["workday:hooli.wd5"]["applications"]] == [(wd.key, "JR12345")]
    assert [(a["key"], a["req"]) for a in groups["greenhouse"]["applications"]] == [(gh.key, "778899")]
    assert [(a["key"], a["req"]) for a in groups["other"]["applications"]] == [(titled.key, "55123")]


def test_any_other_job_is_grouped_by_the_site_its_link_is_on(store, seeded):
    a = store.add("Wayne Tech", "Engineer", url="https://www.linkedin.com/jobs/view/4400000001/", applied="2026-11-29")
    b = store.add("Stark Labs", "Analyst", url="https://careers.example.test/jobs/55", applied="2026-11-30")
    groups = by_id(portals.build(store, today=TODAY))
    assert list(groups)[-2:] == ["other:careers.example.test", "other:linkedin.com"]
    site = groups["other:linkedin.com"]
    assert (site["kind"], site["label"], site["link"]) == ("other", "Other: linkedin.com", "https://www.linkedin.com/")
    assert site["applications"][0]["key"] == a.key and groups["other:careers.example.test"]["applications"][0][
        "key"] == b.key


def test_days_since_applied_count_from_the_day_applied(store, seeded):
    apps = apps_of(portals.build(store, today=TODAY))
    assert (apps[seeded["wd"]]["applied"], apps[seeded["wd"]]["days"]) == ("2026-10-20", 41)
    assert apps[seeded["wd_copy"]]["days"] == 10
    assert apps_of(portals.build(store, today=date(2026, 12, 1)))[seeded["wd"]]["days"] == 42


def test_the_text_says_today_and_1_day_in_the_singular(store, seeded):
    put(store, "greenhouse", "globex", "6600001", "Globex", "New Role", "https://boards.greenhouse.io/globex/jobs/6600001",
        applied="2026-11-30")
    put(store, "greenhouse", "globex", "6600002", "Globex", "Newer Role",
        "https://boards.greenhouse.io/globex/jobs/6600002", applied="2026-11-29")
    out = portals.markdown(portals.build(store, today=TODAY))
    assert "applied 2026-11-30 (today)" in out and "applied 2026-11-29 (1 day ago)" in out


def test_the_longest_unanswered_comes_first_in_a_portal(store, seeded):
    first = portals.build(store, today=TODAY)["portals"][0]["applications"]
    assert [a["applied"] for a in first] == ["2026-10-20", "2026-11-20"]


def test_snoozed_ones_are_left_out_unless_asked_for(store, seeded):
    store.snooze(seeded["gh"], 14)
    assert "greenhouse" not in by_id(portals.build(store, today=TODAY))
    assert "greenhouse" in by_id(portals.build(store, everything=True, today=TODAY))


def test_company_filter_matches_any_spelling(store, seeded):
    view = portals.build(store, company="GLOBEX", today=TODAY)
    assert [g["id"] for g in view["portals"]] == ["greenhouse"] and view["count"] == 1
    assert portals.build(store, company="nobody", today=TODAY)["count"] == 0


def test_quiet_ones_are_marked(store, seeded):
    apps = apps_of(portals.build(store, {seeded["wd"]: {"days": 41}}, today=TODAY))
    assert apps[seeded["wd"]]["quiet"] and not apps[seeded["wd_copy"]]["quiet"]


def test_json_shape_and_the_hint(watchlist, store, seeded, capsys):
    store.close()
    assert cli.main(["-c", str(watchlist), "portals", "--format", "json", "--company", "initech"]) in (0, None)
    view = json.loads(capsys.readouterr().out)
    assert set(view) == {"today", "count", "portals", "hint"} and view["today"] == "2026-11-30"
    group = view["portals"][0]
    assert set(group) == {"kind", "label", "id", "link", "look", "applications"}
    assert group["kind"] == "workday" and group["label"] == "Workday: initech.wd5"
    assert set(group["applications"][0]) == {"key", "company", "title", "req", "posting", "applied", "days", "status",
                                             "next_step", "follow_up", "quiet"}
    assert view["hint"] == HINT


def test_markdown_lists_the_portal_link_each_application_and_ends_with_the_hint(watchlist, store, seeded, capsys):
    store.track(seeded["wd"], next_step="check in with the recruiter", follow_up="2026-12-04")
    store.close()
    assert cli.main(["-c", str(watchlist), "portals"]) in (0, None)
    out = capsys.readouterr().out
    assert out.startswith("# Weekly portal check (7 in flight, 6 portals)")
    assert "## Workday: initech.wd5\nPortal: https://initech.wd5.myworkdayjobs.com/External/userHome" in out
    assert ("- **Initech**: Platform Engineer (req P748680, applied 2026-10-20 (41 days ago), jobwatch: applied"
            in out)
    assert "  Next: check in with the recruiter by 2026-12-04" in out
    assert "Portal: none (no applicant account)" in out
    assert "  Posting: https://jobs.lever.co/hooli/0a1b2c3d-1111-2222-3333-444455556666" in out
    assert out.rstrip().endswith(HINT)


def test_nothing_in_flight_says_so_and_still_exits_cleanly(watchlist, store, capsys):
    store.close()
    assert cli.main(["-c", str(watchlist), "portals"]) in (0, None)
    assert capsys.readouterr().out.startswith("No applications in flight")
