"""A drill video from a prep sheet: each question asked in one voice, a silent hold to answer it out loud, then
the answer's full text on screen, a page at a time, while a second voice reads it (reading along while hearing
it sticks better than either alone).

Answers come only from what the sheet already holds: answers tightened in mock interviews, drafted outlines with
the stories they cite (stories.yaml), or, for a prep sheet written by hand, its question-and-answer tables. A
question with no answer is left out, never filled in.

The video is made with slidecast (pip install 'jobwatch[video]'): Kokoro speaks on this computer and a headless
browser draws the slides, so nothing is sent anywhere.
"""

from __future__ import annotations

import base64
import gc
import html as _html
import importlib.util
import mimetypes
import os
import re
import shutil
import subprocess
import sys
from dataclasses import KW_ONLY, dataclass
from html.parser import HTMLParser
from pathlib import Path

from .prep import Sheet
from .stories import Story

PAUSE = 75.0                 # seconds to answer out loud; --pause changes it, --no-pause drops it
# Silence after each spoken line before the next slide. Kokoro's trailing breath counts as speech, so 0.8 left
# only about half a second of quiet before the cut; 1.6 gives a clear beat after the last word.
TAIL = 1.6
BETWEEN = 0.4                # the beat between two pages of one answer
INTERVIEWER = "am_michael"   # Kokoro voices: one asks, the other answers
ANSWERER = "af_heart"
WIDTH, HEIGHT = 1280, 720
PAGE_WORDS = 60              # most words on one answer page; a longer answer turns the page as it's read
_TAG = re.compile(r"^\[(\w+)\] ")
# Security words Kokoro says wrong, rewritten for the voice only (the slides keep the text): SOC is "sock", not
# "sosh", and CISO is "SEE-so", given in misaki's own "[word](/phonemes/)" override. slidecast fixes plain English
# itself ("went live").
SAY = {
    r"\bSOC(s?)\b": r"sock\1",
    r"\bCISOs\b": "[CISOs](/sˈisOz/)",
    r"\bCISO\b": "[CISO](/sˈisO/)",
}
_VOID = ("br", "img", "hr", "meta", "link", "input", "col", "source", "wbr")
_CHROME = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
           "/Applications/Chromium.app/Contents/MacOS/Chromium")


@dataclass(frozen=True)
class Mark:
    """What a sheet says about who a question is for: study (a prompt written for you) and ask (the spoken form)."""
    study: bool = False
    ask: str = ""


NO_MARK = Mark()


def _mark(classes: list[str], attrs) -> Mark:
    return Mark("study" in classes, re.sub(r"\s+", " ", dict(attrs).get("data-ask") or "").strip())


@dataclass(frozen=True)
class Card:
    question: str
    answer: str              # spoken in full by the second voice, and shown in full while it's spoken
    images: tuple[str, ...] = ()   # data: URIs of pictures shown beside the answer (a sheet's <img> in the answer)
    _: KW_ONLY               # keyword only, so a subclass's positional fields (drillclub.Clubbed) keep their places
    ask: str = ""            # how an interviewer would say the question out loud, when the sheet words it for study
    study: bool = False      # a prompt written for the candidate, not something an interviewer asks (class="study")
    heading: bool = False    # the question is the sheet's own question heading, not words quoted in it
    note: str = ""           # coaching written with the answer ("Then stop."): shown with it, never spoken


@dataclass(frozen=True)
class Segment:
    """One slide as slidecast gets it: the page, who speaks (none for a silent hold), what they say, and the
    quiet after it."""
    html: str
    voice: str = ""
    line: str = ""
    hold: float = 0.0
    tail: float = TAIL


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def pages(answer: str) -> list[list[str]]:
    """The answer's sentences in pages of at most PAGE_WORDS words (a longer sentence gets a page of its own),
    so all of it is on screen, big enough to read, while it's spoken."""
    out: list[list[str]] = []
    for s in _sentences(answer):
        if out and sum(len(x.split()) for x in out[-1]) + len(s.split()) <= PAGE_WORDS:
            out[-1].append(s)
        else:
            out.append([s])
    return out


