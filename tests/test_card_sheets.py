"""The Prep field of an application card shows the sheet written for the card's NEXT round (the round the Next event
block shows), picked by the same rule as the round's own button (roundsheets), not the application's one main sheet.
A menu of the sheets when nothing tells them apart; the main sheet when no round is ahead; nothing, rather than a
sheet written for another day. Made-up sheets only."""

# ruff: noqa: F811  (a test's `folder` argument is the fixture imported from test_round_sheets)
from datetime import date, datetime, timedelta

from jobwatch import cardfields, config, roundsheets, timeline
from jobwatch.store import Store
from jobwatch.web import App

from .test_round_sheets import folder, job, make  # noqa: F401 (fixtures and helpers)

TODAY = date(2026, 12, 2)
NOW = datetime(2026, 12, 2, 9, 0)
REC = {"status": "interviewing", "note": None, "next_step": None, "follow_up": None, "round": None, "length": None}


def stored(*rounds):
    """Rounds as the store keeps them: (kind, state, day, who)."""
    return [{"id": n, "kind": kind, "state": state, "day": day, "time": "15:00", "length": 45, "who": who, "mode": "",
             "outcome": "", "note": "", "source": "you"} for n, (kind, state, day, who) in enumerate(rounds, 1)]


PANEL = ("panel", "done", "2026-11-30", "Dana Lee")
VP = ("executive", "scheduled", "2026-12-07", "Sam Ortiz")


def card_sheet(folder, *rounds, rec=None):
    rec = rec or REC
    return roundsheets.for_card(folder, job(), rec, timeline.build(rec, stored(*rounds), None, TODAY, NOW))


def test_the_vp_round_sheet_is_shown_not_the_newer_panel_sheet(folder):
    make(folder, "initech-panel.html", "Initech Panel Interview, Mon 11/30", age=0)  # the newest: the main sheet
    make(folder, "initech-vp.html", "Initech SR VP Round with Sam Ortiz, Mon 12/7", age=5000)
    got = card_sheet(folder, PANEL, VP)
    assert (got["sheet"], got["sheet_title"], got["sheet_choices"]) == (
        "initech-vp.html", "Initech SR VP Round with Sam Ortiz, Mon 12/7", [])
    assert "date" in got["sheet_why"]


def test_two_sheets_with_nothing_to_tell_them_apart_are_a_menu_newest_first(folder):
    make(folder, "initech-a.html", "Initech prep, first pass", age=300)
    make(folder, "initech-b.html", "Initech prep, second pass", age=10)
    got = card_sheet(folder, PANEL, VP)
    assert got["sheet"] is None
    assert [(c["name"], c["title"]) for c in got["sheet_choices"]] == [
        ("initech-b.html", "Initech prep, second pass"), ("initech-a.html", "Initech prep, first pass")]
    assert all(c["modified"] for c in got["sheet_choices"])


def test_a_single_undated_sheet_is_the_next_rounds(folder):
    make(folder, "initech-only.html", "Initech prep")
    got = card_sheet(folder, PANEL, VP)
    assert (got["sheet"], got["sheet_choices"]) == ("initech-only.html", [])


def test_no_sheets_means_nothing(folder):
    got = card_sheet(folder, PANEL, VP)
    assert (got["sheet"], got["sheet_choices"], got["sheet_earlier"]) == (None, [], [])
    tl = timeline.build(REC, stored(PANEL, VP), None, TODAY, NOW)
    assert cardfields.build(REC, tl, "", TODAY, got)["prep"] is None  # no sheets at all: no Prep field to nag with
    assert card_sheet(None, PANEL, VP)["sheet"] is None


