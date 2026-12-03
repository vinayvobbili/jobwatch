"""Companies you mark as staffing firms (the watchlist's staffing_firms): the list and its checks, the name matching,
marking and unmarking without rewriting the file, Apply next, and every place a job from one is shown. All data is made
up (Acme Tech Group, Globex, Initech, Umbrella)."""

import asyncio
import json

import pytest

from jobwatch import applynext, cli, company, comps, config, suggest
from jobwatch.filters import (
    STAFFING_GUESSED,
    STAFFING_MARKED,
    STAFFING_TAG,
    STAFFING_WARNING,
    STAFFING_WHY,
    Filters,
    marked_staffing,
    staffing_firm,
    staffing_source,
)
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.watch import warnings

from .conftest import TOKEN, request
from .test_applynext import FLOOR, entry, go, keys
from .test_applynext import job as queued_job
from .test_staffing import job

OK = {"X-Jobwatch-Token": TOKEN}
KEYS = ["aaaa-1111", "c1", "101"]  # Globex's ML Engineer (10 days), Initech's Staff Data Engineer (today), Acme's (3)
INITECH = "ashby:initech:c1"
GLOBEX = "lever:globex:aaaa-1111"
ACME = "greenhouse:acme:101"


def with_lines(watchlist, text):
    watchlist.write_text(watchlist.read_text() + text)
    return config.load(watchlist)


# -- the list in the watchlist -------------------------------------------------------------------------------------

def test_the_list_is_read_as_written_and_empty_when_there_is_none(watchlist):
    assert config.load(watchlist).staffing_firms == []
    cfg = with_lines(watchlist, "staffing_firms: [Acme Tech Group, Globex Staffing]\n")
    assert cfg.staffing_firms == ["Acme Tech Group", "Globex Staffing"]
    assert cfg.filters.staffing_firms == cfg.staffing_firms


@pytest.mark.parametrize("value", ["Acme Tech Group", "{Acme: 1}", "[Acme, '']", "[Acme, '!!!']",
                                   "[yes]", "[Acme, [Globex]]"])
def test_a_list_that_is_not_company_names_is_refused_naming_the_setting(watchlist, value):
    with pytest.raises(config.ConfigError, match="staffing_firms"):
        with_lines(watchlist, f"staffing_firms: {value}\n")


def test_it_is_a_list_of_its_own_not_a_filter(watchlist):
    with pytest.raises(config.ConfigError, match="staffing_firms"):
        with_lines(watchlist, "filters:\n  staffing_firms: [Acme]\n")


def test_every_board_and_track_sees_the_list_whatever_filters_it_has(watchlist):
    text = watchlist.read_text().replace("  - lever:globex\n",
                                         "  - {board: 'lever:globex', filters: {max_age_days: 5}}\n")
    watchlist.write_text(text + "staffing_firms: [Globex]\n")
    cfg = config.load(watchlist)
    j = Job("lever", "globex", "1", "ML Engineer", "https://example.com/1")
    assert cfg.filters_for(j).max_age_days == 5 and cfg.filters_for(j).staffing_firms == ["Globex"]
    assert cfg.staffing(j) == STAFFING_MARKED
    assert warnings(j, cfg.filters_for(j))[0] == STAFFING_WARNING


# -- matching: the same normalisation as exclude_companies -------------------------------------------------------------

@pytest.mark.parametrize("marked, company_name, hit", [
    ("Acme Tech Group", "Acme Tech Group", True),
    ("acme tech group", "ACME TECH GROUP, INC.", True),
    ("Acme-Tech Group", "Acme Tech Group", True),
    ("Acme Tech Group, Inc.", "acme tech", True),
    ("The Hooli", "Hooli", True),
    ("Initech", "Initech Technologies", True),
    ("Hooli", "Hooli Labs Europe", False),
    ("Initech", "Initech Staffing", False),
    ("Acme", "Acme Tech Group", False),
    ("Globex & Co", "globex and company", True),
])
def test_a_company_matches_by_its_normalised_name(marked, company_name, hit):
    j = job(company_name)
    assert bool(marked_staffing(j, [marked])) is hit
    assert bool(staffing_firm(j, [marked])) is hit or bool(staffing_firm(j))  # a guess may flag it anyway


def test_a_job_with_no_company_name_matches_by_its_board(watchlist):
    j = Job("lever", "globex", "1", "ML Engineer", "https://example.com/1")  # a Lever board names no company
    assert marked_staffing(j, ["Globex"]) == "Globex"
    assert marked_staffing(j, ["Umbrella"]) is None