def _point(text: str) -> str:
    text = text.strip()
    return text if re.search(r"[.!?]$", text) else text + "."


def from_sheet(sheet: Sheet, bank: list[Story]) -> list[Card]:
    """Cards from a jobwatch prep sheet: practised answers first, then drafted outlines, each told with the stories
    it cites. Questions drafted without a story, and the generic lists, have no answer to give and are left out."""
    by_id = {s.id: s for s in bank}
    cards, seen = [], set()
    for p in sheet.practised:
        cards.append(Card(p["question"], p["improved"]))
        seen.add(p["question"].lower())
    for d in sheet.drafted:
        if d["no_story"] or not d["outline"] or d["question"].lower() in seen:
            continue
        told = [f"{st.did} The hard part: {st.hard} {_point(st.result)}" for c in d["stories"]
                if (st := by_id.get(c["id"]))]
        answer = " ".join([_point(p) for p in d["outline"]] + told)
        cards.append(Card(d["question"], answer))
        seen.add(d["question"].lower())
    return cards


class _Tables(HTMLParser):
    """The rows of a page's tables as (header cells, body rows), and its spoken answers: a question heading
    (<h3 class="q">) with the "say" block under it (<div class="say">), as its paragraphs. Text inside
    class="muted" is left out (on a hand-written sheet that's where sources and asides go, not what you'd
    say), and so is a spoken paragraph with a class="fill" blank in it (a detail only you know, not filled in).
    The <img> sources in a body row come with it, one list a row, so the slide can show what the answer points at.
    A row or question heading may say who the question is for: class="study" (a prompt for you, not something an
    interviewer asks) and data-ask="..." (the way an interviewer would say it), kept beside the row as a Mark."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[tuple[list[str], list[list[str]], list[list[str]], list[Mark]]] = []
        self._shots: list[str] = []         # the img sources in the row being read
        self._mark = Mark()                 # the study/data-ask marks of the row or heading being read
        self.spoken: list[tuple[str, list[str], Mark]] = []
        self._asked_mark = Mark()
        self._cell: list[str] | None = None
        self._row: list[str] = []
        self._head = False
        self._stack: list[tuple[str, bool]] = []   # open elements, and whether each is muted
        self.title = ""
        self._in_title = False
        self._q: list[str] | None = None    # a question heading's text, while it's read
        self._asked = ""                    # the last question heading, until its say block
        self._say: int | None = None        # how deep the say block being read sits in _stack
        self._paras: list[str] = []
        self._para: list[str] | None = None
        self._blank = False                 # the paragraph being read has a fill-in blank

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if tag not in _VOID:
            self._stack.append((tag, "muted" in classes))
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self._say is None:
            self._asked = ""  # a heading with no say block under it answers nothing that comes after
            if tag in ("h3", "h4") and "q" in classes:
                self._q, self._asked_mark = [], _mark(classes, attrs)
        elif tag == "div" and "say" in classes and self._say is None and self._asked:
            self._say, self._paras = len(self._stack), []
        elif tag == "p" and self._say is not None:
            self._para, self._blank = [], False
        if "fill" in classes and self._para is not None:
            self._blank = True
        if tag == "table":
            self.tables.append(([], [], [], []))
        elif tag == "tr":
            self._row, self._head, self._shots, self._mark = [], False, [], _mark(classes, attrs)
        elif tag == "img" and self._cell is not None and not any(m for _, m in self._stack):
            if src := dict(attrs).get("src"):
                self._shots.append(src)
        elif tag in ("td", "th"):
            self._cell, self._head = [], self._head or tag == "th"
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")
        elif tag in ("title", "h1") and not self.title:
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        if any(t == tag for t, _ in self._stack):  # close it, and anything left open inside it
            while self._stack.pop()[0] != tag:
                pass
        if tag in ("h3", "h4") and self._q is not None:
            self._asked, self._q = re.sub(r"\s+", " ", "".join(self._q)).strip(), None
        elif tag == "p" and self._para is not None:
            if not self._blank and (text := re.sub(r"\s+", " ", "".join(self._para)).strip()):
                self._paras.append(text)
            self._para = None
        if self._say is not None and len(self._stack) < self._say:  # the say block is closed
            if self._paras:
                self.spoken.append((self._asked, self._paras, self._asked_mark))
            self._say, self._asked = None, ""
        if tag in ("td", "th") and self._cell is not None:
            self._row.append(re.sub(r"\s+", " ", "".join(self._cell)).strip())
            self._cell = None
        elif tag == "tr" and self.tables and self._row:
            head, rows, shots, marks = self.tables[-1]
            if self._head and not head:
                head.extend(self._row)
            else:
                rows.append(self._row)
                shots.append(self._shots)
                marks.append(self._mark)
        elif tag in ("title", "h1"):
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        muted = any(m for _, m in self._stack)
        if self._cell is not None and not muted:
            self._cell.append(data)
        if self._q is not None:
            self._q.append(data)
        if self._para is not None and not muted:
            self._para.append(data)


_QUOTED = re.compile(r"[\"“](.+?)[\"”]")
_NUMBERED = re.compile(r"^\d+[.)]\s*")
# A paragraph that answers a follow-up ("If she anchors on your current pay: "…"") rather than the question.
_FOLLOW_UP = re.compile(r"^[^\"“]{3,80}:\s*[\"“]")
# Coaching notes, which are read and never said. _CUE is unmistakable wherever a sentence starts; _LOOSE could open a
# spoken sentence too, so it counts only outside a quoted answer: after its closing quote, or as a paragraph of its own
# in a say block whose answer is quoted.
_CUE = (r"(?:Then stop(?=\.| and let (?:him|her|them)\b| there\b)|Keep in mind:|"
        r"If (?:he|she|they) (?:asks?|push(?:es)?|press(?:es)?)\b)")
_LOOSE = (r"(?:\(|If\b[^:\"“]{0,120}:\s*[\"“]|"
          r"(?:If|Keep in mind|Do not|Don['’]t|Never|Say|No|Only|Then|Nothing|Skim|Unverified)\b)")
_AT_CUE = re.compile(r"(?:^|(?<=[.!?…] )|(?<=[.!?…][\"”] ))" + _CUE)
_AFTER_QUOTE = re.compile(r"[.?!…][\"”]\s+(?=" + _LOOSE + ")")
_ANSWER_LEAST = 40   # characters: a shorter quote before a _LOOSE word is a term in a sentence, not the whole answer


def _split_note(text: str) -> tuple[str, str]:
    """(what to say, the coaching note after it); either may be empty."""
    cuts = [m.start() for m in [_AT_CUE.search(text)] if m]
    if text.startswith(('"', "“")):
        for m in _AFTER_QUOTE.finditer(text):
            upto = text[:m.start() + 2]
            # an even number of quote marks so far, so a quoted term inside the answer never cuts it
            if len(upto) >= _ANSWER_LEAST and sum(upto.count(q) for q in '"“”') % 2 == 0:
                cuts.append(m.end())
                break
    at = min(cuts, default=len(text))
    return text[:at].strip(), text[at:].strip()


def _spoken(question: str, paras: list[str], mark: Mark = NO_MARK) -> Card | None:
    """A card from a question heading and its say block: the question as quoted in the heading (else the heading,
    unnumbered), the paragraphs that answer it with the quote marks dropped (they're for reading, not saying)."""
    q = m.group(1).strip() if (m := _QUOTED.search(question)) else _NUMBERED.sub("", question).strip()
    quoted = any(p.startswith(('"', "“")) for p in paras)
    said, notes = [], []
    for p in paras:
        if _FOLLOW_UP.match(p) or (quoted and re.match(_LOOSE, p)):
            notes.append(p)
            continue
        say, note = _split_note(p)
        said.append(say)
        notes.append(note)
    answer = re.sub(r"\s+", " ", re.sub(r"[\"“”]", "", " ".join(said))).strip()
    return (Card(q, answer, ask=mark.ask, study=mark.study, heading=not m, note=" ".join(filter(None, notes)))
            if q and answer else None)


def _embed(src: str, base: Path) -> str:
    """An <img> source as a data: URI, so the slide carries its picture. A path is read from beside the sheet;
    a data: URI is kept; anything else (a web address) is left out, as nothing here goes online."""
    if src.startswith("data:"):
        return src
    if re.match(r"^[a-z][a-z0-9+.-]*:", src, re.I):
        return ""
    path = base / src
    if not path.is_file():
        raise SystemExit(f"the sheet shows {src}, but {path} isn't there")
    kind = mimetypes.guess_type(path.name)[0] or "image/png"
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def from_page(text: str, base: Path | None = None) -> tuple[str, list[Card]]:
    """(title, cards) from a hand-written prep sheet's HTML: every table whose header has a "Question" column and
    an "Answer" column gives one card a row, then every spoken answer (a question heading with a say block; see
    _Tables) one card. A question asked twice keeps its first answer. Pictures in a row (<img src>) go on its
    card, found beside the sheet (base; the working folder when none is given)."""
    page = _Tables()
    page.feed(text)
    base = base or Path.cwd()
    cards, seen = [], set()
    for head, rows, shots, marks in page.tables:
        low = [h.lower() for h in head]
        q = next((i for i, h in enumerate(low) if "question" in h), None)
        a = next((i for i, h in enumerate(low) if "answer" in h), None)
        if q is None or a is None:
            continue
        for row, srcs, mark in zip(rows, shots, marks, strict=True):
            if max(q, a) >= len(row):
                continue
            say, note = _split_note(row[a].strip())
            question, answer = row[q], say.strip("\"“”").strip()
            if question and answer and question.lower() not in seen:
                seen.add(question.lower())
                images = tuple(img for s in srcs if (img := _embed(s, base)))
                cards.append(Card(question, answer, images, ask=mark.ask, study=mark.study, note=note))
    for question, paras, mark in page.spoken:
        if (card := _spoken(question, paras, mark)) and card.question.lower() not in seen:
            seen.add(card.question.lower())
            cards.append(card)
    return page.title.strip(), cards


# A gradient per question, so each one looks different from the last.
THEMES = (("#ff6b6b", "#feca57"), ("#5f27cd", "#48dbfb"), ("#0abde3", "#10ac84"), ("#ee5253", "#a55eea"),
          ("#ff9f43", "#ee5253"), ("#1dd1a1", "#2e86de"), ("#f368e0", "#ff9f43"), ("#341f97", "#ff6b6b"),
          ("#00d2d3", "#5f27cd"), ("#feca57", "#10ac84"), ("#2e86de", "#f368e0"))
_CSS = f"body{{margin:0;width:{WIDTH}px;height:{HEIGHT}px;" + """overflow:hidden;display:flex;align-items:center;
justify-content:center;position:relative;color:#1d1d2b;background:linear-gradient(135deg,var(--a),var(--b));
font-family:-apple-system,"Segoe UI",Helvetica,sans-serif}
.blob{position:absolute;border-radius:50%;opacity:.25;background:#fff}
.b1{width:520px;height:520px;top:-200px;right:-140px}.b2{width:300px;height:300px;bottom:-120px;left:-80px}
.card{position:relative;width:1060px;background:rgba(255,255,255,.94);border-radius:28px;padding:44px 56px;
box-shadow:0 30px 60px rgba(0,0,0,.25)}
.pill{display:inline-block;background:linear-gradient(90deg,var(--a),var(--b));color:#fff;font-weight:700;
font-size:20px;letter-spacing:1.5px;text-transform:uppercase;padding:8px 18px;border-radius:999px;margin-bottom:18px}
h1{font-size:44px;line-height:1.2;margin:0 0 20px;font-weight:800}.q{font-size:26px;color:#5d5d78;margin:0 0 22px}
.note{font-size:19px;line-height:1.4;margin:14px 0 0;padding:10px 16px;border-left:5px solid #f59e0b;
border-radius:10px;background:rgba(245,158,11,.14)}
.big{font-size:60px;font-weight:800;margin:0 0 14px;color:var(--a);filter:brightness(.85)}
ul{list-style:none;margin:0;padding:0}
li{font-size:28px;line-height:1.35;margin:0 0 12px;padding-left:44px;position:relative;color:#33334d}
li:before{content:"";position:absolute;left:0;top:6px;width:24px;height:24px;border-radius:8px;
background:linear-gradient(135deg,var(--a),var(--b))}
.card.wide{width:1220px;padding:30px 40px}.cols{display:flex;gap:30px;align-items:center}
.cols ul{flex:1}.cols li{font-size:23px;line-height:1.35;margin:0 0 10px;padding-left:34px}
.cols li:before{top:4px;width:20px;height:20px;border-radius:6px}
.shots{width:640px;max-height:540px;display:flex;flex-direction:column;gap:12px}
.shots:has(img+img){height:540px}.shots img+img,.shots img:has(+img){flex:1 1 0}
.shots img{min-height:0;width:100%;object-fit:contain;background:#fff;border-radius:10px;
box-shadow:0 6px 18px rgba(0,0,0,.25)}
.bar{position:absolute;left:0;bottom:0;height:10px;background:rgba(255,255,255,.9);width:var(--p)}"""


# The prep sheets' own dark palette (prep/theme.css): page #0b0d17, panel #161928, text #e8eaf4, muted #949bb5.
_DARK_CSS = """body{color:#e8eaf4;background:radial-gradient(900px 600px at 85% 0,var(--a),transparent 60%),
radial-gradient(800px 600px at 0 100%,var(--b),transparent 60%),#0b0d17}
.blob{opacity:.08}.card{background:rgba(22,25,40,.94);box-shadow:0 30px 60px rgba(0,0,0,.6),0 0 0 1px #262a3d}
.q{color:#949bb5}.big{filter:none}li{color:#e8eaf4}.bar{background:rgba(232,234,244,.85)}"""


def resolve_theme(theme: str = "system", read=None) -> str:
    """"light" or "dark": the Mac's appearance when theme is "system" (macOS says "Dark" in AppleInterfaceStyle and
    has no such setting at all in Light), like the prep sheets that follow prefers-color-scheme."""
    if theme in ("light", "dark"):
        return theme
    if theme != "system":
        raise ValueError(f"theme must be light, dark or system, not {theme!r}")
    if read is None:
        def read():
            return subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True,
                                  text=True).stdout
    return "dark" if read().strip().lower() == "dark" else "light"


