"""A rehearsal page from a prep sheet: one question at a time, read aloud, a countdown to answer it out loud
(optionally recorded and played back), then the sheet's answer as a few key points to say in your own words, and a
rating that brings the shaky ones back.

The cards come from drill.from_page, so a hand-written sheet works the same as it does for a drill video, except that
only what an interviewer would ask becomes a card, said as one would say it (see split). A sheet marks a row or
question heading class="study" when it is a prompt for you, and gives data-ask="..." for the spoken wording. The page
is one self-contained file (static/rehearse.html with the cards embedded): each question plays as speech rendered when
the page was built (rehearse_clips: the local Kokoro voice the drills use, a man's for a male interviewer and a
woman's for a female one), else a voice of the browser's of that gender that runs on this computer, never an online
one; it keeps any recording in memory.

Its mic ("Say it") is the one exception to staying on the page: when `jobwatch ui` runs, the recording goes to it
(/rehearse/transcribe), and from it only to the speech-to-text endpoint (the watchlist's speech.url, see speech.py);
nothing is kept. How it sounded is counted here, in code (feedback): pace, filler words, length against the target,
whether the first sentence is a headline, the sheet answer's key terms said or missed, and long pauses. Each try's
numbers stay in the browser, so a card shows the trend. Opened from `jobwatch ui`'s page, the page is filled again
from what it holds (page_data, served) on an address of its own, where it has the mic and storage a sandboxed sheet
lacks.

An interviewer sits centered above the question, like a video call, so it feels like a real interview: one of five
original characters, picked by mood (stern Director Imara Vale by default, jovial, warm, skeptical or calm), each in
three small portraits (asking while the question is read, listening while you answer, a nod once you're done). The
page remembers the pick, and a setting hides the interviewer. A sheet can name one interviewer of its own instead
(fixed_interviewer: a sidecar <name>.interviewer.json with a name, role, a line per state and a portrait file): the
page shows them in every state and has no mood chips.
"""

from __future__ import annotations

import base64
import html as _html
import json
import re
import subprocess
import sys
from pathlib import Path

from . import APP_HOST, drill, mock, rehearse_clips

TEMPLATE = Path(__file__).parent / "static" / "rehearse.html"
# The interviewers, one per mood (original art, scripts/interviewer_portraits.py, keyed the same way): one small WebP
# per state in static/interviewer/<key>/, embedded in the page as data URIs, so it still loads nothing. doing is each
# state's chip and the plain line said when the portraits are hidden. The first is the default.
PORTRAITS = Path(__file__).parent / "static" / "interviewer"
STATES = ("asking", "listening", "nodding")
PERSONAS = (
    {"key": "stern", "mood": "Stern", "icon": "\U0001F3AF", "name": "Director Imara Vale", "gender": "female",
     "intro": "I'm assembling a team for the mission. Convince me you belong on it.",
     "doing": {"asking": ["Asking", "is asking"], "listening": ["Listening", "is listening"],
               "nodding": ["Nods", "nods"]}},
    {"key": "jovial", "mood": "Jovial", "icon": "\U0001F604", "name": "Gus Abernathy", "gender": "male",
     "intro": "Relax, it's just a chat! Tell me the good stuff.",
     "doing": {"asking": ["Asking", "is asking"], "listening": ["Listening", "is listening, amused"],
               "nodding": ["Grins", "grins"]}},
    {"key": "warm", "mood": "Warm", "icon": "\U0001F331", "name": "Meera Lindqvist", "gender": "female",
     "intro": "Take your time. I want to see you at your best.",
     "doing": {"asking": ["Asking", "is asking"], "listening": ["Listening", "is listening"],
               "nodding": ["Smiles", "smiles and nods"]}},
    {"key": "skeptical", "mood": "Skeptical", "icon": "\U0001F928", "name": "Victor Brandt", "gender": "male",
     "intro": "Convince me. Numbers, not adjectives.",
     "doing": {"asking": ["Asking", "is asking"], "listening": ["Weighing it", "is weighing it"],
               "nodding": ["Fair enough", "nods slowly"]}},
    {"key": "calm", "mood": "Calm", "icon": "\U0001F9D8", "name": "Jonah Adair", "gender": "male",
     "intro": "Let's take these one at a time.",
     "doing": {"asking": ["Asking", "is asking"], "listening": ["Listening", "is listening"],
               "nodding": ["Notes it", "notes it"]}},
)
GENDERS = ("male", "female")   # the voice that asks: the page picks a voice of that gender
_IMAGES = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
SECONDS = 90   # the answer countdown's default; the page lets you change it
UI = f"http://{APP_HOST}:8765"  # where `jobwatch ui` listens by default; the page's mic posts to it

