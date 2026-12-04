"""The morning brief (daybrief.py), its Kokoro voice (briefvoice.py, with a stand-in for the model) and the page's two
calls for them. Made-up data; nothing is synthesized and nothing reaches the network."""

import base64
import json
import subprocess
import sys
import types
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from jobwatch import briefvoice, config, daybrief, drill
from jobwatch.daybrief import Facts, Match, Meeting
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.watch import fetch_all
from jobwatch.web import ApiError, App

from .conftest import TOKEN, request

NOW = datetime(2026, 12, 7, 8, 30).astimezone()
TODAY = NOW.date()


def said(facts) -> list[str]:
    return [s["text"] for s in daybrief.write(facts)]


def test_a_brief_with_nothing_yet_says_where_to_start():
    got = daybrief.write(Facts(NOW))
    assert [s["part"] for s in got] == ["hello", "jobs", "bye"]
    assert got[0]["text"] == "Good morning! Here's your brief for Monday, December 7."
    assert got[1]["text"] == ("No open matches on Today right now. Press Check for new jobs, and I'll have more to "
                              "tell you.")
    assert got[2]["text"] in daybrief.CLOSERS


@pytest.mark.parametrize("hour, hello", [(5, "morning"), (12, "afternoon"), (16, "afternoon"), (17, "evening")])
def test_the_greeting_follows_the_clock(hour, hello):
    assert said(Facts(NOW.replace(hour=hour)))[0].startswith(f"Good {hello}!")


def full() -> Facts:
    return Facts(
        NOW,
        meetings=(Meeting("Globex", TODAY, datetime(2026, 12, 7, 14, 30), "Hiring manager"),
                  Meeting("Acme", TODAY, datetime(2026, 12, 7, 10), "Recruiter screen", True),
                  Meeting("Initech", TODAY + timedelta(days=3), None, None)),
        due=("Umbrella", "Hooli", "Umbrella", "Initech", "Globex"),
        applications=9,
        new=(Match("Platform Engineer ($130K - $145K)", "Initech", 88),
             Match("Staff Engineer - $140,000+", "Hooli", 81),
             Match("Data Engineer | Remote | USD 120,000", "Umbrella"), Match("Fourth Engineer", "Acme", 60)),
        queued=4)


def test_a_full_brief_says_what_matters_in_order_and_never_pay():
    got = daybrief.write(full())
    lines = [s["text"] for s in got]
    parts = [s["part"] for s in got]
    assert parts == sorted(parts, key=["hello", "interviews", "followups", "jobs", "queue", "bye"].index)
    assert "You have 2 interviews today." in lines
    first, second = lines.index("A recruiter screen with Acme, at 10 AM."), lines.index(
        "A hiring manager interview with Globex, at 2:30 PM.")
    assert first < second                                                            # in the day's order
    assert "5 follow-ups are due: Umbrella, Hooli, Initech and 1 more." in lines
    assert "4 new matches in the last day. Here are the top 3." in lines or "4 new matches in the last day." in lines
    assert "First, Platform Engineer at Initech, a fit of 88 out of 100." in lines
    everything = " ".join(lines)
    assert not any(sign in everything for sign in ("$", "USD", "130", "145", "140,000", "120,000"))
    assert "Fourth Engineer" not in everything
    assert len(everything.split()) <= daybrief.WORDS                                 # about 45 seconds


def test_a_long_brief_lets_the_least_needed_lines_go_first():
    long = Facts(NOW, meetings=tuple(Meeting("Globex International Consolidated Holdings", TODAY,
                                             datetime(2026, 12, 7, 9 + i), "Panel / onsite loop") for i in range(4)),
                 due=("Umbrella Worldwide Research Group",), applications=3,
                 new=tuple(Match("Senior Staff Platform Reliability Engineer", "Initech Systems of North America", 90)
                           for _ in range(3)), queued=7)
    lines = said(long)
    assert not any("waiting in your queue" in line for line in lines)
    assert sum("Initech" in line for line in lines) == 2
    assert lines[-1] in daybrief.CLOSERS


