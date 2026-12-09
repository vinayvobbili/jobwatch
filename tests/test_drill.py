"""Drill videos: the cards a prep sheet gives, and the slides and lines that would go to slidecast."""

import base64
import importlib.machinery
import re
import sys
import types

import pytest

from jobwatch import cli, drill, rehearse
from jobwatch.prep import Sheet
from jobwatch.stories import Story

PAGE = """<!doctype html><html><head><title>Initech: interview prep</title></head><body>
<h1>Initech: interview prep</h1>
<table><tr><th>Question</th><th>Answer (say this)</th></tr>
<tr><td>Why one queue per region?</td><td>"Latency. Each region drains its own queue, so one slow region can't hold
the rest back. We tested it with a replay."<br><span class="muted">Source: the design doc.</span></td></tr>
<tr><td>How did you test it?</td><td>"Unit tests locally, then a replay of a day's traffic."</td></tr>
</table>
<table><tr><th>Step</th><th>What</th></tr><tr><td>S1</td><td>Fetch</td></tr></table>
<table><tr><th>Question</th><th>Answer</th></tr>
<tr><td>How did you test it?</td><td>A second answer to the same question.</td></tr>
<tr><td>No answer here?</td><td></td></tr>
</table></body></html>"""

SPOKEN = """<html><head><title>Globex: technical</title></head><body>
<div class="keep"><h3 class="q">1. "Walk me through the queue split." (their big project)</h3>
<div class="say"><p>"We split one queue into one per region.</p>
<p>So a slow region can't hold the rest back."</p>
<p class="muted">Numbers are on the last page.</p></div></div>
<h3 class="q">"What are you looking for in pay?"</h3>
<div class="say"><p>"Around the midpoint of the range."</p>
<p>If they push: "I'd like the market rate for the grade."</p></div>
<h3 class="q">"Tell me about a time you changed your mind."</h3>
<div class="say"><p>"When <span class="fill">[the moment]</span> happened, I changed course.</p></div>
<h3 class="q">If there's live coding</h3><ul><li>talk while you type</li></ul>
<h2>Design question</h2><div class="say"><p>"An answer with no question heading."</p></div>
<h3>How did you test it?</h3><div class="say"><p>Not a question heading: left for the tables.</p></div>
</body></html>"""

STORY = Story("queue-split", "Split the job queue", "Split one job queue into one per region.",
              "Two regions shared a worker pool.", "Late jobs went from 40 a day to 3", ("Python",))


def sheet(**kw):
    return Sheet(key="k", company="Initech", title="Staff Engineer", status="interviewing", **kw)


def test_an_answer_is_shown_in_full_in_pages_of_whole_sentences():
    assert drill.pages("Latency first. Each region drains its own queue, so one slow region can't hold it.") == [
        ["Latency first.", "Each region drains its own queue, so one slow region can't hold it."]]
    long = " ".join(["Five words in this sentence."] * 15)  # 75 words
    assert [len(p) for p in drill.pages(long)] == [12, 3]
    assert drill.pages(" ".join(["word"] * 80)) == [[" ".join(["word"] * 80)]]  # one long sentence, one page


def test_page_cards_come_from_question_and_answer_tables():
    title, cards = drill.from_page(PAGE)
    assert title == "Initech: interview prep"
    assert [c.question for c in cards] == ["Why one queue per region?", "How did you test it?"]
    first = cards[0]
    assert first.answer == ("Latency. Each region drains its own queue, so one slow region can't hold the rest back. "
                            "We tested it with a replay.")
    assert "Source" not in first.answer  # muted asides are not what you'd say
    assert cards[1].answer == "Unit tests locally, then a replay of a day's traffic."  # the first answer is kept