def _page_slide(label: str, body: str, n: int = 0, total: int = 1, wide: bool = False, dark: bool = False) -> str:
    """A slide: a white card (dark in the dark theme) on question n's gradient, with a bar along the bottom for how
    far along it is. A wide card has room for pictures beside the text."""
    a, b = THEMES[n % len(THEMES)]
    css = _CSS + (_DARK_CSS if dark else "")
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head>"
            f"<body style='--a:{a};--b:{b};--p:{100 * n / max(total, 1):.0f}%'>"
            "<div class='blob b1'></div><div class='blob b2'></div>"
            f"<div class='card{' wide' if wide else ''}'><div class='pill'>{_html.escape(label)}</div>{body}</div>"
            "<div class='bar'></div></body></html>")


def segments(cards: list[Card], title: str, pause: float = PAUSE, theme: str = "dark") -> list[Segment]:
    """What slidecast gets, in order: a title, then for each card the question, the hold (unless pause is 0) and
    the answer's pages, each read while it's on screen. theme is "light" or "dark" (see resolve_theme)."""
    e = _html.escape
    dark = theme == "dark"

    def _page(*a, **kw):
        return _page_slide(*a, dark=dark, **kw)
    how = (f"Answer each one out loud in the {pause:g} seconds after it's asked, then hear the answer."
           if pause else "A quick review: each question, then its answer.")
    out = [Segment(_page("Drill", f"<h1>{e(title)}</h1><p class='q'>{len(cards)} questions. {e(how)}</p>"),
                   INTERVIEWER, f"{len(cards)} questions. {how}")]
    total = len(cards)
    for n, c in enumerate(cards, 1):
        label = f"Question {n} of {total}"
        out.append(Segment(_page(label, f"<h1>{e(c.question)}</h1>", n, total), INTERVIEWER, c.question))
        if pause:
            out.append(Segment(_page(label, f"<p class='big'>Answer out loud</p><p class='q'>{e(c.question)}</p>"
                                            f"<p class='q'>{pause:g} seconds</p>", n, total), hold=pause))
        parts = pages(c.answer)
        for i, part in enumerate(parts, 1):
            more = f" · {i} of {len(parts)}" if len(parts) > 1 else ""
            text = "".join(f"<li>{e(s)}</li>" for s in part)
            body = f"<p class='q'>{e(c.question)}</p><ul>{text}</ul>"
            if c.images:  # the pictures the answer points at, beside it on every page
                shots = "".join(f"<img src='{e(u)}'>" for u in c.images)
                body = (f"<p class='q'>{e(c.question)}</p>"
                        f"<div class='cols'><ul>{text}</ul><div class='shots'>{shots}</div></div>")
            if c.note and i == len(parts):  # on screen once the answer is through; the voice never gets it
                body += f"<p class='note'>📝 Note: {e(c.note)}</p>"
            out.append(Segment(_page(f"{label} · answer{more}", body, n, total, wide=bool(c.images)),
                               ANSWERER, " ".join(part), tail=TAIL if i == len(parts) else BETWEEN))
    return out


