"""Which prep sheet a round opens: the one written for that round (its date, its interviewer or its kind in the
sheet's name or title), else the one sheet left that is not another round's, else a menu of those that could be. Never
one that is clearly for a different round: then the round says it has none. Made-up sheets only."""

import os
from datetime import date, datetime, timedelta

import pytest

from jobwatch import config, rounds, roundsheets
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.web import App

NOW = 1_800_000_000  # sheets' ages are counted back from this


def job():
    return Job(source="manual", company="initech", id="field-engineer", title="Field Engineer", url="",
               company_name="Initech")


def make(folder, name, title=None, age=0, head=""):
    """A sheet in the folder, `age` seconds older than NOW; a sheet with no title has its name read as words."""
    head = head or (f"<title>{title}</title>" if title else "")
    (folder / name).write_text(f"<html><head>{head}</head><body>prep</body></html>")
    os.utime(folder / name, (NOW - age,) * 2)


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "prep").mkdir()
    return tmp_path / "prep"


def rnd(day, who="", state="next", kind="executive"):
    return {"id": 1, "day": day, "who": who, "state": state, "kind": kind}


def pick(folder, items, rec=None, which=0):
    """The round `which`'s fields after the sheets are matched."""
    tl = {"items": [dict(i) for i in items]}
    roundsheets.round_sheets(folder, job(), rec or {"note": None, "next_step": None}, tl)
    return tl["items"][which], tl


PANEL = rnd("2026-11-30", "Dana Lee", "done", "panel")
VP = rnd("2026-12-07", "Sam Ortiz")


def test_each_round_gets_the_sheet_written_for_its_date(folder):
    make(folder, "initech-panel.html", "Initech Panel Interview, Mon 11/30", age=1000)
    make(folder, "initech-vp.html", "Initech SR VP Round, Mon 12/7", age=2000)  # the older file, but for this round
    vp, tl = pick(folder, [PANEL, VP], which=1)
    assert (vp["sheet"], vp["sheet_title"], vp["sheet_menu"]) == (
        "initech-vp.html", "Initech SR VP Round, Mon 12/7", False)
    assert "date" in vp["sheet_why"]
    done = tl["items"][0]  # a done round prefers the sheet of its own date too
    assert (done["sheet"], done["sheet_menu"]) == ("initech-panel.html", False)


@pytest.mark.parametrize("text", ["12/7", "12/07/2026", "Dec 7", "December 7th", "7 Dec", "2026-12-07",
                                  "Mon 12/7, 3 PM"])
def test_a_date_is_read_in_any_common_form(folder, text):
    make(folder, "initech-a.html", f"Initech round {text}", age=1)
    make(folder, "initech-b.html", "Initech round 11/30", age=2)
    vp, _ = pick(folder, [VP])
    assert vp["sheet"] == "initech-a.html"


def test_a_date_in_the_file_name_counts(folder):
    make(folder, "initech-vp-2026-12-07.html", age=1)
    make(folder, "initech-panel-11-30.html", age=2)
    make(folder, "initech-31245-notes.html", age=0)  # a req number is not a date
    items, tl = pick(folder, [PANEL, VP], which=1)
    assert items["sheet"] == "initech-vp-2026-12-07.html" and tl["items"][0]["sheet"] == "initech-panel-11-30.html"


def test_a_date_with_another_year_is_another_day(folder):
    make(folder, "initech-old.html", "Initech VP round 12/7/2025", age=1)
    vp, _ = pick(folder, [VP])
    assert (vp["sheet"], vp["sheet_menu"], vp["sheet_missing"]) == (None, False, True)  # an old one: never opened
    assert [c["name"] for c in vp["sheet_earlier"]] == ["initech-old.html"]
    assert vp["sheet_earlier_label"] == "Other sheets"  # no round has been held yet, so nothing is "earlier"


def test_the_interviewer_picks_the_sheet_when_no_title_has_the_date(folder):
    make(folder, "initech-sam.html", "Initech: call with Sam Ortiz", age=5000)
    make(folder, "initech-dana.html", "Initech: call with Dana Lee", age=0)
    vp, _ = pick(folder, [VP])
    assert (vp["sheet"], vp["sheet_menu"]) == ("initech-sam.html", False) and "who the round is with" in vp["sheet_why"]