@pytest.mark.parametrize("facts, line", [
    (Facts(NOW, meetings=(Meeting("Hooli", TODAY + timedelta(days=1), datetime(2026, 12, 8, 13), "System design"),),
           applications=1),
     "Nothing on the calendar today. Next up is a system design interview with Hooli, tomorrow at 1 PM."),
    (Facts(NOW, meetings=(Meeting("Hooli", TODAY, None, None, True),), applications=1),
     "A call with Hooli, with no time set yet."),
    (Facts(NOW, applications=2), "No follow-ups are due today."),
    (Facts(NOW, applications=2), "No interviews on the calendar this week."),
    (Facts(NOW, best=Match("Data Engineer", "Acme", 77)),
     "Your best open match is still Data Engineer at Acme, a fit of 77 out of 100."),
    (Facts(NOW, new=(Match("Data Engineer", "Acme"),)), "It's Data Engineer at Acme."),
    (Facts(NOW, queued=1), "1 job is waiting in your queue."),
    (Facts(NOW, older=7), "No matches posted in the last 7 days. Widen Posted within on Today to see older ones."),
])
def test_the_lines_for_a_quieter_day(facts, line):
    assert line in said(facts)


@pytest.mark.parametrize("text, plain", [
    ("Engineer $90,000 - $110,000", "Engineer"),
    ("Engineer (up to $130k)", "Engineer"),
    ("Engineer, 110K-130K", "Engineer"),
    ("Engineer - EUR 90.000 per year", "Engineer"),
    ("Engineer, £600/day", "Engineer"),
    ("Contract engineer 70-80/hr", "Contract engineer"),
    ("Python 3 Engineer II", "Python 3 Engineer II"),
    ("Engineer, Level 5 (2027 start)", "Engineer, Level 5 (2027 start)"),
])
def test_figures_that_read_as_pay_are_taken_out(text, plain):
    assert daybrief.no_pay(text) == plain


@pytest.mark.parametrize("title, spoken", [
    ("Senior Engineer (Remote) - Platform", "Senior Engineer, Platform"),
    ("Engineer / Architect", "Engineer or Architect"),
    ("$120K", "a role"),
    ("Principal Software Engineer, Developer Experience and Internal Tools Platform Group",
     "Principal Software Engineer"),
])
def test_a_title_as_it_is_said(title, spoken):
    assert daybrief.spoken_title(title) == spoken


def fetched(path) -> tuple:
    cfg = config.load(path)
    store = Store(cfg.state)
    fetch_all(cfg, store)
    return cfg, store


def kept(store) -> list[tuple]:
    return [tuple(r) for r in store.db.execute("SELECT * FROM jobs ORDER BY key")]


def test_the_facts_come_from_the_same_applications_and_matches_the_page_shows(watchlist, web):
    cfg, store = fetched(watchlist)
    try:
        rows = {j.display_company: j.key for j, _ in store.jobs()}
        acme, globex = rows["Acme"], next(k for c, k in rows.items() if c.lower() == "globex")
        acted_on = store.find(acme)[0].title
        soon = date.today() + timedelta(days=2)
        store.set_status([acme], "interviewing")
        store.track(acme, next_step=f"Interview {soon.month}/{soon.day} 2:00 PM, base $130,000",
                    note="They said the band tops out at $140,000", round="hiring_manager")
        store.set_status([globex], "screening")                          # in touch: a follow-up can be due
        store.track(globex, follow_up=date.today().isoformat())
        before = kept(store)
        facts = daybrief.facts(cfg, store)
        lines = said(facts)
        assert kept(store) == before                                                 # reading it changes nothing
    finally:
        store.close()
    assert [m.company for m in facts.meetings] == ["Acme"] and facts.applications == 2
    everything = " ".join(lines)
    assert "a hiring manager interview with Acme" in everything
    assert "1 follow-up is due" in everything and "lobex" in everything
    assert "130" not in everything and "140" not in everything and "band" not in everything
    assert Match(acted_on, "Acme") not in [Match(m.title, m.company) for m in facts.new]   # no longer a new match


