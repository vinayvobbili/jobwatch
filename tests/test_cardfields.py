"""The fields on an application card (cardfields.py): Next event (what, when, how, who), With, Prep, Previous round,
Follow up, Pay, each left out when it has no data, built from the structured rounds and never from the free text; and
the note splitter (notelog.py) behind the Notes dialog: a dated timeline, newest first, every character kept."""

from datetime import date, datetime

import pytest

from jobwatch import cardfields, notelog, timeline
from jobwatch.contacts import Contacts

TODAY = date(2026, 12, 2)
NOW = datetime(2026, 12, 2, 9, 0)  # timeline.build reads the clock for "held"


def tl_of(rec, stored=(), text=None):
    return timeline.build(rec, list(stored), text, TODAY, NOW)


def rec(status="interviewing", **kw):
    return {"status": status, "next_step": None, "follow_up": None, "round": None, "length": None, "note": None, **kw}


def rnd(kind="panel", state="scheduled", day="2026-12-07", time="15:00", **kw):
    return {"id": 1, "kind": kind, "state": state, "day": day, "time": time, "length": 45, "who": "", "mode": "",
            "outcome": "", "note": "", "source": "you", **kw}


def build(r, stored=(), follow="", sheet=None, comp=None, posted=None):
    return cardfields.build(r, tl_of(r, stored), follow, TODAY, sheet, comp, posted, ("Initech",))


def test_a_scheduled_round_is_the_next_event_with_what_when_how_and_who():
    got = build(rec(), [rnd(who="Dana Lee (SVP Engineering), Sam Ortiz", mode="Zoom")])
    assert got["event"] == {"what": "Panel / onsite loop", "day": "2026-12-07", "time": "15:00", "length": 45,
                            "how": "Zoom", "kind": "panel", "final": False}
    assert [(p["name"], p["role"]) for p in got["with"]] == [("Dana Lee", "SVP Engineering"), ("Sam Ortiz", "")]
    assert got["step"] == ""  # the structured round says it all


def test_the_final_badge_comes_from_the_flag_not_from_the_words():
    words = rec(next_step="FINAL round with the CEO")
    assert build(words, [rnd()])["event"]["final"] is False  # the step says final; the round is not flagged
    assert build(rec(), [rnd(final=1)])["event"]["final"] is True


def test_an_undated_round_is_still_the_event_with_no_day():
    got = build(rec(), [rnd(day=None, time="", kind="executive")])
    assert got["event"]["what"] == "VP / exec round" and got["event"]["day"] is None


def test_only_free_text_shows_as_a_next_step_line_and_nothing_is_parsed_out_of_it():
    got = build(rec(next_step="Waiting to hear from the recruiter"))
    assert got["event"] is None and got["step"] == "Waiting to hear from the recruiter"
    assert got["with"] == [] and got["prep"] is None


def test_a_prep_instruction_in_the_next_step_is_the_prep_note_not_a_next_step():
    got = build(rec(next_step="Prepare a 10 minute system design walk-through"), [rnd()])
    assert got["prep"] == {"sheet": None, "title": None, "why": "", "choices": [],
                           "note": "Prepare a 10 minute system design walk-through"}
    assert got["step"] == ""


def test_the_prep_sheet_joins_the_prep_note():
    got = build(rec(next_step="Review the team's roadmap post"), [rnd()],
                sheet={"sheet": "initech-platform.html", "sheet_title": "Initech: Platform"})
    assert got["prep"] == {"sheet": "initech-platform.html", "title": "Initech: Platform", "why": "", "choices": [],
                           "note": "Review the team's roadmap post"}
    assert build(rec(), [rnd()], sheet={"sheet": "a.html", "sheet_title": None})["prep"]["note"] == ""


def test_a_menu_of_sheets_is_a_prep_field_with_no_sheet_picked():
    choices = [{"name": "b.html", "title": "Initech prep B", "modified": "2026-12-01"},
               {"name": "a.html", "title": "Initech prep A", "modified": "2026-11-20"}]
    got = build(rec(), [rnd()], sheet={"sheet": None, "sheet_title": None, "sheet_choices": choices})
    assert got["prep"]["sheet"] is None and got["prep"]["choices"] == choices and "prep" in got["fields"]
    assert build(rec("rejected"), [rnd()], sheet={"sheet_choices": choices})["prep"] is None  # nothing on an ended card