def test_page_cards_come_from_question_headings_and_their_say_blocks():
    title, cards = drill.from_page(SPOKEN)
    assert title == "Globex: technical"
    assert [(c.question, c.answer) for c in cards] == [
        # the quoted question only; the paragraphs joined, quote marks and muted asides dropped
        ("Walk me through the queue split.",
         "We split one queue into one per region. So a slow region can't hold the rest back."),
        ("What are you looking for in pay?", "Around the midpoint of the range.")]  # not the follow-up line
    # a paragraph with a blank to fill in isn't said, a heading with no say block takes no later answer, and
    # only question headings (class="q") ask
    _, both = drill.from_page(PAGE.replace("</body>", SPOKEN.split("<body>")[1].split("</body>")[0] + "</body>"))
    assert len(both) == 4  # the tables' cards first, then the spoken ones


def test_coaching_notes_are_shown_and_never_spoken():
    said = "We split one queue into one per region, so a slow region waits alone."
    rows = {"Why?": f'"{said}" Then stop and let them lead.', "How?": f"{said} If he asks about cost, give a range.",
            "When?": f'"{said}" Do not claim the idea.'}
    page = ("<table><tr><th>Question</th><th>Answer</th></tr>"
            + "".join(f"<tr><td>{q}</td><td>{a}</td></tr>" for q, a in rows.items()) + "</table>"
            f'<h3 class="q">Where?</h3><div class="say"><p>"{said}"</p><p>Keep in mind she likes it short.</p></div>')
    cards = drill.from_page(page)[1]
    assert [c.answer for c in cards] == [said] * 4
    assert [c.note.split()[0] for c in cards] == ["Then", "If", "Do", "Keep"]
    voiced = [s for s in drill.segments(cards, "Initech", pause=0) if s.voice]
    assert not any(c.note in s.line for c in cards for s in voiced)
    assert all(any(c.note in s.html for s in voiced) for c in cards)
    assert rehearse.page_data(rehearse.build("Initech", cards))["cards"][0]["n"] == cards[0].note
    plain = f'"{said} Then stop the old worker. If they are slow, we wait."'
    assert drill.from_page(page.replace(rows["Why?"], plain))[1][0].note == ""


def test_sheet_cards_use_practised_answers_then_drafts_with_their_stories():
    s = sheet(practised=[{"question": "Tell me about yourself.", "improved": "I build queues. I like it."}],
              drafted=[{"question": "A time you cut latency?", "probes": "", "kind": "need", "no_story": False,
                        "stories": [{"id": "queue-split", "title": "Split the job queue"}],
                        "outline": ["One queue per region", "Replay tested"], "angle": ""},
                       {"question": "Kubernetes at scale?", "probes": "", "kind": "need", "no_story": True,
                        "stories": [], "outline": [], "angle": "Say what's closest."},
                       {"question": "Tell me about yourself.", "probes": "", "kind": "need", "no_story": False,
                        "stories": [], "outline": ["A drafted version"], "angle": ""}])
    cards = drill.from_sheet(s, [STORY])
    assert [c.question for c in cards] == ["Tell me about yourself.", "A time you cut latency?"]
    assert cards[0].answer == "I build queues. I like it."
    assert cards[1].answer == ("One queue per region. Replay tested. Split one job queue into one per region. "
                               "The hard part: Two regions shared a worker pool. Late jobs went from 40 a day to 3.")


def test_a_sheet_without_answers_gives_no_cards():
    assert drill.from_sheet(sheet(expect=["Why this company?"]), []) == []


def test_segments_ask_hold_then_answer_in_two_voices():
    cards = [drill.Card("Why <queues>?", "Latency."), drill.Card("Tested?", "Yes.")]
    segs = drill.segments(cards, "Initech", pause=60)
    assert len(segs) == 1 + 3 * 2
    q, hold, answer = segs[1:4]
    assert (q.voice, q.line) == (drill.INTERVIEWER, "Why <queues>?")
    assert "Why &lt;queues&gt;?" in q.html and "<queues>" not in q.html
    assert (hold.voice, hold.line, hold.hold) == ("", "", 60)
    assert "Answer out loud" in hold.html and "60 seconds" in hold.html
    assert (answer.voice, answer.line) == (drill.ANSWERER, "Latency.")
    assert "<li>Latency.</li>" in answer.html
    assert f"--a:{drill.THEMES[1][0]}" in q.html and f"--a:{drill.THEMES[2][0]}" in segs[4].html  # own colours