TARGET = mock.TARGET        # seconds a story should run
PACE = mock.PACE            # words a minute that sound natural
HEADLINE_WORDS = 20         # a first sentence longer than this buries the point
PAUSE = 2.0                 # seconds of silence between segments that count as a long pause
MOST_TERMS = 12             # key terms taken from the sheet's answer, longest first
# A first sentence that opens like this is clearing the throat, not stating the point.
_WARMUP = re.compile(r"^\W*(?:so|well|okay|ok|um+|uh+|yeah|right|great question|that's a (?:great|good) question|"
                     r"let me (?:think|start)|i think|i guess|basically|honestly)\b", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
# Words that carry no point of their own in a spoken answer.
_STOP = set("""i me my mine we us our you your he she they them their it its this that these those
a an the and or but so if then than as at by for from in into of on onto to up with without about over under
was were is are be been being am do does did done have has had having can could would should will shall may might
must just also very really quite much many more most some any all each every both few other such only own same
not no nor too again there here when where why how what which who whom whose while because until after before
during through between out off down once one two three get got make made take took went go going gone say said
like know thing things lot lots kind sort way ways time times yes yeah okay ok um uh well right""".split())


# The page's interviewer says each question out loud, so only what an interviewer would say may become a card. A sheet
# marks a prompt written for you (class="study" on its row or question heading) and may word the question as a person
# in that seat would (data-ask). The net below catches the ones a sheet left unmarked: a question about the round or
# the interviewer from your side ("What is this position?"), a question about yourself ("What do I know about..."),
# a checklist, and a heading of the sheet's own (not words in quotes) that is neither a question nor a request: a
# section or story title.
STUDY = re.compile(r"^(?:what(?:'s| is| are)|who(?:'s| is| are)) "
                   r"(?:(?:this|my|our) (?:position|role|job|round|interview|company)|(?:the|this|my) interviewer)\b|"
                   r"^what(?:'s| is) (?:going to|about to) happen\b|"
                   r"\b(?:what|how) (?:do|should|can) I (?:know|say|answer|ask|prepare|study|learn)\b|"
                   r"\bmy (?:answer|story|stories|pitch|notes)\b|\bwhat do you not say\b|\b(?:checklist|self-check)\b",
                   re.I)
_REQUEST = re.compile(r"\b(?:tell me|walk me|give me|describe|explain|talk me|take me|show me)\b", re.I)
# A tag on a question cell, for the person answering ("anchor: wrong"), never part of what is asked.
_ANCHOR = re.compile(r"\s*\banchor:\s*\S+\s*$", re.I)


def spoken(card: drill.Card) -> str:
    """The question as the interviewer says it: the sheet's data-ask, else the question without its anchor tag."""
    return card.ask or _ANCHOR.sub("", card.question).strip()


def split(cards: list[drill.Card]) -> tuple[list[drill.Card], list[drill.Card]]:
    """(asked, left out): the cards an interviewer would ask, and the study prompts that are not."""
    def study(c: drill.Card) -> bool:
        q = spoken(c)
        return c.study or bool(STUDY.search(q)) or (c.heading and not ("?" in q or _REQUEST.search(q)))
    left = [c for c in cards if study(c)]
    return [c for c in cards if c not in left], left


def _json(title: str, cards: list[drill.Card]) -> str:
    """The title and cards as JSON that is safe inside a <script> tag: no "<" survives, so "</script>" and "<!--"
    can't end or hide it. The question is the spoken form when the sheet words one (data-ask), as the interviewer
    reads it out."""
    return _data_json({"title": title, "cards": [{"q": spoken(c), "a": c.answer, **({"n": c.note} if c.note else {})}
                                                 for c in cards]})


def _data_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


def portraits(folder: Path = PORTRAITS) -> dict[str, str]:
    """{state: data URI} for one interviewer's portraits; empty unless every state's WebP is there."""
    files = [folder / f"{s}.webp" for s in STATES]
    if not all(f.is_file() for f in files):
        return {}
    return {s: "data:image/webp;base64," + base64.b64encode(f.read_bytes()).decode("ascii")
            for s, f in zip(STATES, files, strict=True)}


def interviewers(folder: Path = PORTRAITS) -> list[dict]:
    """The personas whose portraits are all there, each with its faces ({state: data URI}); none, and the page
    shows no interviewer."""
    out = []
    for p in PERSONAS:
        faces = portraits(folder / p["key"])
        if faces:
            out.append({**p, "faces": faces})
    return out


def sidecar(sheet: Path) -> Path:
    """Where a sheet names its own interviewer: <name>.interviewer.json, beside the sheet."""
    return sheet.with_name(f"{sheet.stem}.interviewer.json")


def fixed_interviewer(sheet: Path) -> dict | None:
    """The interviewer a sheet names for its own page, or None when it names none. The sidecar is JSON:
    {"name": ..., "role": ..., "voice": one line about how they ask, "portrait": a WebP, PNG or JPEG next to it,
    "lines": {"asking": ..., "listening": ..., "nodding": ...}}. name and portrait are required; the rest is
    optional ("voice" is the description, so the spoken voice is "gender": "male" or "female", which picks the voice
    that asks; none, and the browser's default is used). The one portrait shows in every state, and the state chips
    are the personas'. Raises ValueError when the file is not usable."""
    path = sidecar(sheet)
    if not path.is_file():
        return None
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{path.name}: {e}") from None
    if not isinstance(spec, dict) or not str(spec.get("name", "")).strip():
        raise ValueError(f"{path.name}: needs a \"name\"")
    image = path.parent / str(spec.get("portrait", ""))
    kind = _IMAGES.get(image.suffix.lower())
    if not spec.get("portrait") or not image.is_file() or not kind:
        raise ValueError(f"{path.name}: \"portrait\" must name a .webp, .png or .jpg file beside it")
    lines = spec.get("lines") or {}
    if not isinstance(lines, dict) or set(lines) - set(STATES):
        raise ValueError(f"{path.name}: \"lines\" takes {', '.join(STATES)}")
    gender = str(spec.get("gender", "")).strip().lower()
    if gender not in ("", *GENDERS):
        raise ValueError(f"{path.name}: \"gender\" is \"male\" or \"female\"")
    return {"key": "fixed", "fixed": True, "mood": "", "icon": "", "name": str(spec["name"]).strip(), "gender": gender,
            "role": str(spec.get("role", "")).strip(), "intro": str(spec.get("voice", "")).strip(),
            "says": {s: str(t).strip() for s, t in lines.items() if str(t).strip()}, "doing": PERSONAS[0]["doing"],
            "face": f"data:{kind};base64," + base64.b64encode(image.read_bytes()).decode("ascii")}


def build(title: str, cards: list[drill.Card], ui: str = UI, interviewer: dict | None = None,
          clips: dict[str, dict[str, str]] | None = None) -> str:
    """The page's HTML, with the title, cards and interviewer filled into the template. ui is `jobwatch ui`'s
    address, which the mic sends recordings to. interviewer (fixed_interviewer) replaces the five personas. clips is
    {gender: {spoken question: audio data URI}} (rehearse_clips): a question with one is played, else said by the
    browser's voice of that gender."""
    people = [interviewer] if interviewer else interviewers()
    return _fill(title, _json(title, cards), ui, clips or {}, people)


def _fill(title: str, cards_json: str, ui: str, clips: dict, people: list[dict], nonce: str = "") -> str:
    """The template with its placeholders filled in; nonce, when given, goes on its one script (see served)."""
    template = TEMPLATE.read_text(encoding="utf-8")
    if nonce:
        template = template.replace("<script>", f'<script nonce="{nonce}">', 1)
    fill = {"__TITLE__": _html.escape(title), "__SECONDS__": str(SECONDS), "__CARDS__": cards_json,
            "__UI__": json.dumps(ui.rstrip("/")).replace("<", "\\u003c"),
            "__AUDIO__": json.dumps(clips).replace("<", "\\u003c"),
            "__PEOPLE__": json.dumps(people).replace("<", "\\u003c")}
    # One pass, so text in a card that looks like a placeholder is never filled in itself.
    return re.sub("|".join(fill), lambda m: fill[m.group()], template)


# -- a built page read back, for `jobwatch ui` to serve from the rehearse pages' own address (web.py: _rehearse_site).
# That address has a real origin, with the mic and storage a sandboxed sheet lacks, so no page's own HTML or script
# may run there: only this template, filled again with the values read back and checked to be what build writes.

# A question rendered as speech (rehearse_clips) and a sheet's own interviewer's picture (fixed_interviewer).
_CLIP = re.compile(re.escape(rehearse_clips.MIME) + r"[A-Za-z0-9+/]*={0,2}")
_FACE = re.compile(r"data:image/(?:webp|png|jpeg);base64,[A-Za-z0-9+/]*={0,2}")


def _const(page: str, name: str):
    """The JSON value of the page's `const NAME = ...;` (build writes each on a line of its own), else None."""
    if not (m := re.search(rf"^const {name} = ", page, re.M)):
        return None
    try:
        return json.JSONDecoder().raw_decode(page, m.end())[0]
    except ValueError:
        return None


def _texts(d: dict, keys) -> bool:
    return all(isinstance(d.get(k), str) for k in keys)


def _own_interviewer(p) -> dict | None:
    """A sheet's own interviewer as fixed_interviewer gives it, rebuilt from its checked fields; None if it isn't."""
    if not (isinstance(p, dict) and p.get("key") == "fixed" and _texts(p, ("name", "role", "intro", "face"))
            and p["name"] and p.get("gender") in ("", *GENDERS) and _FACE.fullmatch(p["face"])
            and isinstance(says := p.get("says"), dict) and set(says) <= set(STATES) and _texts(says, says)):
        return None
    return {"key": "fixed", "fixed": True, "mood": "", "icon": "", "name": p["name"], "gender": p["gender"],
            "role": p["role"], "intro": p["intro"], "says": dict(says), "doing": PERSONAS[0]["doing"],
            "face": p["face"]}


def page_data(page: str) -> dict | None:
    """What a rehearse page built here holds, read back from its HTML: {title, cards [{q, a, n?}], clips, people}. None
    when it isn't one: a sheet, a page written by hand, or one whose values aren't what build writes. The personas
    come from this install again (the file only says it had them), and a sheet's own interviewer is rebuilt from its
    checked text and picture, so nothing of the file but text, clips and pictures reaches the page."""
    data, clips, people = _const(page, "DATA"), _const(page, "AUDIO"), _const(page, "PEOPLE")
    if not (isinstance(data, dict) and _texts(data, ("title",)) and isinstance(cards := data.get("cards"), list)
            and cards and all(isinstance(c, dict) and {"q", "a"} <= set(c) <= {"q", "a", "n"} and _texts(c, c)
                              for c in cards)):
        return None
    if not (isinstance(clips, dict) and set(clips) <= set(GENDERS) and all(
            isinstance(by, dict) and all(isinstance(src, str) and _CLIP.fullmatch(src) for src in by.values())
            for by in clips.values())):
        return None
    keys = {p["key"] for p in PERSONAS}
    if isinstance(people, list) and all(isinstance(p, dict) and p.get("key") in keys for p in people):
        people = interviewers() if people else []
    elif isinstance(people, list) and len(people) == 1 and (own := _own_interviewer(people[0])):
        people = [own]
    else:
        return None
    return {"title": data["title"], "cards": [dict(c) for c in cards], "clips": clips,
            "people": people}


def served(data: dict, ui: str, nonce: str) -> str:
    """The page for page_data's values, its mic pointed at ui, and its one script carrying nonce: the only script
    the rehearse address's policy lets run."""
    return _fill(data["title"], _data_json({"title": data["title"], "cards": data["cards"]}), ui, data["clips"],
                 data["people"], nonce)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9'+#.-]*[a-z0-9+#]|[a-z0-9]", text.lower())


def _stem(word: str) -> str:
    """A crude stem, so a plural or a tense still counts: numbers as they are, else without an -s, -ed or -ing
    ending or a final e (queue and queues meet), cut to six letters."""
    word = word.removesuffix("'s").replace("'", "")
    if word[:1].isdigit():
        return word
    return (re.sub(r"e$", "", re.sub(r"(?:ing|ed|s)$", "", word)) if len(word) > 4 else word)[:6]


def terms(answer: str, most: int = MOST_TERMS) -> list[str]:
    """The sheet answer's key terms: its content words (no stop words, three letters or more) and numbers, in the
    order they come, keeping the `most` longest (a number always counts: it's the result to say)."""
    seen: dict[str, str] = {}
    for w in _words(answer):
        w = w.removesuffix("'s")
        if w in _STOP or "'" in w or (len(w) < 3 and not w[:1].isdigit()):
            continue   # a contraction (can't, we're) is never the point
        seen.setdefault(_stem(w), w)
    order = list(seen.values())
    keep = set(sorted(order, key=lambda w: (not w[:1].isdigit(), -len(w)))[:most])
    return [w for w in order if w in keep]


def _headline(transcript: str, answer: str, segments: list | None = None) -> dict:
    """{sentence, words, ok, why}: whether the first sentence is a headline, short and on the point (it shares a
    key term with the sheet answer's own first sentence, or with the answer when that has none). A transcript with
    no sentence ends (speech-to-text sometimes leaves them out) takes its first segment, the first phrase said."""
    first = (_SENTENCE.split(transcript.strip(), 1) or [""])[0].strip()
    if not re.search(r"[.!?]", transcript) and segments:
        first = str(segments[0].get("text") or "").strip() or first
    n = len(first.split())
    lead = terms((_SENTENCE.split(answer.strip(), 1) or [""])[0]) or terms(answer)
    said = {_stem(w) for w in _words(first)}
    on_point = not lead or any(_stem(t) in said for t in lead)
    why = []
    if not first:
        why.append("nothing was said")
    else:
        if _WARMUP.match(first):
            why.append("it opens with a warm-up; lead with the point")
        if n > HEADLINE_WORDS:
            why.append(f"{n} words; keep the first sentence under {HEADLINE_WORDS}")
        if not on_point:
            why.append("it doesn't say the point yet (" + ", ".join(lead[:3]) + ")")
    return {"sentence": first, "words": n, "ok": not why, "why": "; ".join(why)}


def _pauses(segments: list) -> list[dict]:
    """Silences of PAUSE seconds or more between segments: {at (seconds in), seconds, after (the words before)}."""
    out, last = [], None
    for s in segments:
        if not isinstance(s, dict):
            continue
        try:
            start, end = float(s.get("start")), float(s.get("end"))
        except (TypeError, ValueError):
            continue
        if last is not None and start - last[0] >= PAUSE:
            words = str(last[1] or "").split()
            out.append({"at": round(last[0], 1), "seconds": round(start - last[0], 1),
                        "after": " ".join(words[-6:])})
        last = (end, s.get("text"))
    return out


def feedback(transcript: str, answer: str, seconds: float = 0, segments: list | None = None,
             target: tuple[int, int] = TARGET) -> dict:
    """How a spoken try sounded, counted in code (no model): {words, seconds, wpm, pace (slow, ok, fast or
    untimed), pace_target, fillers {word: count}, filler_count, length (short, ok, long or untimed), target,
    headline {...}, terms {hit, missed, coverage (percent)}, pauses [...], timed_pauses (whether the transcript gave
    timestamps), tips [what to change, most important first]}. answer is the sheet's answer to the same question."""
    row = mock.delivery({"answer": transcript, "seconds": seconds})
    seconds = row["seconds"]
    length = "untimed" if seconds < 1 else "short" if seconds < target[0] else "long" if seconds > target[1] else "ok"
    wpm = row["wpm"]
    pace = "untimed" if wpm is None else "slow" if wpm < PACE[0] else "fast" if wpm > PACE[1] else "ok"
    key = terms(answer)
    said = {_stem(w) for w in _words(transcript)}
    hit = [t for t in key if _stem(t) in said]
    missed = [t for t in key if _stem(t) not in said]
    timed = [s for s in segments or [] if isinstance(s, dict) and "start" in s and "end" in s]
    pauses = _pauses(timed)
    head = _headline(transcript, answer, timed)
    tips = []
    if not head["ok"]:
        tips.append("Open with a headline: " + head["why"] + ".")
    if missed and len(hit) * 2 < len(key):
        tips.append("Say the key points: " + ", ".join(missed[:5]) + ".")
    if length == "short":
        tips.append(f"Run longer: {round(seconds)} s, aim for {target[0]} to {target[1]} s.")
    elif length == "long":
        tips.append(f"Tighten it: {round(seconds)} s, aim for {target[0]} to {target[1]} s.")
    if row["filler_count"] >= 3:
        top = sorted(row["fillers"].items(), key=lambda kv: -kv[1])[0][0]
        tips.append(f"{row['filler_count']} filler words (mostly \"{top}\"): pause instead.")
    if pace == "fast":
        tips.append(f"Slow down: {wpm} words a minute, aim for {PACE[0]} to {PACE[1]}.")
    elif pace == "slow":
        tips.append(f"Pick up the pace: {wpm} words a minute, aim for {PACE[0]} to {PACE[1]}.")
    if len(pauses) >= 2:
        tips.append(f"{len(pauses)} long pauses: know the next beat of the story before you start.")
    return {"words": row["words"], "seconds": seconds, "wpm": wpm, "pace": pace, "pace_target": list(PACE),
            "fillers": row["fillers"],
            "filler_count": row["filler_count"], "length": length, "target": list(target), "headline": head,
            "terms": {"hit": hit, "missed": missed, "coverage": round(100 * len(hit) / len(key)) if key else None},
            "pauses": pauses, "timed_pauses": bool(timed), "tips": tips}


def _read(sheet: Path) -> tuple[str, list[drill.Card]]:
    sheet = Path(sheet).expanduser()
    if not sheet.is_file():
        raise ValueError(f"no such prep sheet: {sheet}")
    return drill.from_page(sheet.read_text(encoding="utf-8"), sheet.parent)  # pictures sit next to the sheet


def listing(sheet: Path) -> str:
    """Every card a sheet gives, one line each, with what the page does with it: asked as written, asked as
    reworded (the sheet's data-ask), or left out (class="study" on the sheet, or a study prompt by its wording)."""
    cards = _read(sheet)[1]
    left = split(cards)[1]
    lines = []
    for i, c in enumerate(cards, 1):
        how = "left out" if c in left else "asked" if spoken(c) == c.question else f"asked as: {spoken(c)}"
        lines.append(f"{i}. [{how}] {c.question}")
    return "\n".join(lines)


def write(sheet: Path, out: Path | None = None, ui: str = UI, natural: bool = False,
          scripts: Path | None = None) -> Path:
    """Write the rehearsal page for a hand-written prep sheet, next to it as <name>-rehearse.html unless out says
    where; its mic sends recordings to `jobwatch ui` at ui. Only what an interviewer would ask becomes a card (see
    split). With natural, each question is also rendered as speech in the interviewer's gender (rehearse_clips, with
    the person's own rules from `scripts`, prep.scripts; a note on stderr when that was not possible). Raises
    ValueError when the sheet has no such question with an answer."""
    sheet = Path(sheet).expanduser()
    title, cards = _read(sheet)
    cards = split(cards)[0]
    if not cards:
        raise ValueError(f"no questions with answers in {sheet.name}: it needs a table with a Question and an "
                         "Answer column, or question headings (<h3 class=\"q\">) with a say block")
    fixed = fixed_interviewer(sheet)
    clips = {}
    if natural:
        genders = [fixed["gender"]] if fixed and fixed["gender"] else [] if fixed else list(GENDERS)
        clips, note = (rehearse_clips.for_sheet(sheet, [spoken(c) for c in cards], genders, scripts) if genders
                       else ({}, None))
        if note:
            print(f"jobwatch: {note}", file=sys.stderr)
    return write_cards(title or sheet.stem, cards, Path(out).expanduser() if out else
                       sheet.with_name(f"{sheet.stem}-rehearse.html"), ui, fixed, clips)


def write_cards(title: str, cards: list[drill.Card], out: Path, ui: str = UI, interviewer: dict | None = None,
                clips: dict[str, dict[str, str]] | None = None) -> Path:
    """Write the rehearsal page for cards made in code (`jobwatch prep KEY --ranked --rehearse`) to out."""
    out = Path(out)
    out.write_text(build(title, cards, ui, interviewer, clips), encoding="utf-8")
    return out


def refresh_round_links(sheet: Path, scripts: Path | None = None) -> str | None:
    """Refresh the sheet's "Everything for this round" block after its rehearse page is built, when the person's own
    scripts folder (`scripts`, prep.scripts) has round_links.py; nothing beside the sheet is ever run. None when done
    or there is no such script, else why not."""
    if not scripts:
        return None
    sheet = Path(sheet).expanduser().resolve()
    script = Path(scripts).expanduser() / "round_links.py"
    if not script.is_file():
        return None
    try:
        done = subprocess.run([sys.executable, str(script), str(sheet)], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"the round links were not refreshed: {type(e).__name__}"
    if done.returncode:
        said = (done.stderr or done.stdout).strip() or f"exit {done.returncode}"
        return f"the round links were not refreshed: {said}"
    return None