def test_the_previous_round_is_the_latest_done_one_with_its_outcome():
    done = [rnd("recruiter_screen", "done", "2026-11-12", "10:00", outcome="Went well"),
            rnd("hiring_manager", "done", "2026-11-20", "11:00", outcome="Strong; asked about scale"),
            rnd()]
    got = build(rec(), done)
    assert got["last"] == {"what": "Hiring manager", "day": "2026-11-20", "outcome": "Strong; asked about scale"}
    assert build(rec(), [rnd("technical", "done", "2026-11-20", "11:00")])["last"]["outcome"] == ""
    assert build(rec(), [rnd()])["last"] is None


def test_a_long_outcome_is_cut_to_a_few_words():
    got = build(rec(), [rnd("technical", "done", "2026-11-20", outcome="word " * 60)])
    assert len(got["last"]["outcome"]) <= cardfields.OUTCOME_MAX and got["last"]["outcome"].endswith("…")


def test_the_follow_up_field_follows_its_kind():
    base = rec(follow_up="2026-12-14")
    assert build(base, follow="plain")["follow"] == {"kind": "plain", "day": "2026-12-14",
                                                     "text": "Follow up Dec 14 · in 12 days"}
    assert build(base, [rnd()], follow="after_round")["follow"]["text"] == "Follow up Dec 14 · after the round"
    assert build(rec(follow_up="2026-12-03"), [rnd()], follow="hidden")["follow"] is None
    assert build(rec(), follow="")["follow"] is None


# -- With: one person per line, each with a LinkedIn link

def person(text):
    got = cardfields.parse_person(text)
    return got["name"], got["role"], got["tag"]


def test_one_name_is_a_name():
    assert person("Dana Lee") == ("Dana Lee", "", "")
    assert person("  Mary-Jane  O'Neil ") == ("Mary-Jane O'Neil", "", "")
    assert person("Jean de la Cruz") == ("Jean de la Cruz", "", "")


def test_two_names_are_two_people():
    assert cardfields.people("Dana Lee, Sam Ortiz") == ["Dana Lee", "Sam Ortiz"]
    assert cardfields.people("Dana Lee and Sam Ortiz") == ["Dana Lee", "Sam Ortiz"]
    assert cardfields.people("Dana Lee & Sam Ortiz; Pat Kim") == ["Dana Lee", "Sam Ortiz", "Pat Kim"]
    assert cardfields.people("Dana Lee (VP, Data and Ops), Sam Ortiz") == ["Dana Lee (VP, Data and Ops)", "Sam Ortiz"]


def test_a_role_in_parentheses_is_the_role():
    assert person("Morgan Hale (SR VP)") == ("Morgan Hale", "SR VP", "")
    assert person("Dana Lee (VP, Data and Ops)") == ("Dana Lee", "VP, Data and Ops", "")


def test_a_trailing_word_is_a_tag():
    assert person("Casey Whitman coordinating") == ("Casey Whitman", "", "coordinating")
    assert person("Casey Whitman - coordinating") == ("Casey Whitman", "", "coordinating")
    assert person("Casey Whitman · scheduling the loop") == ("Casey Whitman", "", "scheduling the loop")
    assert person("Casey Whitman (Recruiter) coordinating") == ("Casey Whitman", "Recruiter", "coordinating")


def test_a_lone_lowercase_word_after_a_comma_tags_the_person_before_it():
    got = cardfields.who_list("Casey Whitman, coordinating, Sam Ortiz", ("Initech",), None)
    assert [(p["name"], p["tag"]) for p in got] == [("Casey Whitman", "coordinating"), ("Sam Ortiz", "")]


@pytest.mark.parametrize("text", ["the hiring panel", "TBD", "Pat", "HR team", "Dana Lee (SVP",
                                  "3 people from product"])
def test_text_that_is_not_a_name_stays_as_it_was_written(text):
    got = cardfields.parse_person(text)
    assert got["name"] is None and got["text"] == text.strip()
    shown = cardfields.who_list(text, ("Initech",), None)[0]
    assert shown["kind"] is None and shown["url"] is None and shown["text"] == text.strip()


def known(*people):
    return Contacts([], None, (), None, (), list(people))