def test_jobs_only_posted_within_keeps_off_today_are_said_to_be_there(watchlist, web, monkeypatch):
    cfg, store = fetched(watchlist)
    try:
        monkeypatch.setattr(Job, "age_days", lambda self, *_: 2)
        fresh = daybrief.facts(cfg, store)
        assert fresh.best and fresh.older == 0                                   # something is open on Today
        monkeypatch.setattr(Job, "age_days", lambda self, *_: cfg.today_posted + 3)
        old = daybrief.facts(cfg, store)
        assert old.best is None and old.new == () and old.older == cfg.today_posted
        assert any("Widen Posted within" in line for line in said(old))
    finally:
        store.close()


def test_a_meeting_that_is_over_is_not_read(watchlist, web):
    cfg, store = fetched(watchlist)
    try:
        key = store.jobs()[0][0].key
        day = date.today()
        store.set_status([key], "interviewing")
        store.track(key, next_step=f"Recruiter screen {day.month}/{day.day} 9:00 AM")
        later = datetime.now().replace(hour=23, minute=0)
        assert daybrief.facts(cfg, store, later).meetings == ()
        early = datetime.now().replace(hour=7, minute=0)
        assert len(daybrief.facts(cfg, store, early).meetings) == 1
    finally:
        store.close()


def test_the_same_words_keep_the_same_id():
    a = daybrief.write(Facts(NOW))
    assert daybrief.brief_id(a) == daybrief.brief_id(list(a))
    assert daybrief.brief_id(a) != daybrief.brief_id(daybrief.write(Facts(NOW, queued=2)))


# -- the page's calls ------------------------------------------------------------------------------------------------

def test_the_brief_says_who_will_read_it(watchlist, web, monkeypatch):
    app = App(watchlist)
    monkeypatch.setattr(briefvoice, "available", lambda: False)
    got = app.get_brief({})
    assert got["voice"] is None and got["voice_name"] is None and got["sentences"][0]["part"] == "hello"
    with pytest.raises(ApiError) as refused:
        app.post_brief_audio({"id": got["id"]})
    assert refused.value.status == 409
    monkeypatch.setattr(briefvoice, "available", lambda: True)
    assert app.get_brief({})["voice"] == "kokoro"


def test_the_audio_is_made_once_for_the_brief_shown(watchlist, web, monkeypatch):
    made = []

    def speak(texts, folder):
        made.append((list(texts), folder))
        return [f"wav {i}".encode() for i in range(len(texts))]
    monkeypatch.setattr(briefvoice, "available", lambda: True)
    monkeypatch.setattr(briefvoice, "speak", speak)
    app = App(watchlist)
    got = app.get_brief({})
    first = app.post_brief_audio({"id": got["id"]})
    assert app.post_brief_audio({"id": got["id"]}) == first and len(made) == 1
    assert made[0][0] == [s["text"] for s in got["sentences"]]
    assert made[0][1] == config.load(watchlist).state.parent                       # nothing outside the data folder
    assert [base64.b64decode(c) for c in first["clips"]] == [f"wav {i}".encode() for i in range(len(made[0][0]))]
    with pytest.raises(ApiError) as gone:
        app.post_brief_audio({"id": "not-one-it-gave"})
    assert gone.value.status == 404


def test_a_voice_that_fails_is_said_in_plain_words(watchlist, web, monkeypatch):
    def speak(texts, folder):
        raise briefvoice.VoiceFailed("out of memory")
    monkeypatch.setattr(briefvoice, "available", lambda: True)
    monkeypatch.setattr(briefvoice, "speak", speak)
    app = App(watchlist)
    with pytest.raises(ApiError, match="Kokoro couldn't make the voice: out of memory") as failed:
        app.post_brief_audio({"id": app.get_brief({})["id"]})
    assert failed.value.status == 503


def test_the_brief_over_http(server, monkeypatch):
    monkeypatch.setattr(briefvoice, "available", lambda: False)
    ok = {"X-Jobwatch-Token": TOKEN}
    assert request(server, "GET", "/api/brief")[0] == 403
    status, data = request(server, "GET", "/api/brief", headers=ok)
    assert status == 200 and json.loads(data)["sentences"]
    status, data = request(server, "POST", "/api/brief/audio", {"id": json.loads(data)["id"]}, headers=ok)
    assert status == 409 and "Kokoro" in json.loads(data)["error"]


# -- Kokoro, in its own process ---------------------------------------------------------------------------------------