def test_a_sheet_dated_for_the_earlier_round_alone_is_never_shown_for_the_next(folder):
    make(folder, "initech-panel.html", "Initech Panel Interview, Mon 11/30")
    got = card_sheet(folder, PANEL, VP)
    assert (got["sheet"], got["sheet_choices"]) == (None, [])  # not the wrong sheet, and not a menu of one
    tl = timeline.build(REC, stored(PANEL, VP), None, TODAY, NOW)
    prep = cardfields.build(REC, tl, "", TODAY, got)["prep"]
    assert (prep["sheet"], prep["missing"], prep["earlier_label"]) == (None, True, "Earlier sheets")
    assert [c["name"] for c in prep["earlier"]] == ["initech-panel.html"]
    assert prep["hint"]["file"] == "initech-sam.html"


def test_two_sheets_of_the_same_day_are_told_apart_by_the_interviewer_else_a_menu(folder):
    make(folder, "initech-am.html", "Initech VP round 12/7 with Sam Ortiz", age=1)
    make(folder, "initech-pm.html", "Initech VP round 12/7 with Dana Lee", age=2)
    assert card_sheet(folder, PANEL, VP)["sheet"] == "initech-am.html"
    nobody = ("executive", "scheduled", "2026-12-07", "")
    got = card_sheet(folder, PANEL, nobody)
    assert got["sheet"] is None and [c["name"] for c in got["sheet_choices"]] == ["initech-am.html", "initech-pm.html"]


def test_the_sheet_the_note_names_settles_it_when_nothing_else_does(folder):
    make(folder, "initech-a.html", "Initech prep A", age=30)
    make(folder, "initech-b.html", "Initech prep B", age=10)
    got = card_sheet(folder, PANEL, VP, rec={**REC, "note": "Prep sheet: prep/initech-a.html"})
    assert (got["sheet"], got["sheet_choices"]) == ("initech-a.html", [])


def test_with_no_round_ahead_the_applications_main_sheet_shows_as_before(folder):
    make(folder, "initech-panel.html", "Initech Panel Interview, Mon 11/30", age=0)
    make(folder, "initech-vp.html", "Initech SR VP Round, Mon 12/7", age=500)
    for rounds in ((), (PANEL,)):
        got = card_sheet(folder, *rounds)
        assert (got["sheet"], got["sheet_choices"]) == ("initech-panel.html", [])  # the newest, as sheet_fields picks


def test_the_list_response_carries_the_next_rounds_sheet_and_the_menu_for_every_card(watchlist, tmp_path, web):
    folder = tmp_path / "prep"
    folder.mkdir()
    watchlist.write_text(watchlist.read_text() + "prep:\n  sheets: prep\n")
    first, second = date.today() - timedelta(days=2), date.today() + timedelta(days=5)
    make(folder, "initech-panel.html", f"Initech Panel Interview, {first.month}/{first.day}", age=1000)
    make(folder, "initech-vp.html", f"Initech VP Round with Sam Ortiz, {second.month}/{second.day}", age=2000)
    make(folder, "globex-a.html", "Globex prep, first pass", age=1000)
    make(folder, "globex-b.html", "Globex prep, second pass", age=10)
    app = App(watchlist)
    initech = app.post_add({"company": "Initech", "title": "Field Engineer", "status": "interviewing"})["key"]
    globex = app.post_add({"company": "Globex", "title": "Data Analyst", "status": "interviewing"})["key"]
    store = Store(config.load(watchlist).state)
    store.add_round(initech, kind="panel", day=first.isoformat(), who="Dana Lee", state="done")
    store.add_round(initech, kind="executive", day=second.isoformat(), time="15:00", who="Sam Ortiz")
    store.add_round(globex, kind="technical", day=second.isoformat(), time="10:00")
    store.close()
    cards = {a["key"]: a["card"] for a in app.get_applications({})["applications"]}
    prep = cards[initech]["prep"]
    assert (prep["sheet"], prep["choices"]) == ("initech-vp.html", [])
    assert prep["title"].startswith("Initech VP Round with Sam Ortiz")
    menu = cards[globex]["prep"]
    assert menu["sheet"] is None and [c["title"] for c in menu["choices"]] == [
        "Globex prep, second pass", "Globex prep, first pass"]
    assert "prep" in cards[globex]["fields"]