def test_pictures_in_a_row_are_carried_onto_its_answer_slides(tmp_path):
    (tmp_path / "shots").mkdir()
    (tmp_path / "shots" / "ledger.png").write_bytes(b"\x89PNG fake ledger")
    (tmp_path / "shots" / "totals.png").write_bytes(b"\x89PNG fake totals")
    page = ("<table><tr><th>Question</th><th>Answer</th></tr><tr><td>Walk me through the ledger.</td>"
            "<td>It has two columns. <img src='shots/ledger.png'><img src='shots/totals.png'>"
            "<span class='muted'><img src='shots/ignored.png'></span><img src='https://example.com/x.png'></td></tr>"
            "<tr><td>And the rest?</td><td>No picture.</td></tr></table>")
    _, cards = drill.from_page(page, tmp_path)
    assert [len(c.images) for c in cards] == [2, 0]
    assert cards[0].images[0] == "data:image/png;base64," + base64.b64encode(b"\x89PNG fake ledger").decode()
    assert cards[0].answer == "It has two columns."  # the picture is not text
    segs = drill.segments(cards, "Initech", pause=0)
    shown, plain = segs[2], segs[4]
    assert shown.html.count("<img src='data:image/png;base64,") == 2 and "card wide" in shown.html
    assert "<img" not in plain.html and "card wide" not in plain.html
    assert shown.line == "It has two columns."  # what's said doesn't change


def test_a_picture_that_is_missing_says_where_it_looked(tmp_path):
    page = ("<table><tr><th>Question</th><th>Answer</th></tr>"
            "<tr><td>Q?</td><td>A. <img src='nope.png'></td></tr></table>")
    with pytest.raises(SystemExit, match=r"nope\.png"):
        drill.from_page(page, tmp_path)


def test_pictures_are_found_in_the_working_folder_by_default(tmp_path, monkeypatch):
    (tmp_path / "a.png").write_bytes(b"x")
    monkeypatch.chdir(tmp_path)
    _, cards = drill.from_page("<table><tr><th>Question</th><th>Answer</th></tr>"
                               "<tr><td>Q?</td><td>A. <img src='a.png'></td></tr></table>")
    assert len(cards[0].images) == 1


def test_a_long_answer_turns_the_page_as_its_read():
    answer = " ".join(f"Sentence {n} has exactly six words." for n in range(1, 13))  # 72 words: 10, then 2
    segs = drill.segments([drill.Card("Q?", answer)], "T", pause=0)[2:]
    assert [s.voice for s in segs] == [drill.ANSWERER] * 2
    assert " ".join(s.line for s in segs) == answer  # all of it is said, and shown while it's said
    assert all(f"<li>{x}</li>" in s.html for s in segs for x in drill.pages(s.line)[0])
    assert "answer · 1 of 2" in segs[0].html and "answer · 2 of 2" in segs[1].html
    assert (segs[0].tail, segs[1].tail) == (drill.BETWEEN, drill.TAIL)  # a short beat at the turn, not a pause


@pytest.mark.parametrize("theme, mac, said", [
    ("system", "Dark\n", "dark"), ("system", "", "light"), ("system", "Light", "light"),
    ("light", "Dark", "light"), ("dark", "", "dark"),
])
def test_the_theme_follows_the_macs_appearance_unless_chosen(theme, mac, said):
    assert drill.resolve_theme(theme, read=lambda: mac) == said


def test_an_unknown_theme_is_refused():
    with pytest.raises(ValueError):
        drill.resolve_theme("sepia", read=lambda: "")


