"""Which prep sheet a round's button opens: the one written for that round (its date or its interviewer in the
sheet's name or title), else the one sheet left that is not for another day, else a menu of all of them. Never one
that is clearly for a different round. Made-up sheets only."""

import os
from datetime import date, timedelta

import pytest

from jobwatch import config, roundsheets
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
    assert vp["sheet"] is None and vp["sheet_menu"] is True  # clearly an old one: never opened silently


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
    vp, tl = pick(folder, [PANEL, VP], which=1)  # nothing left that isn't for the panel: a menu, not a guess
    assert (vp["sheet"], vp["sheet_menu"]) == (None, True)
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