def test_a_sheet_for_an_earlier_date_is_never_opened_for_a_later_round(folder):
    make(folder, "initech-panel.html", "Initech Panel Interview, Mon 11/30", age=0)
    make(folder, "initech-notes.html", "Initech notes", age=100)
    vp, _ = pick(folder, [PANEL, VP], which=1)  # the undated one is the only sheet that isn't for another day
    assert (vp["sheet"], vp["sheet_menu"]) == ("initech-notes.html", False)
    only_panel = folder / "initech-notes.html"
    only_panel.unlink()
    vp, tl = pick(folder, [PANEL, VP], which=1)  # nothing left that isn't for the panel: it has none
    assert (vp["sheet"], vp["sheet_menu"], vp["sheet_missing"], vp["sheet_choices"]) == (None, False, True, [])
    assert [c["name"] for c in vp["sheet_earlier"]] == ["initech-panel.html"]
    assert vp["sheet_earlier_label"] == "Earlier sheets"
    assert [c["name"] for c in tl["sheet_choices"]] == ["initech-panel.html"]


def test_two_sheets_of_the_same_day_are_told_apart_by_who_else_a_menu(folder):
    make(folder, "initech-am.html", "Initech VP round 12/7 with Sam Ortiz", age=1)
    make(folder, "initech-pm.html", "Initech VP round 12/7 with Dana Lee", age=2)
    vp, _ = pick(folder, [VP])
    assert vp["sheet"] == "initech-am.html"  # the date ties, the interviewer settles it
    vp, tl = pick(folder, [rnd("2026-12-07", "")])
    assert (vp["sheet"], vp["sheet_menu"]) == (None, True)  # nothing settles it
    assert [c["name"] for c in tl["sheet_choices"]] == ["initech-am.html", "initech-pm.html"]  # newest first


def test_with_no_date_in_any_title_several_sheets_make_a_menu(folder):
    make(folder, "initech-a.html", "Initech prep A", age=30)
    make(folder, "initech-b.html", "Initech prep B", age=10)
    vp, tl = pick(folder, [VP])
    assert (vp["sheet"], vp["sheet_menu"]) == (None, True)
    assert [(c["name"], c["title"]) for c in tl["sheet_choices"]] == [("initech-b.html", "Initech prep B"),
                                                                       ("initech-a.html", "Initech prep A")]
    assert all(c["modified"] for c in tl["sheet_choices"])


def test_the_sheet_the_note_names_settles_the_next_round_when_nothing_else_does(folder):
    make(folder, "initech-a.html", "Initech prep A", age=30)
    make(folder, "initech-b.html", "Initech prep B", age=10)
    vp, _ = pick(folder, [VP], rec={"note": "Prep sheet: prep/initech-a.html", "next_step": None})
    assert (vp["sheet"], vp["sheet_menu"]) == ("initech-a.html", False)
    later = rnd("2026-12-14", state="scheduled")  # a later round isn't the one the note is about: no button
    later_item, _ = pick(folder, [VP, later], rec={"note": "Prep sheet: prep/initech-a.html"}, which=1)
    assert (later_item["sheet"], later_item["sheet_menu"]) == (None, False)


def test_a_single_sheet_is_the_next_rounds_and_none_means_no_button(folder):
    make(folder, "initech-only.html", "Initech prep")
    vp, tl = pick(folder, [VP])
    assert (vp["sheet"], vp["sheet_menu"]) == ("initech-only.html", False)
    (folder / "initech-only.html").unlink()
    vp, tl = pick(folder, [VP])
    assert (vp["sheet"], vp["sheet_menu"], tl["sheet_choices"]) == (None, False, [])
    vp, _ = pick(None, [VP])
    assert (vp["sheet"], vp["sheet_menu"]) == (None, False)


def test_a_done_round_with_nothing_matching_has_no_button(folder):
    make(folder, "initech-a.html", "Initech prep A", age=30)
    make(folder, "initech-b.html", "Initech prep B", age=10)
    done, _ = pick(folder, [PANEL, VP])
    assert (done["sheet"], done["sheet_menu"]) == (None, False)


def test_only_the_applications_own_sheets_count(folder):
    make(folder, "initech-31245-pat.html", "Initech, other opening", age=1)
    make(folder, "globex-vp.html", "Globex VP round 12/7", age=0)
    make(folder, "initech-playlist.html", "Initech clips", age=2,
         head='<meta name="jobwatch-prep-role" content="playlist">')
    make(folder, "initech-vp.html", "Initech VP round 12/7", age=3)
    other = Job(source="manual", company="initech", id="field-engineer-40125", title="Field Engineer (Job 40125)",
                url="", company_name="Initech")
    tl = {"items": [VP]}
    roundsheets.round_sheets(folder, other, {"note": None}, tl)
    assert tl["items"][0]["sheet"] == "initech-vp.html"
    # not Globex's, a playlist, or opening 31245's
    assert [c["name"] for c in tl["sheet_choices"]] == ["initech-vp.html"]