def test_dark_slides_use_the_sheets_dark_palette_and_light_ones_do_not():
    cards = [drill.Card("Q?", "A.")]
    dark = drill.segments(cards, "T", pause=0, theme="dark")
    light = drill.segments(cards, "T", pause=0, theme="light")
    assert all("#0b0d17" in s.html and "#e8eaf4" in s.html for s in dark)
    assert [s.html for s in drill.segments(cards, "T", pause=0)] == [s.html for s in dark]  # dark is the default
    assert not any("#0b0d17" in s.html for s in light)


def test_no_pause_is_a_quick_review():
    segs = drill.segments([drill.Card("Q?", "A.")], "T", pause=0)
    assert [s.voice for s in segs] == [drill.INTERVIEWER, drill.INTERVIEWER, drill.ANSWERER]
    assert "quick review" in segs[0].line


class FakeTTS:
    def __init__(self, **kw):
        self.voice, self.said, self.kw = "", [], kw

    def synthesize(self, text, out_path):
        self.said.append((self.voice, text))
        return 1.0


def test_voices_switch_on_each_lines_tag():
    tts = FakeTTS()
    voices = drill.Voices(tts)
    voices.synthesize("[am_michael] Why queues?", "a.wav")
    voices.synthesize("[af_heart] Latency.", "b.wav")
    assert tts.said == [("am_michael", "Why queues?"), ("af_heart", "Latency.")]


def say(line):
    for pattern, repl in drill.SAY.items():
        line = re.sub(pattern, repl, line)
    return line


@pytest.mark.parametrize("line, said", [
    ("I ran the SOC and its SOCs.", "I ran the sock and its socks."),
    ("SOCKS proxies and SOC2.", "SOCKS proxies and SOC2."),
    ("The CISO and two CISOs.", "The [CISO](/sˈisO/) and two [CISOs](/sˈisOz/)."),
])
def test_security_words_are_rewritten_for_the_voice(line, said):
    assert say(line) == said


def test_misaki_says_the_security_words_as_written_here():
    en = pytest.importorskip("misaki.en")
    phonemes, _ = en.G2P(trf=False, british=False)(say("The SOC reports to the CISO."))
    assert "sˈɑk" in phonemes and "sˈisO" in phonemes


@pytest.fixture
def fake_slidecast(monkeypatch):
    """A stand-in slidecast that records what the reel is given instead of making a video."""
    made = {}

    class Reel:
        def __init__(self, **kw):
            made["reel"], made["slides"] = kw, []

        def add(self, html, narration="", **kw):
            made["slides"].append((html, narration, kw))

        def render(self, out):
            for _, narration, _ in made["slides"]:
                if narration:
                    made["reel"]["tts"].synthesize(narration, "x.wav")
            made["out"] = out
            if made.get("stop"):
                out.write_bytes(b"half a video")
                raise KeyboardInterrupt
            out.write_bytes(b"video")

    mod = types.ModuleType("slidecast")
    mod.__spec__ = importlib.machinery.ModuleSpec("slidecast", None)
    mod.Reel, mod.MLXKokoroTTS = Reel, FakeTTS
    monkeypatch.setitem(sys.modules, "slidecast", mod)
    return made


def test_render_sends_tagged_lines_and_silent_holds(fake_slidecast, tmp_path):
    tts = FakeTTS()
    segs = drill.segments([drill.Card("Q?", "A.")], "T", pause=70)
    out = drill.render(segs, tmp_path / "prep" / "drill.mp4", tts=tts, renderer=object())
    slides = fake_slidecast["slides"]
    assert [n for _, n, _ in slides] == [f"[{drill.INTERVIEWER}] {segs[0].line}", f"[{drill.INTERVIEWER}] Q?", "",
                                         f"[{drill.ANSWERER}] A."]
    assert slides[2][2] == {"min_duration": 70}
    # A clear beat after each spoken line before the slide changes, not the cut right on the last word.
    assert all(kw == {"tail_pad": drill.TAIL} for _, n, kw in slides if n) and drill.TAIL >= 1.5
    assert tts.said[-2:] == [(drill.INTERVIEWER, "Q?"), (drill.ANSWERER, "A.")]
    assert out.read_bytes() == b"video" and list(out.parent.iterdir()) == [out]