def test_a_mark_wins_over_a_guess_and_neither_hides_the_other():
    plain, agency = job("Initech"), job("Globex", "We are hiring on behalf of our client, a retailer.")
    assert staffing_source(plain) is None and staffing_source(plain, ["Initech"]) == STAFFING_MARKED
    assert staffing_source(agency) == STAFFING_GUESSED and staffing_source(agency, ["Globex"]) == STAFFING_MARKED
    assert staffing_firm(plain, ["Initech"]) == STAFFING_WARNING and staffing_firm(plain) is None


def test_the_warning_is_the_filters_own_once_a_company_is_marked():
    plain = job("Initech")
    assert STAFFING_WARNING not in warnings(plain, Filters())
    assert warnings(plain, Filters(staffing_firms=["Initech"]))[0] == STAFFING_WARNING


# -- marking and unmarking the file ----------------------------------------------------------------------------------

HAND = """# my watchlist
companies:
  - greenhouse:acme   # the big one
  - lever:globex
filters:
  locations: [remote]   # only remote
keywords:
  Python: 2
state: state.db
cache: cache
"""


def test_marking_and_unmarking_round_trips_the_file_as_it_was(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(HAND)
    cfg, changed = config.mark_staffing(path, "Acme Tech Group")
    assert changed and cfg.staffing_firms == ["Acme Tech Group"]
    text = path.read_text()
    for kept in ("# my watchlist", "# the big one", "# only remote", "  Python: 2", "state: state.db"):
        assert kept in text
    assert "staffing_firms:" in text and "Acme Tech Group" in text
    assert path.with_name("jobwatch.yaml.bak").read_text() == HAND
    cfg, changed = config.mark_staffing(path, "acme tech group, inc.", on=None)  # any spelling of the name
    assert changed and cfg.staffing_firms == []
    assert path.read_text() == HAND  # the list went away with its last name


def test_a_second_mark_is_added_and_one_unmark_leaves_the_other(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(HAND + "staffing_firms:\n  - Umbrella   # a recruiter\n")
    cfg, _ = config.mark_staffing(path, "Acme Tech Group")
    assert cfg.staffing_firms == ["Umbrella", "Acme Tech Group"] and "# a recruiter" in path.read_text()
    cfg, changed = config.mark_staffing(path, "Umbrella", on=False)
    assert changed and cfg.staffing_firms == ["Acme Tech Group"] and "# a recruiter" not in path.read_text()


def test_saying_what_is_already_said_changes_nothing(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(HAND + "staffing_firms: [Umbrella]\nnot_staffing_firms: [Initech]\n")
    before = path.read_text()
    assert config.mark_staffing(path, "umbrella llc")[1] is False  # "LLC" aside, it is Umbrella
    assert config.mark_staffing(path, "Initech", on=False)[1] is False
    assert config.mark_staffing(path, "Hooli", on=None)[1] is False
    assert path.read_text() == before and not path.with_name("jobwatch.yaml.bak").exists()


def test_no_staffing_turns_a_guess_off_and_can_be_taken_back(watchlist):
    guessed = Job(source="greenhouse", company="initech", id="1", title="Security Engineer",
                  url="https://example.com/1", company_name="Initech", description="Our client is seeking an engineer.")
    assert config.load(watchlist).staffing(guessed) == "guessed"
    got = company.mark_staffing(config.load(watchlist), "Initech, Inc.", on=False)
    cfg = config.load(watchlist)
    assert got["changed"] and got["was"] is None and "won't guess" in got["line"]
    assert cfg.staffing(guessed) is None and cfg.not_staffing_firms == ["Initech, Inc."]
    assert not any("staffing" in w.lower() for w in warnings(guessed, cfg.filters_for(guessed)))
    marked = company.mark_staffing(cfg, "Initech")  # the later word wins
    assert marked["was"] is False and config.load(watchlist).staffing(guessed) == "marked"
    assert config.load(watchlist).not_staffing_firms == []
    company.mark_staffing(config.load(watchlist), "Initech", on=None)
    assert config.load(watchlist).staffing(guessed) == "guessed"


def test_a_blank_name_is_refused(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(HAND)
    for blank in ("", "   ", "!!"):
        with pytest.raises(config.ConfigError, match="which company"):
            config.mark_staffing(path, blank)
    assert path.read_text() == HAND


def test_the_view_says_what_changed_and_what_a_guess_still_does(watchlist):
    cfg = config.load(watchlist)
    got = company.mark_staffing(cfg, "  Acme   Tech Group ")
    assert got["company"] == "Acme Tech Group" and got["staffing"] and got["changed"]
    assert got["marked"] == ["Acme Tech Group"]
    assert "Marked Acme Tech Group as a staffing firm" in got["line"] and "never left out" in got["line"]
    assert "never watched" in got["line"] and "jobwatch.yaml.bak" in got["line"]
    again = company.mark_staffing(config.load(watchlist), "Acme Tech Group")
    assert not again["changed"] and again["line"] == "Acme Tech Group is already marked as a staffing firm."
    off = company.mark_staffing(config.load(watchlist), "Acme Tech Group", on=False)
    assert off["changed"] and not off["staffing"] and off["was"] is True and "won't guess" in off["line"]
    assert company.mark_staffing(config.load(watchlist), "Acme Tech Group", on=False)["line"] == (
        "Acme Tech Group is already marked as not a staffing firm.")
    with pytest.raises(ValueError, match="which company"):
        company.mark_staffing(config.load(watchlist), " ")


def test_the_command_marks_and_unmarks_and_prints_what_changed(watchlist, capsys):
    cli.main(["-c", str(watchlist), "company", "Acme", "Tech", "Group", "--staffing"])
    assert "Marked Acme Tech Group as a staffing firm" in capsys.readouterr().out
    assert config.load(watchlist).staffing_firms == ["Acme Tech Group"]
    cli.main(["-c", str(watchlist), "company", "ACME TECH GROUP", "--staffing", "--format", "json"])
    got = json.loads(capsys.readouterr().out)
    assert got["changed"] is False and got["marked"] == ["Acme Tech Group"]
    cli.main(["-c", str(watchlist), "company", "Acme Tech Group", "--no-staffing"])
    assert "no longer marked" in capsys.readouterr().out
    assert config.load(watchlist).staffing_firms == []


def test_the_page_settings_save_leaves_the_list_alone(watchlist, server):
    with_lines(watchlist, "staffing_firms: [Acme Tech Group]\n")
    status, _ = request(server, "POST", "/api/settings", {"keywords": {"Python": 3}}, headers=OK)
    assert status == 200
    assert config.load(watchlist).staffing_firms == ["Acme Tech Group"]


# -- Apply next -----------------------------------------------------------------------------------------------------

@pytest.fixture
def setup(watchlist):
    cfg = with_lines(watchlist, FLOOR + "staffing_firms: [Acme Tech Group]\n")
    store = Store(cfg.state)
    yield cfg, store
    store.close()


def test_a_staffing_firms_job_goes_after_the_others_however_fresh_and_is_flagged(setup):
    got = go(setup, entry(queued_job(1, days=1, company="Acme Tech Group"), fit=99),
             entry(queued_job(2, days=40, company="Initech"), fit=60))
    assert keys(got) == ["2", "1"]
    staffing = got.ranked[1]
    assert [r.rule for r in staffing.flags] == ["staffing"]
    assert staffing.flags[0].text == "staffing firm: ask the client's name"
    assert staffing.line.endswith("; staffing firm: ask the client's name")
    assert not got.ranked[0].flags and "staffing" not in got.ranked[0].line


def test_it_is_a_tie_break_after_place_and_never_before_a_referral_or_a_place_that_works(setup):
    bad, good = "Seattle, WA", "Denver, CO"  # the test watchlist wants remote and Denver
    wrong_place = entry(queued_job(1, company="Initech", place=bad), fit=95)  # not a staffing firm's, wrong place
    staffing = entry(queued_job(2, company="Acme Tech Group", place=good), fit=70)
    referral = entry(queued_job(3, company="Acme Tech Group", place=good, days=1), fit=99, people=1)  # staffing too
    got = go(setup, wrong_place, staffing, referral)
    assert keys(got) == ["3", "2", "1"]  # a referral first, then the place; the staffing rule comes after both


def test_a_staffing_firms_job_is_never_left_out_and_two_of_them_keep_the_usual_order(setup):
    got = go(setup, entry(queued_job(1, days=30, company="Acme Tech Group"), fit=90),
             entry(queued_job(2, days=2, company="Acme Tech Group"), fit=60))
    assert got.not_now == [] and keys(got) == ["2", "1"]  # among themselves: freshness, as ever
    assert [p.rank for p in got.ranked] == [1, 2]


def test_a_guessed_staffing_firm_ranks_the_same_way(setup):
    agency = queued_job(1, days=1, company="Globex")
    agency.description = "We are hiring on behalf of our client, a retailer."
    got = go(setup, entry(agency, fit=99), entry(queued_job(2, days=40, company="Initech"), fit=60))
    assert keys(got) == ["2", "1"] and got.ranked[1].flags[0].rule == "staffing"


def test_the_order_does_not_change_for_a_list_with_no_staffing_firm(setup):
    got = go(setup, entry(queued_job(1, days=1, company="Initech"), fit=99),
             entry(queued_job(2, days=40, company="Umbrella"), fit=60))
    assert keys(got) == ["1", "2"] and not any(p.flags for p in got.ranked)


def test_the_rules_say_it_in_the_queues_words():
    r = applynext.rules()
    step = next(s for s in r.steps if s.startswith("Staffing firm"))
    assert r.steps.index(step) == 2  # directly after the place
    assert "staffing_firms" in step and "never left out" in step and "ask the client's name" in step


# -- every place a job from one is shown ----------------------------------------------------------------------------

@pytest.fixture
def marked(watchlist, web):
    """Initech (the freshest, best-paid job) marked as a staffing firm, and the three jobs queued."""
    watchlist.write_text(watchlist.read_text() + "pay: {floor: 180000}\nstaffing_firms: [Initech]\n")
    cli.main(["-c", str(watchlist), "fetch"])
    cli.main(["-c", str(watchlist), "queue", *KEYS])
    return watchlist


ORDER = [ACME, GLOBEX, INITECH]  # Initech's job is the freshest and best paid, and goes last: it is a staffing firm's


def test_the_queue_command_puts_it_last_and_says_why(marked, tmp_path):
    out = tmp_path / "queue.md"
    cli.main(["-c", str(marked), "queue", "-o", str(out)])
    text = out.read_text()
    assert text.index("Senior Software Engineer, Platform") < text.index("Machine Learning Engineer") < text.index(
        "Staff Data Engineer")
    top = text.split("## Apply next")[1].split("## In that order")[0]
    assert "Staff Data Engineer, Initech: " in top and "staffing firm: ask the client's name" in top
    initech = text.split("### [Staff Data Engineer")[1].split("###")[0]
    assert f"**Staffing firm:** {STAFFING_WHY['marked']}" in initech and STAFFING_WARNING in text


def test_the_mcp_tools_carry_the_mark_and_the_flag(marked, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(marked))
    got = mcp.list_queued_jobs()
    assert [q["key"] for q in got] == ORDER
    assert [q["staffing"] for q in got] == [None, None, "marked"]
    last = got[-1]
    assert STAFFING_WARNING in last["warnings"]
    assert [f["rule"] for f in last["apply_next"]["flags"]] == ["staffing"] and last["apply_next"]["rank"] == 3
    one = mcp.get_job(INITECH)
    assert one["staffing"] == "marked" and one["staffing_firm"] == STAFFING_WARNING
    assert mcp.get_job(GLOBEX)["staffing"] is None and mcp.get_job(GLOBEX)["staffing_firm"] is None
    assert "set_company_staffing" in {t.name for t in asyncio.run(mcp.server.list_tools())}


def test_the_mcp_tool_marks_and_unmarks_and_refuses_a_blank_name(watchlist, monkeypatch):
    mcp = pytest.importorskip("jobwatch.mcp_server")
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    got = mcp.set_company_staffing("Umbrella LLC")
    assert got["staffing"] and got["changed"] and got["marked"] == ["Umbrella LLC"]
    assert config.load(watchlist).staffing_firms == ["Umbrella LLC"]
    assert mcp.set_company_staffing("umbrella")["changed"] is False
    assert mcp.set_company_staffing("Umbrella", False)["marked"] == []
    with pytest.raises(Exception, match="which company"):
        mcp.set_company_staffing("  ")


def test_the_page_gets_the_mark_in_the_queue_the_details_and_from_its_own_endpoint(marked, server):
    status, data = request(server, "GET", "/api/queue?part=list", headers=OK)
    said = {c["key"]: c for c in json.loads(data)}
    assert said[INITECH]["staffing"] == "marked" and said[GLOBEX]["staffing"] is None
    assert STAFFING_WARNING in said[INITECH]["warnings"] and said[INITECH]["apply_next"]["rank"] == 3
    status, data = request(server, "GET", f"/api/job?key={INITECH}", headers=OK)
    assert json.loads(data)["staffing"] == "marked"
    status, data = request(server, "POST", "/api/company/staffing", {"company": "Globex", "staffing": True}, headers=OK)
    got = json.loads(data)
    assert status == 200 and got["changed"] and got["marked"] == ["Initech", "Globex"] and got["file_version"]
    status, data = request(server, "GET", f"/api/job?key={GLOBEX}", headers=OK)
    assert json.loads(data)["staffing"] == "marked"
    off = {"company": "Globex", "staffing": False}
    status, data = request(server, "POST", "/api/company/staffing", off, headers=OK)
    assert status == 200 and json.loads(data)["marked"] == ["Initech"]
    status, data = request(server, "GET", "/api/queue?part=list", headers=OK)
    assert [c["key"] for c in sorted(json.loads(data), key=lambda c: c["apply_next"]["rank"])] == ORDER


@pytest.mark.parametrize("body", [{}, {"company": "", "staffing": True}, {"company": "Globex"},
                                  {"company": "Globex", "staffing": "yes"}, {"company": 7, "staffing": True},
                                  {"company": "!!", "staffing": True}])
def test_the_endpoint_refuses_a_bad_body_and_changes_nothing(watchlist, server, body):
    before = watchlist.read_text()
    status, data = request(server, "POST", "/api/company/staffing", body, headers=OK)
    assert status == 400 and json.loads(data)["error"]
    assert watchlist.read_text() == before


def test_the_endpoint_needs_the_token(watchlist, server):
    status, _ = request(server, "POST", "/api/company/staffing", {"company": "Globex", "staffing": True})
    assert status == 403 and "staffing_firms" not in watchlist.read_text()


def test_the_digest_says_so_for_a_new_job(watchlist, web, tmp_path):
    watchlist.write_text(watchlist.read_text() + "staffing_firms: [Initech]\n")
    cli.main(["-c", str(watchlist), "fetch"])
    out = tmp_path / "digest.md"
    cli.main(["-c", str(watchlist), "digest", "-o", str(out)])
    digest = out.read_text()
    assert f"**Staffing firm:** {STAFFING_WHY['marked']}" in digest.split("### [Staff Data Engineer")[1].split("###")[0]
    assert digest.count("**Staffing firm:**") == 1 and digest.count(STAFFING_WARNING) == 1


def test_show_and_company_say_so(marked, capsys):
    cli.main(["-c", str(marked), "show", "c1"])
    shown = capsys.readouterr().out
    assert f"Check: {STAFFING_WARNING}" in shown and f"{STAFFING_TAG}: {STAFFING_WHY['marked']}" in shown
    cli.main(["-c", str(marked), "show", "aaaa-1111"])
    assert STAFFING_TAG not in capsys.readouterr().out
    cli.main(["-c", str(marked), "company", "Initech"])
    assert f"{STAFFING_TAG}: {STAFFING_WHY['marked']}" in capsys.readouterr().out
    cli.main(["-c", str(marked), "company", "Initech", "--format", "json"])
    got = json.loads(capsys.readouterr().out)
    assert got["staffing"] == "marked" and {j["key"]: j["staffing"] for j in got["jobs"]}[INITECH] == "marked"
    cli.main(["-c", str(marked), "company", "Acme"])
    assert STAFFING_TAG not in capsys.readouterr().out


def test_comps_rows_and_text_carry_it(watchlist):
    cfg = with_lines(watchlist, "staffing_firms: [Acme Tech Group]\n")
    store = Store(cfg.state)
    try:
        for name, title, status in (("Acme Tech Group", "Platform Engineer", "interviewing"),
                                    ("Globex", "Data Lead", "screening")):
            store.add(name, title, status=status, applied="2026-10-01", location="Remote")
        v = comps.view(cfg, store)
        by = {o["company"]: o for o in v["opportunities"]}
        assert by["Acme Tech Group"]["staffing"] == "marked" and by["Globex"]["staffing"] is None
        assert f"staffing firm: {STAFFING_WARNING} ({STAFFING_WHY['marked']})" in comps.text(v)
    finally:
        store.close()


def test_a_marked_firm_is_never_watched_on_its_own(watchlist):
    cfg = with_lines(watchlist, "staffing_firms: [Umbrella]\nsuggestions:\n  never_watch: [Hooli]\n")
    mine = lambda name: suggest.Suggestion(name.lower(), name, None, jobs=[job(name)])  # noqa: E731
    assert suggest.unwatchable(cfg, mine("Umbrella LLC")) == "marked by you as a staffing firm"
    assert suggest.unwatchable(cfg, mine("Hooli")) == "on suggestions.never_watch"
    assert suggest.unwatchable(cfg, mine("Initech")) is None
    assert not suggest.worth_watching(cfg, mine("Umbrella LLC"))