def test_a_round_with_no_day_matches_by_who_and_stays_off_other_rounds_dates(folder):
    make(folder, "initech-panel.html", "Initech Panel Interview, Mon 11/30", age=0)
    make(folder, "initech-vp.html", "Initech VP round with Sam Ortiz", age=5)
    undated = rnd(None, "Sam Ortiz")
    item, _ = pick(folder, [PANEL, undated], which=1)
    assert item["sheet"] == "initech-vp.html"


HM = {**rnd("2026-11-20", "Pat Kim", "done", "hiring_manager"), "time": "10:00"}
EXEC = rnd("2026-12-07", "Sam Ortiz (Executive Director, Field Operations), Lee Chan coordinating")
OLD = NOW - int(datetime(2026, 11, 1).timestamp())  # the age of a sheet last changed before the done rounds


def test_a_new_round_never_starts_with_the_last_rounds_sheet(folder):
    make(folder, "initech-hm.html", "Initech 4411: Hiring Manager Call with Pat", age=OLD)
    for note in (None, "2026-11-18: Prep sheet: prep/initech-hm.html"):  # a label the stage has since moved past
        got, tl = pick(folder, [HM, EXEC], rec={"note": note, "next_step": None}, which=1)
        assert (got["sheet"], got["sheet_menu"], got["sheet_missing"]) == (None, False, True)
        assert [c["name"] for c in got["sheet_earlier"]] == ["initech-hm.html"]
        assert got["sheet_hint"] == {"file": "initech-sam.html",
                                     "title": f"Initech: {rounds.label('executive')} with Sam Ortiz, 12/7"}
        assert tl["items"][0]["sheet"] == "initech-hm.html"  # still the done round's own
    make(folder, "initech-sam.html", got["sheet_hint"]["title"])  # saved as the hint says: it is the round's
    got, _ = pick(folder, [HM, EXEC], rec={"note": "Prep sheet: prep/initech-hm.html"}, which=1)
    assert got["sheet"] == "initech-sam.html" and [c["name"] for c in got["sheet_earlier"]] == ["initech-hm.html"]
    assert got["sheet_hint"] is None and got["sheet_missing"] is False


def test_a_recruiters_old_screen_sheet_is_not_for_checking_in_with_them_later(folder):
    """ "Check in with Pat" after the later rounds: Pat's first screen sheet is not the one to start with."""
    make(folder, "initech-pat-screen.html", "Initech screen with Pat Kim", age=OLD)
    got, _ = pick(folder, [HM | {"who": "Lee Chan"}, rnd(None, "Pat", kind="")], which=1)
    assert got["sheet"] is None and [c["name"] for c in got["sheet_earlier"]] == ["initech-pat-screen.html"]


@pytest.mark.parametrize("kind, title", [
    ("executive", "Initech VP round"), ("executive", "Initech: chat with the SVP"), ("panel", "Initech onsite loop"),
    ("system_design", "Initech System Design"), ("coding_assessment", "Initech CoderPad round"),
    ("technical", "Initech coding round"), ("hiring_manager", "Initech HM call"),
    ("recruiter_screen", "Initech phone screen")])
def test_the_rounds_kind_picks_its_sheet(folder, kind, title):
    make(folder, "initech-notes.html", "Initech notes", age=1)
    make(folder, "initech-x.html", title, age=2)
    got, _ = pick(folder, [rnd("2026-12-07", kind=kind)])
    assert got["sheet"] == "initech-x.html" and "kind of round" in got["sheet_why"]


def test_a_title_in_a_persons_role_or_the_jobs_name_says_no_kind():
    assert roundsheets.kinds_in("Initech: call with Sam (Executive Director)") == frozenset()
    assert roundsheets.kinds_in("Initech Technical Program Manager notes", "initech-technical-program-manager",
                                ("Technical Program Manager", "Initech")) == frozenset()
    assert roundsheets.kinds_in("Initech notes", "initech-vp") == {"executive"}


def test_role_words_and_coordinators_name_nobody():
    assert roundsheets.names_in("Sam Ortiz (Executive Director, Field Operations), Lee Chan coordinating") == [
        "sam", "ortiz"]
    assert roundsheets.names_in("Sam Ortiz - Director, Lee Chan - scheduling") == ["sam", "ortiz"]
    assert roundsheets.names_in("the hiring panel") == []