class Voices:
    """One Kokoro model speaking each line in the voice its tag names ("[af_heart] Hello.")."""

    def __init__(self, tts):
        self.tts = tts

    def synthesize(self, text: str, out_path: Path) -> float:
        m = _TAG.match(text)
        if m:
            self.tts.voice, text = m.group(1), text[m.end():]
        return self.tts.synthesize(text, out_path)


def kokoro_env() -> dict[str, str]:
    """What Kokoro's first run on a computer needs in the environment: its English front end fetches a spaCy model
    with `uv pip install`, which refuses outside an activated virtual environment (jobwatch ui runs from one without
    activating it), so this names the one jobwatch runs in."""
    return {"VIRTUAL_ENV": sys.prefix} if sys.prefix != sys.base_prefix else {}


def _renderer():
    """slidecast's Playwright renderer when it's installed, otherwise a Chrome already on this computer."""
    if importlib.util.find_spec("playwright"):
        return None
    from slidecast import ChromeBinaryRenderer
    chrome = next((p for p in _CHROME if Path(p).exists()), None) or shutil.which("google-chrome") \
        or shutil.which("chromium")
    if not chrome:
        raise SystemExit("a drill needs a browser to draw its slides: pip install 'slidecast[playwright]' "
                         "(then: playwright install chromium), or install Chrome")
    return ChromeBinaryRenderer(chrome)


