"""How long an interview lasts: read from the next step's words, carried with the application (`mark --length`, the
MCP tool's length), and used by the Interviews card, the details view and the calendar feed."""

from datetime import UTC, date, datetime, timedelta

import pytest

from jobwatch import cli, ics, interviews, rounds
from jobwatch import mcp_server as mcp
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.web import App

from .test_cli import run
from .test_mcp_tools import TOOLS

TODAY = date(2026, 10, 12)  # a Monday
NOW = datetime(2026, 10, 12, 9, 0, tzinfo=UTC)
INTRO = "Intro call with Pat, Fri 10/16 2:15 PM ET"  # 18:15 UTC, no length in its words


def job(company="Acme", title="Staff Engineer", id_="1"):
    return Job(source="manual", company=company.lower(), id=id_, title=title, url="", company_name=company)


def rec(next_step=INTRO, length=None, round="recruiter_screen"):
    return {"status": "interviewing", "next_step": next_step, "follow_up": None, "note": None, "round": round,
            "length": length}


def minutes(m):
    return (m.end - m.start) / timedelta(minutes=1)


@pytest.mark.parametrize("text, expected", [
    ("15-minute recruiter intro call", 15), ("intro call, 15 min", 15), ("15 mins with Pat", 15),
    ("30 minutes with the director", 30), ("1 hour panel", 60), ("1.5 hours onsite", 90), ("2 hrs", 120),
    ("45-MIN screen", 45),
    ("call Fri 10/16 2:15 PM ET", None), ("", None), (None, None),
    ("15 minutes or 30 minutes, to be settled", None),  # two different ones: not sure
    ("15 min call, 15 minutes", 15),  # the same one twice
    ("3m", None), ("2h", None),  # a bare letter after a number isn't a length in a step
    ("call 0 minutes", None), ("a 20 hour day", None),  # out of range
])
def test_a_length_stated_in_the_next_step(text, expected):
    assert rounds.stated_length(text) == expected


@pytest.mark.parametrize("given, stored", [
    ("15m", "15"), ("15", "15"), (15, "15"), (" 45 min ", "45"), ("30 minutes", "30"), ("1h", "60"),
    ("1 hour", "60"), ("1.5h", "90"), ("1h30m", "90"), ("1h 30m", "90"), ("1h30", "90"),
    ("90", "90"), ("", ""), ("  ", ""),
])
def test_a_length_as_given(given, stored):
    assert rounds.check_length(given) == stored


@pytest.mark.parametrize("bad", ["soon", "h", "0", "0m", "13h", "-5", "15x", "1h30x"])
def test_a_bad_length_is_refused(bad):
    with pytest.raises(ValueError, match="length must be"):
        rounds.check_length(bad)


def test_the_length_a_record_carries():
    assert rounds.length_of({"length": "15"}) == 15 and rounds.length_of({"length": 45}) == 45
    assert rounds.length_of({"length": None}) is None and rounds.length_of({}) is None
    assert rounds.length_of({"length": ""}) is None and rounds.length_of({"length": "x"}) is None


@pytest.mark.parametrize("text, expected", [
    ("30min Video Interview", 30), ("30min", 30), ("1 hour", 60), ("1-hour panel", 60), ("45 min", 45),
    ("30-minute call", 30), ("30 minute call", 30), ("30mins or so", 30),
    ("Video Interview", None), ("no length given", None),
])
def test_a_length_in_the_words_at_the_boundaries(text, expected):
    assert rounds.stated_length(text) == expected


@pytest.mark.parametrize("round_id, expected", [
    ("recruiter_screen", 30), ("informal", 30),
    ("hiring_manager", 60), ("technical", 60), ("system_design", 60), ("panel", 60), ("executive", 60),
    ("hr", 60), ("offer_call", 60), ("coding_assessment", 60), (None, 60), ("", 60), ("not_a_round", 60),
])
def test_the_default_length_depends_on_the_kind(round_id, expected):
    assert rounds.default_length(round_id) == expected


@pytest.mark.parametrize("round_id", list(rounds.ROUNDS))
def test_every_kind_of_meeting_ends_at_its_default(round_id):
    assert minutes(ics.meeting(INTRO, TODAY, round_id)) == rounds.default_length(round_id)
    assert minutes(ics.meeting("Call 2026-10-16 14:15 ET", TODAY, round_id)) == rounds.default_length(round_id)


def test_the_default_length_reads_the_words_when_there_is_no_round():
    assert rounds.default_length(None, "Recruiter screen Fri 10/16 2:15 PM ET") == 30
    assert rounds.default_length(None, "coffee chat Fri") == 30
    assert rounds.default_length(None, "Panel interview Fri") == 60
    assert rounds.default_length("panel", "intro call") == 60  # the round wins over the words
    assert minutes(ics.meeting("Recruiter screen Fri 10/16 2:15 PM ET", TODAY)) == 30
    assert minutes(ics.meeting("Recruiter screen 2026-10-16 14:15 ET", TODAY)) == 30  # an ISO time too
    assert minutes(ics.meeting("Panel interview Fri 10/16 2:15 PM ET", TODAY)) == 60