def test_a_sheet_untouched_since_an_earlier_round_is_that_rounds_unless_the_next_step_names_it(folder):
    make(folder, "initech-notes.html", "Initech notes", age=OLD)
    got, _ = pick(folder, [HM, VP], which=1)
    assert (got["sheet"], got["sheet_missing"]) == (None, True)
    step = {"note": None, "next_step": "Round with Sam 12/7. Prep sheet: prep/initech-notes.html"}
    got, _ = pick(folder, [HM, VP], rec=step, which=1)
    assert got["sheet"] == "initech-notes.html" and "next step" in got["sheet_why"]
    make(folder, "initech-notes.html", "Initech notes")  # changed since the earlier round: it can be this one's
    got, _ = pick(folder, [HM, VP], which=1)
    assert got["sheet"] == "initech-notes.html"


def test_the_command_line_says_which_sheet_each_round_ahead_gets(folder):
    make(folder, "initech-hm.html", "Initech: Hiring Manager Call with Pat", age=OLD)
    _, tl = pick(folder, [{**HM, "number": 1}, {**VP, "number": 2}])
    said = "\n".join(roundsheets.lines(tl))
    assert "Prep sheet for round 2: none yet. Save one as initech-sam.html" in said
    assert "Earlier sheets: initech-hm.html" in said and "round 1" not in said
    make(folder, "initech-vp.html", "Initech VP round 12/7")
    _, tl = pick(folder, [{**HM, "number": 1}, {**VP, "number": 2}])
    assert "Prep sheet for round 2: initech-vp.html (" in "\n".join(roundsheets.lines(tl))


def test_the_interviews_tab_and_details_start_with_the_coming_rounds_sheet(watchlist, tmp_path, web):
    folder = tmp_path / "prep"
    folder.mkdir()
    watchlist.write_text(watchlist.read_text() + "prep:\n  sheets: prep\n")
    first, second = date.today() - timedelta(days=10), date.today() + timedelta(days=5)
    make(folder, "initech-hm.html", "Initech: Hiring Manager Call with Pat")
    long_ago = datetime.combine(first - timedelta(days=3), datetime.min.time()).timestamp()
    os.utime(folder / "initech-hm.html", (long_ago,) * 2)
    app = App(watchlist)
    key = app.post_add({"company": "Initech", "title": "Field Engineer", "status": "interviewing",
                        "next_step": f"Interview with Sam {second:%m/%d} 3:00 PM",
                        "note": "Prep sheet: prep/initech-hm.html"})["key"]
    store = Store(config.load(watchlist).state)
    store.add_round(key, kind="hiring_manager", day=first.isoformat(), who="Pat Kim", state="done")
    store.add_round(key, kind="executive", day=second.isoformat(), time="15:00", who="Sam Ortiz")
    store.close()
    [card] = app.get_interviews({})["interviews"]
    for got in (card, app.get_job({"key": [key]})):
        assert (got["sheet"], got["sheets"], got["sheet_missing"]) == (None, [], True)
        assert [c["name"] for c in got["sheet_earlier"]] == ["initech-hm.html"]
        assert got["sheet_hint"]["file"] == "initech-sam.html"
    assert app.get_applications({})["applications"][0]["card"]["prep"]["missing"] is True
    make(folder, "initech-vp.html", "Initech: VP round with Sam Ortiz")
    [card] = app.get_interviews({})["interviews"]
    for got in (card, app.get_job({"key": [key]})):
        assert (got["sheet"], got["sheets"]) == ("initech-vp.html", ["initech-vp.html"])
        assert got["sheet_title"] == "Initech: VP round with Sam Ortiz"


def test_the_details_payload_carries_each_rounds_sheet(watchlist, tmp_path, web):
    folder = tmp_path / "prep"
    folder.mkdir()
    watchlist.write_text(watchlist.read_text() + "prep:\n  sheets: prep\n")
    today = date.today()
    first, second = today - timedelta(days=2), today + timedelta(days=5)
    make(folder, "initech-panel.html", f"Initech Panel Interview, {first.month}/{first.day}", age=1000)
    make(folder, "initech-vp.html", f"Initech VP Round with Sam Ortiz, {second.month}/{second.day}", age=2000)
    app = App(watchlist)
    key = app.post_add({"company": "Initech", "title": "Field Engineer", "status": "interviewing"})["key"]
    store = Store(config.load(watchlist).state)
    store.add_round(key, kind="panel", day=first.isoformat(), who="Dana Lee", state="done")
    store.add_round(key, kind="executive", day=second.isoformat(), time="15:00", who="Sam Ortiz")
    store.close()
    items = app.get_job({"key": [key]})["rounds"]["items"]
    assert [(r["sheet"], r["sheet_menu"]) for r in items] == [("initech-panel.html", False), ("initech-vp.html", False)]
    assert items[1]["sheet_title"].startswith("Initech VP Round with Sam Ortiz")