def test_a_known_profile_is_linked_straight_to_and_anything_else_to_a_search():
    pals = known({"name": "Dana Lee", "company": "Initech, Inc.", "url": "https://www.linkedin.com/in/dana-lee"},
                 {"name": "Sam Ortiz", "company": "Globex", "url": "https://www.linkedin.com/in/sam-ortiz"},
                 {"name": "Pat Kim", "company": "Initech", "url": ""})
    got = cardfields.who_list("Dana Lee (SVP), Sam Ortiz, Pat Kim, Ana Ruiz", ("Initech",), pals)
    assert [(p["name"], p["kind"]) for p in got] == [
        ("Dana Lee", "profile"), ("Sam Ortiz", "search"), ("Pat Kim", "search"), ("Ana Ruiz", "search")]
    assert got[0]["url"] == "https://www.linkedin.com/in/dana-lee"  # Sam is a Globex connection, not an Initech one
    assert got[1]["url"] == "https://www.linkedin.com/search/results/people/?keywords=Sam%20Ortiz%20Initech"


def test_two_known_profiles_of_one_name_are_not_guessed_between():
    pals = known({"name": "Dana Lee", "company": "Initech", "url": "https://www.linkedin.com/in/dana-lee"},
                 {"name": "Dana Lee", "company": "Initech", "url": "https://www.linkedin.com/in/dana-lee-2"})
    assert cardfields.who_list("Dana Lee", ("Initech",), pals)[0]["kind"] == "search"


# -- Pay: one fact a line, by the year

def keys(lines):
    return [line["key"] for line in lines]


def test_only_a_published_band_is_one_line():
    got = cardfields.pay_lines(None, (150000, 180000, "$150K–$180K"))
    assert [(x["key"], x["label"], x["text"]) for x in got] == [("published", "Published", "$150K–$180K")]
    assert got[0]["bold"] is False


def test_told_and_asked_are_lines_and_a_part_with_no_figure_is_not():
    comp = {"base": "165-195K", "asked": "$190K", "offered": "", "bonus": "", "note": "x"}
    got = cardfields.pay_lines(comp, None)
    assert [(x["key"], x["text"]) for x in got] == [("told", "$165K–$195K"), ("asked", "$190K")]
    assert keys(cardfields.pay_lines({"asked": "top of the band, flexible"}, None)) == []  # words only: nothing shown


def test_equity_bonus_and_sign_on_are_by_the_year_with_a_total_a_year():
    comp = {"base": "$180K", "bonus": "7% target paid twice a year", "signon": "$15K",
            "equity": "1000 ISO at 10 strike + 2000 RSU; secondary 20/share", "asked": "$190K", "offered": "$150K"}
    got = cardfields.pay_lines(comp, (150000, 190000, "$150K–$190K"))
    assert keys(got) == ["published", "told", "asked", "offered", "base", "bonus", "equity", "signon", "total"]
    by = {x["key"]: x for x in got}
    assert by["offered"]["text"] == "$150K" and by["base"]["text"] == "$150K"  # the year is built on the offer
    assert by["bonus"]["text"] == "$10.5K (7% target)"
    assert by["equity"]["text"] == "$12.5K" and by["equity"]["label"] == "Equity a year"
    assert by["signon"]["text"] == "$15K" and by["signon"]["label"] == "One-time sign-on"
    assert by["total"]["text"] == "$173K" and by["total"]["bold"] is True and by["total"]["label"] == "Total a year"
    assert not any(x["bold"] for x in got if x["key"] != "total")
    assert "over 4 years" in by["equity"]["tip"]  # how it was worked out stays on hover; the card never says it


def test_a_base_alone_has_no_by_the_year_lines_and_no_total():
    assert keys(cardfields.pay_lines({"base": "$180K"}, (150000, 190000, "$150K–$190K"))) == ["published", "told"]
    assert keys(cardfields.pay_lines({"base": "$180K", "bonus": "10%"}, None)) == ["told", "base", "bonus", "total"]
    assert keys(cardfields.pay_lines({"signon": "$10K"}, (150000, 190000, "$150K–$190K"))) == [
        "published", "base", "signon"]  # no total: only the base is known a year