def test_kokoro_gets_the_security_words(fake_slidecast, tmp_path):
    drill.render(drill.segments([drill.Card("Q?", "A.")], "T", pause=0), tmp_path / "d.mp4",
                 renderer=object())
    assert fake_slidecast["reel"]["tts"].tts.kw == {"phonetic": drill.SAY}


def test_render_gives_the_gpu_cache_back_even_when_stopped(fake_slidecast, monkeypatch, tmp_path):
    cleared = []
    mx = types.ModuleType("mlx.core")
    mx.clear_cache = lambda: cleared.append(True)
    monkeypatch.setitem(sys.modules, "mlx.core", mx)
    segs = drill.segments([drill.Card("Q?", "A.")], "T", pause=0)
    drill.render(segs, tmp_path / "a.mp4", tts=FakeTTS(), renderer=object())
    fake_slidecast["stop"] = True
    with pytest.raises(KeyboardInterrupt):
        drill.render(segs, tmp_path / "b.mp4", tts=FakeTTS(), renderer=object())
    assert cleared == [True, True]


def test_a_render_stopped_part_way_keeps_the_last_good_video(fake_slidecast, tmp_path):
    out = tmp_path / "drill.mp4"
    out.write_bytes(b"last good video")
    fake_slidecast["stop"] = True
    segs = drill.segments([drill.Card("Q?", "A.")], "T", pause=0)
    with pytest.raises(KeyboardInterrupt):
        drill.render(segs, out, tts=FakeTTS(), renderer=object())
    assert out.read_bytes() == b"last good video" and list(tmp_path.iterdir()) == [out]


def test_render_without_slidecast_says_how_to_get_it(monkeypatch, tmp_path):
    monkeypatch.setattr(drill.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(SystemExit, match=r"jobwatch\[video\]"):
        drill.render([], tmp_path / "x.mp4")


def test_cli_drills_a_hand_written_sheet(watchlist, tmp_path, monkeypatch):
    page = tmp_path / "sheet.html"
    page.write_text(PAGE)
    got = {}
    monkeypatch.setattr(drill, "render", lambda segs, out: got.update(segs=segs, out=out) or out)
    cli.main(["--config", str(watchlist), "prep", str(page), "--drill", str(tmp_path / "d.mp4"), "--pause", "65"])
    assert got["out"] == tmp_path / "d.mp4"
    assert len(got["segs"]) == 1 + 3 * 2 and got["segs"][2].hold == 65
    cli.main(["--config", str(watchlist), "prep", str(page), "--drill", str(tmp_path / "d.mp4"), "--no-pause"])
    assert len(got["segs"]) == 1 + 2 * 2


def test_cli_finds_a_sheets_pictures_beside_it_from_any_folder(watchlist, tmp_path, monkeypatch):
    (tmp_path / "prep" / "shots").mkdir(parents=True)
    (tmp_path / "prep" / "shots" / "ledger.png").write_bytes(b"x")
    page = tmp_path / "prep" / "sheet.html"
    page.write_text("<table><tr><th>Question</th><th>Answer</th></tr>"
                    "<tr><td>Q?</td><td>A. <img src='shots/ledger.png'></td></tr></table>")
    got = {}
    monkeypatch.setattr(drill, "render", lambda segs, out: got.update(segs=segs) or out)
    monkeypatch.chdir(tmp_path)  # not the sheet's folder
    cli.main(["--config", str(watchlist), "prep", str(page), "--drill", str(tmp_path / "d.mp4"), "--no-pause"])
    assert "<img src='data:image/png;base64," in got["segs"][2].html


def test_cli_drill_with_no_answers_says_what_to_do(watchlist, tmp_path, monkeypatch):
    page = tmp_path / "empty.html"
    page.write_text("<html><body><p>No tables.</p></body></html>")
    with pytest.raises(SystemExit, match="--draft"):
        cli.main(["--config", str(watchlist), "prep", str(page), "--drill", str(tmp_path / "d.mp4")])