def child(results):
    """A stand-in for subprocess.run: each call takes the next of `results` ("ok", or the error it prints)."""
    calls = []

    def run(command, input, capture_output, text, timeout, env):
        calls.append({"command": command, "offline": env.get("HF_HUB_OFFLINE"), "folder": Path(command[-1])})
        result = results[len(calls) - 1]
        if result == "slow":
            raise subprocess.TimeoutExpired(command, timeout)
        if result != "ok":
            return subprocess.CompletedProcess(command, 1, "", f"Traceback\n{result}\n")
        for i, line in enumerate(json.loads(input)):
            Path(command[-1], f"{i}.wav").write_bytes(line.encode())
        return subprocess.CompletedProcess(command, 0, "", "")
    run.calls = calls
    return run


def test_the_voice_runs_offline_in_a_folder_of_the_data_folder_and_leaves_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    run = child(["ok"])
    assert briefvoice.speak(["Hello.", "Bye."], tmp_path, run) == [b"Hello.", b"Bye."]
    [call] = run.calls
    assert call["command"][:3] == [sys.executable, "-m", "jobwatch.briefvoice"]
    assert call["offline"] == "1" and call["folder"].parent == tmp_path
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("base, named", [("/usr/local", True), ("/jobwatch/.venv", False)])
def test_the_voice_is_told_the_environment_jobwatch_runs_in(tmp_path, monkeypatch, base, named):
    """Kokoro's first run installs its English dictionary with uv, which wants the environment named."""
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    monkeypatch.setattr(sys, "prefix", "/jobwatch/.venv")
    monkeypatch.setattr(sys, "base_prefix", base)
    seen = []

    def run(command, input, capture_output, text, timeout, env):
        seen.append(env.get("VIRTUAL_ENV"))
        Path(command[-1], "0.wav").write_bytes(b"x")
        return subprocess.CompletedProcess(command, 0, "", "")
    briefvoice.speak(["Hi."], tmp_path, run)
    assert seen == ["/jobwatch/.venv" if named else None]


def test_the_first_time_it_may_download_the_voice(tmp_path, monkeypatch):
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    run = child(["LocalEntryNotFoundError", "ok"])
    assert briefvoice.speak(["Hi."], tmp_path, run) == [b"Hi."]
    assert [c["offline"] for c in run.calls] == ["1", None]


@pytest.mark.parametrize("results, why", [(["no disk", "no network"], "no network"), (["slow"], "longer than")])
def test_a_voice_that_cannot_be_made_says_why_and_leaves_nothing(tmp_path, results, why):
    with pytest.raises(briefvoice.VoiceFailed, match=why):
        briefvoice.speak(["Hi."], tmp_path, child(results))
    assert list(tmp_path.iterdir()) == []


def test_the_child_process_speaks_each_sentence_in_the_drill_videos_way(tmp_path, monkeypatch):
    built = {}

    class Voice:
        def __init__(self, voice, speed, phonetic):
            built.update(voice=voice, speed=speed, phonetic=phonetic)

        def synthesize(self, text, path):
            Path(path).write_text(text)
    monkeypatch.setitem(sys.modules, "slidecast", types.SimpleNamespace(MLXKokoroTTS=Voice))
    monkeypatch.setattr(sys, "stdin", types.SimpleNamespace(read=lambda: json.dumps(["One.", "Two."])))
    briefvoice.main([str(tmp_path)])
    assert built == {"voice": briefvoice.VOICE, "speed": 1.0, "phonetic": drill.SAY}
    assert [(tmp_path / f"{i}.wav").read_text() for i in range(2)] == ["One.", "Two."]


def test_kokoro_is_only_on_a_mac_with_apple_silicon_and_its_packages(monkeypatch):
    monkeypatch.setattr(briefvoice.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(briefvoice.sys, "platform", "darwin")
    monkeypatch.setattr(briefvoice.platform, "machine", lambda: "arm64")
    assert briefvoice.available()
    monkeypatch.setattr(briefvoice.importlib.util, "find_spec", lambda name: None)
    assert not briefvoice.available()
    monkeypatch.setattr(briefvoice.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(briefvoice.sys, "platform", "linux")
    assert not briefvoice.available()