def test_a_meeting_with_no_length_lasts_what_its_kind_does():
    m = ics.meeting(INTRO, TODAY, "recruiter_screen")
    assert minutes(m) == 30 and m.start == datetime(2026, 10, 16, 18, 15, tzinfo=UTC)
    assert minutes(ics.meeting(INTRO, TODAY, "hiring_manager")) == 60


def test_a_length_in_the_words_beats_the_kind_default():
    assert minutes(ics.meeting("30min Video Interview Fri 10/16 2:15 PM ET", TODAY, "technical")) == 30
    assert minutes(ics.meeting("Intro call, 1 hour, Fri 10/16 2:15 PM ET", TODAY, "recruiter_screen")) == 60
    assert minutes(ics.meeting("Intro call, 45 min, Fri 10/16 2:15 PM ET", TODAY, "recruiter_screen")) == 45


def test_the_words_length_ends_the_meeting():
    m = ics.meeting("15-minute intro call with Pat, Fri 10/16 2:15 PM ET", TODAY)
    assert (minutes(m), m.end) == (15, datetime(2026, 10, 16, 18, 30, tzinfo=UTC))
    assert minutes(ics.meeting("Panel interview 1 hour, Fri 10/16 2:15 PM ET", TODAY)) == 60
    assert minutes(ics.meeting("Call 30 min 2026-10-16 14:15 ET", TODAY)) == 30  # an ISO time reads it too


def test_the_stored_length_wins_over_the_words_and_an_end_time_wins_over_both():
    assert minutes(ics.meeting(INTRO, TODAY, "recruiter_screen", 15)) == 15
    assert minutes(ics.meeting("30 minute chat, Fri 10/16 2:15 PM ET", TODAY, None, 15)) == 15
    assert minutes(ics.meeting("call Fri 10/16 2:15-3:00 PM ET", TODAY, None, 15)) == 45
    assert minutes(ics.meeting("call 2026-10-16 14:15 ET", TODAY, None, 20)) == 20


def test_a_step_with_two_meetings_gives_each_the_length():
    step = "Sync Fri 10/16 9:30 AM ET; final round Sun 10/18 5:00 PM ET"
    assert [minutes(m) for m in ics.meetings(step, TODAY, None, 25)] == [25, 25]
    step = "Sync 15 min Fri 10/16 9:30 AM ET; final round 2 hours Sun 10/18 5:00 PM ET"
    assert [minutes(m) for m in ics.meetings(step, TODAY)] == [15, 120]


def test_the_calendar_feed_ends_the_event_at_the_length():
    feed = ics.calendar([(job(), rec(length="15"))], today=TODAY, now=NOW).replace("\r\n ", "").split("\r\n")
    assert "DTSTART:20261016T181500Z" in feed and "DTEND:20261016T183000Z" in feed
    feed = ics.calendar([(job(), rec())], today=TODAY, now=NOW).replace("\r\n ", "").split("\r\n")
    assert "DTEND:20261016T184500Z" in feed  # a recruiter screen with no length: half an hour
    feed = ics.calendar([(job(), rec(round="hiring_manager"))], today=TODAY, now=NOW).replace("\r\n ", "").split("\r\n")
    assert "DTEND:20261016T191500Z" in feed  # any other kind: an hour
    feed = ics.calendar([(job(), rec("20-minute screen Fri 10/16 2:15 PM ET"))], today=TODAY, now=NOW)
    assert "DTEND:20261016T183500Z" in feed.replace("\r\n ", "").split("\r\n")


def test_the_card_and_the_details_view_end_at_the_length():
    [found] = interviews.upcoming([(job(), rec(length="15"))], TODAY)
    card = interviews.to_dict(found, None)
    assert (card["start"], card["end"], card["length"]) == ("2026-10-16T18:15:00+00:00",
                                                            "2026-10-16T18:30:00+00:00", 15)
    [plain] = interviews.upcoming([(job(), rec())], TODAY)
    plain = interviews.to_dict(plain, None)
    assert (plain["end"], plain["length"]) == ("2026-10-16T18:45:00+00:00", None)
    assert interviews.meeting_dict(INTRO, TODAY, "recruiter_screen", 15)["end"] == "2026-10-16T18:30:00+00:00"
    assert interviews.meeting_dict(INTRO, TODAY, "recruiter_screen")["end"] == "2026-10-16T18:45:00+00:00"
    assert interviews.meeting_dict(INTRO, TODAY, "technical")["end"] == "2026-10-16T19:15:00+00:00"