def test_a_part_that_cannot_be_valued_shows_nothing():
    comp = {"base": "$180K", "equity": "2000 RSU", "bonus": "performance based"}  # no share price; no figure
    assert keys(cardfields.pay_lines(comp, None)) == ["told"]


def test_nothing_known_is_no_lines():
    assert cardfields.pay_lines(None, None) == [] and cardfields.pay_lines({}, (None, None, "")) == []


def test_the_card_carries_the_pay_lines_and_the_people():
    got = build(rec(), [rnd(who="Dana Lee")], comp={"base": "$180K", "bonus": "10%"},
                posted=(150000, 190000, "$150K–$190K"))
    assert keys(got["pay"]) == ["published", "told", "base", "bonus", "total"]
    assert got["with"][0]["name"] == "Dana Lee" and got["with"][0]["kind"] == "search"
    assert build(rec())["pay"] == []


def test_no_data_at_all_is_an_empty_card():
    got = build(rec("applied"))
    assert got == {"event": None, "step": "", "with": [], "prep": None, "last": None, "follow": None, "pay": [],
                   "fields": []}


def test_an_ended_application_has_no_event_but_keeps_its_previous_round():
    stored = [rnd("technical", "done", "2026-11-20", outcome="Not moving forward"), rnd()]
    got = build(rec("rejected", next_step="call Dana"), stored)
    assert got["event"] is None and got["step"] == "" and got["with"] == []
    assert got["last"]["what"] == "Tech interview"


def test_the_present_fields_in_card_order():
    got = build(rec(next_step="Prepare slides", follow_up="2026-12-14"),
                [rnd("recruiter_screen", "done", "2026-11-12", outcome="Went well"), rnd(who="Dana Lee")],
                follow="after_round", comp={"asked": "$190K"})
    assert got["fields"] == ["with", "prep", "last", "follow", "pay"]


# -- the notes dialog: a dated timeline, newest first

def test_dated_entries_split_newest_first():
    note = "2026-11-12: Applied through the site. 2026-11-20: Recruiter screen done, went well. 2026-12-01: Panel set."
    got = notelog.entries(note)
    assert [e["day"] for e in got] == ["2026-12-01", "2026-11-20", "2026-11-12"]
    assert got[0] == {"day": "2026-12-01", "label": "2026-12-01", "text": "Panel set."}


def test_month_day_prefixes_are_entries_too_and_keep_their_own_label():
    note = "11/12: applied\n11/20: screen done. 12/1: panel booked"
    got = notelog.entries(note)
    assert [(e["day"], e["label"], e["text"]) for e in got] == [
        ("", "12/1", "panel booked"), ("", "11/20", "screen done."), ("", "11/12", "applied")]


def test_mixed_prefixes_and_undated_leading_text():
    note = "Referred by a friend at Globex. 2026-11-12: applied. 11/20: screen done"
    got = notelog.entries(note)
    assert [e["label"] for e in got] == ["11/20", "2026-11-12", ""]
    assert got[-1]["text"] == "Referred by a friend at Globex." and got[-1]["day"] == ""


def test_a_note_with_no_dates_is_one_undated_entry():
    assert notelog.entries("Just a thought.\nOn two lines.") == [
        {"day": "", "label": "", "text": "Just a thought.\nOn two lines."}]
    assert notelog.entries("") == [] and notelog.entries(None) == [] and notelog.entries("  \n ") == []


def test_a_date_in_the_middle_of_a_sentence_is_not_an_entry():
    note = "2026-11-12: moved the call from 11/20 to 11/21: fine"
    got = notelog.entries(note)
    assert len(got) == 1 and got[0]["text"] == "moved the call from 11/20 to 11/21: fine"


@pytest.mark.parametrize("note", [
    "2026-11-12: a 2026-11-20: b\n\nloose line\n12/1: c",
    "x 11/2: y. 11/3: z  tail",
    "2026-11-12:no space after the colon 2026-11-13: ok",
    "unicode ✓ 2026-11-12: café — naïve",
])
def test_nothing_is_lost_or_reordered(note):
    got = notelog.entries(note)
    rebuilt = " ".join(f"{e['label']}: {e['text']}" if e["label"] else e["text"] for e in reversed(got))
    assert "".join(rebuilt.split()) == "".join(note.split())
    assert notelog.count(note) == sum(1 for e in got if e["label"])