def render(segs: list[Segment], out: Path, tts=None, renderer=None) -> Path:
    """Write the video. tts and renderer default to Kokoro on this computer and _renderer(); tests pass fakes."""
    if importlib.util.find_spec("slidecast") is None:
        raise SystemExit("a drill video needs slidecast: pip install 'jobwatch[video]'")
    from slidecast import MLXKokoroTTS, Reel
    if tts is None:
        os.environ.update(kokoro_env())
    # A soft bed that dips under the voices, with a chime either end; slidecast composes them here, with numpy.
    reel = Reel(width=WIDTH, height=HEIGHT, tts=Voices(tts or MLXKokoroTTS(phonetic=SAY)),
                renderer=renderer if renderer is not None else _renderer(),
                music="compose", intro="compose", outro="compose", loudness=-16)
    for s in segs:
        if s.voice:
            reel.add(s.html, f"[{s.voice}] {s.line}", tail_pad=s.tail)
        else:
            reel.add(s.html, "", min_duration=s.hold)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Written beside it, then put in its place: a render stopped part way leaves the last good video, not a broken one.
    part = out.with_name(f".{out.stem}.part{out.suffix}")
    try:
        reel.render(part)
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)
        del reel  # Kokoro's weights go with it, so the cache cleared next holds them too
        _free_gpu()
    return out


def _free_gpu() -> None:
    """Give MLX's buffer cache back. Kokoro runs in this process, and a long-lived one would keep ~5 GB of GPU
    memory after the video, leaving the shared local model server (local-llm) too little on a 16 GB Mac: it ran
    out of GPU memory on a 3,000-token request. Collected first, so arrays nothing holds any more are in the cache."""
    mx = sys.modules.get("mlx.core")
    if mx is not None:
        gc.collect()
        mx.clear_cache()