def test_the_store_keeps_and_clears_the_length(tmp_path):
    store = Store(tmp_path / "state.db")
    store.sync("lever", "globex", [Job(source="lever", company="globex", id="a", title="Engineer", url="")])
    assert store.find("a")[1]["length"] is None
    store.track("lever:globex:a", length="15m", next_step="call Pat")
    assert store.find("a")[1]["length"] == "15" and rounds.length_of(store.find("a")[1]) == 15
    store.track("lever:globex:a", next_step="call Pat Friday")  # None leaves it
    assert store.find("a")[1]["length"] == "15"
    with pytest.raises(ValueError, match="length must be"):
        store.track("lever:globex:a", length="soon")
    assert store.find("a")[1]["length"] == "15"
    store.track("lever:globex:a", length="")
    assert store.find("a")[1]["length"] is None


def test_an_older_state_file_gets_the_column(tmp_path):
    path = tmp_path / "state.db"
    store = Store(path)
    store.db.execute("ALTER TABLE jobs DROP COLUMN length")
    store.db.commit()
    store.close()
    assert "length" in {r["name"] for r in Store(path).db.execute("PRAGMA table_info(jobs)")}


def test_the_command_sets_the_length(watchlist, capsys):
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Umbrella", "Principal Engineer", "--next", INTRO, "--round", "recruiter_screen",
        "--length", "15m")
    store = Store(watchlist.parent / "state.db")
    assert store.find("principal-engineer")[1]["length"] == "15"
    run(capsys, *c, "mark", "principal-engineer", "--length", "1h")
    assert store.find("principal-engineer")[1]["length"] == "60"
    with pytest.raises(SystemExit, match="length must be"):
        cli.main([*c, "mark", "principal-engineer", "--length", "soon"])
    assert store.find("principal-engineer")[1]["length"] == "60"
    run(capsys, *c, "mark", "principal-engineer", "--length", "")
    assert store.find("principal-engineer")[1]["length"] is None


def test_mark_job_takes_a_length(watchlist, monkeypatch):
    monkeypatch.setattr(mcp, "_changed_since_start", lambda: None)
    monkeypatch.setenv("JOBWATCH_CONFIG", str(watchlist))
    mcp.add_application("Initech", "Field Engineer", status="interviewing")
    mcp.mark_job("initech", next_step=INTRO, round="recruiter_screen", length="15m")
    store = Store(watchlist.parent / "state.db")
    assert store.find("initech")[1]["length"] == "15"
    mcp.mark_job("initech", length="")
    assert store.find("initech")[1]["length"] is None
    assert "length" in TOOLS["mark_job"].input_schema["properties"]


def test_the_page_shows_the_length(watchlist, server):
    app = App(watchlist)
    soon = date.today() + timedelta(days=3)
    key = app.post_add({"company": "Acme", "title": "Staff Engineer", "status": "interviewing",
                        "next_step": f"Intro call {soon:%m/%d/%Y} 2:15 PM ET", "round": "recruiter_screen"})["key"]

    def shown():
        [card] = [i for i in app.get_interviews({})["interviews"] if i["key"] == key]
        end = app.get_job({"key": [key]})["meeting"]["end"]
        assert card["end"] == end
        return minutes_between(card["start"], card["end"]), card["length"]

    assert shown() == (30, None)  # nothing says: a recruiter screen's half hour
    app.post_track({"key": key, "length": "15m"})
    assert shown() == (15, 15) and app.get_job({"key": [key]})["length"] == 15
    app.post_track({"key": key, "length": ""})
    assert shown() == (30, None)
    app.post_track({"key": key, "round": "technical"})
    assert shown() == (60, None)  # any other kind: an hour


@pytest.mark.parametrize("round_id, words, stored", [
    ("recruiter_screen", "Call with Jack", 30),      # the bug: no length given kept 60 for a 30 minute booking
    ("informal", "Coffee with Jack", 30),
    ("hiring_manager", "Call with Jack", 60),
    ("panel", "Loop with Jack", 60),
    ("recruiter_screen", "1 hour call with Jack", 60),
    ("hiring_manager", "30min Video Interview with Jack", 30),
    ("recruiter_screen", "45 min call with Jack", 45),
])
def test_a_round_made_from_the_next_step_stores_the_kinds_default(watchlist, capsys, round_id, words, stored):
    soon = date.today() + timedelta(days=3)
    run(capsys, "-c", str(watchlist), "add", "Globex", "Support Engineer", "--next",
        f"{words} {soon:%m/%d/%Y} 12:30 PM ET", "--round", round_id)
    store = Store(watchlist.parent / "state.db")
    [made] = store.rounds_for([store.find("support-engineer")[0].key]).popitem()[1]
    assert (made["kind"], made["length"], made["source"]) == (round_id, stored, "next_step")


def minutes_between(start, end):
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)) / timedelta(minutes=1)
