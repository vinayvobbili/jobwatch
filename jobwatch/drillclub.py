"""The questions of a drill that share an answer, found before anything is rendered, and said once.

Two questions that are really one ("Why one queue per region?", "What made you split the queue?") often carry the same
answer, copied or lightly reworded, and a drill that reads it twice is longer for nothing. `club(cards)` puts such
cards together: the first question, then the others shown and read after it ("Or asked as: ..."), then the answer once.

How it decides. In plain code, answers are compared sentence by sentence. A sentence is SAID by another answer when its
words are there in order; when it is a light rewording of one of its sentences (word-sequence similarity of at least
SAME_SENTENCE); or when nearly all of it is there in runs of several words, split or joined differently. A figure, an
added or dropped "not" or "never", or a near-copy that goes on to say LOST words the answer nowhere has, makes it a
different sentence. Sentences kept from several answers that tell the same (TOLD) are put in once. Two cards are
clubbed when the shorter
answer (at least MIN_WORDS words, unless the two are identical) has at most one sentence the longer one does not say,
and what it does say is at least SHARED of its words. Answers that only share a topic share few whole sentences, so
they stay apart. The longer answer is the one said; the one sentence only the shorter had is put into it where it
stood, never dropped, and listed for review, as is every sentence heard in other words. Every card of a group is held
against the answer actually said, never against another member, so A like B like C never clubs an unlike A and C.

An answer told again in other words shares too few runs for that. With a judge (`local_judge`, optional: a model
server on this computer, never anywhere else) the pairs that use much the same vocabulary are put to it, which says
whether one answer serves both questions and which sentences of the shorter the longer one doesn't say. The same rule
of at most one such sentence applies, and code overrules it on a sentence with a figure the longer answer lacks, with
a "not" its closest sentences there lack, or with hardly any of its words in them.
"""

from __future__ import annotations

import difflib
import html as _html
import json
import re
import urllib.parse
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from . import drill

SAME_SENTENCE = 0.78   # word-sequence similarity from which two sentences are one, lightly reworded
IN_RUNS = 0.85         # or this much of its words there in runs of RUN words or more, close together
RUN = 4
SHARED = 0.6           # of the shorter answer's words, at least this much is said by the longer one
MIN_WORDS = 15         # a shorter answer than this is clubbed only when the two are identical
MIN_REWORD = 5         # a shorter sentence than this is only ever matched word for word
CANDIDATE = 0.5        # a pair is put to the judge when this much of the shorter's vocabulary is in the longer's
MIN_VOCABULARY = 8     # and the shorter has at least this many words worth comparing
FAR = 0.5              # a sentence with less of its vocabulary than this in the closest sentences is not said there
LOST = 2               # a near-copy with this many words the other answer nowhere has says something of its own
TOLD = 0.6             # two kept sentences sharing this much of the shorter's vocabulary tell the same: kept once
JUDGED = 4             # at most this many longer answers are put to the judge for one card
WORDS_PER_SEC = 2.7    # about the voices' pace, for saying how much time clubbing saves
OR_ASKED = "Or asked as"
_NEGATIONS = frozenset("not no never none without cannot nor".split())
_NUMBERS = frozenset("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                     "sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety "
                     "hundred thousand million billion first second third half".split())
_STOP = frozenset("the and for that with was are but you this have has had from they them their its our can could not "
                  "when what how who why then than there here would will into out about over per each also just one "
                  "all any more most some such only own same other like get got make made did does done been being "
                  "were because before after where which while your his her she him".split())
_WORD = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+(?:'[^\W\d_]+)*")
_LOOPBACK = ("127.0.0.1", "localhost", "::1")


class JudgeUnavailable(RuntimeError):
    """The model that judges reworded answers can't be asked."""


Pair = tuple[str, str]                                    # (question, answer)
Judge = Callable[[Pair, Pair], "frozenset[int] | None"]   # (shorter, longer) -> the shorter's sentences not said, or
#                                                           None when one answer can't serve both


@dataclass(frozen=True)
class Overlap:
    """What of a shorter answer a longer one says."""

    share: float                              # of the shorter one's words
    extra: tuple[str, ...]                    # its sentences the longer one does not say
    reworded: tuple[tuple[str, str], ...]     # (its sentence, what the longer one says in its place)


@dataclass(frozen=True)
class Clubbed(drill.Card):
    """Several cards said as one. `question` is the first one's and `answer` the one said for all of them."""

    also: tuple[str, ...] = ()                        # the other questions, shown and read after the first
    members: tuple[Pair, ...] = ()                    # every card put in it, first first: (question, its own answer)
    extras: tuple[tuple[str, str], ...] = ()          # (question, a sentence only its answer had, put into `answer`)
    reworded: tuple[tuple[str, str, str], ...] = ()   # (question, its sentence, what is heard in its place)


def sentences(answer: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", answer.strip()) if s.strip()]


def words(text: str) -> list[str]:
    return _WORD.findall(text.replace("’", "'").lower())


def vocabulary(text: str) -> set[str]:
    """The words worth comparing, their common endings off."""
    return {re.sub(r"(?:ing|ed|es|s)$", "", w) if len(w) > 4 else w
            for w in words(text) if len(w) > 2 and w not in _STOP}


def _figures(tokens: Sequence[str]) -> list[str]:
    return sorted(t for t in tokens if t[0].isdigit() or t in _NUMBERS)


def _negations(tokens: Sequence[str]) -> int:
    return sum(t in _NEGATIONS or t.endswith("n't") for t in tokens)


def similarity(a: list[str], b: list[str]) -> float:
    """How alike two sentences' word lists are (0 to 1); 0 when a number or a negation differs, however alike."""
    if a == b:
        return 1.0
    if min(len(a), len(b)) < MIN_REWORD or _figures(a) != _figures(b) or _negations(a) != _negations(b):
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _run_in(needle: list[str], hay: list[str]) -> bool:
    return f" {' '.join(needle)} " in f" {' '.join(hay)} "


def _in_runs(mine: list[str], theirs: list[str]) -> float:
    """How much of `mine` stands in `theirs` in runs of RUN words or more, in order and close together; 0 when a figure
    or a negation is only on one side."""
    if len(mine) < MIN_REWORD:
        return 0.0
    found = [b for b in difflib.SequenceMatcher(None, mine, theirs, autojunk=False).get_matching_blocks()
             if b.size >= RUN]
    if not found:
        return 0.0
    span = theirs[found[0].b: found[-1].b + found[-1].size]
    held = [w for b in found for w in mine[b.a: b.a + b.size]]
    if len(span) > 2 * len(mine) or _figures(held) != _figures(mine) or _negations(span) != _negations(mine):
        return 0.0
    return len(held) / len(mine)


def closest(sentence: str, others: Sequence[str]) -> int:
    """Which of `others` has the most of the sentence's vocabulary."""
    mine = vocabulary(sentence)
    return max(range(len(others)), key=lambda i: (len(mine & vocabulary(others[i])), -i))


def said_in(sentence: str, answer: str) -> tuple[bool, str]:
    """(is the sentence said by the answer, the answer's sentence heard in its place: "" when it is there word for
    word, or not said)."""
    mine = words(sentence)
    if not mine or _run_in(mine, words(answer)):
        return True, ""
    heard = _near_copy(sentence, answer)
    if heard and len(vocabulary(sentence) - vocabulary(answer)) < LOST:
        return True, heard
    return False, ""


def _near_copy(sentence: str, answer: str) -> str:
    """The answer's sentence that is nearly this one, word for word; "" when none is."""
    mine, theirs = words(sentence), sentences(answer)
    score, best = max(((similarity(mine, words(s)), s) for s in theirs), default=(0.0, ""))
    if score >= SAME_SENTENCE:
        return best
    return theirs[closest(sentence, theirs)] if _in_runs(mine, words(answer)) >= IN_RUNS else ""


def overlap(short: str, long: str, unsaid: frozenset[int] | None = None) -> Overlap:
    """What `long` says of `short`: by code, or, with `unsaid` (a judge's list of the sentences it does not say), by
    that list for every sentence code doesn't find there itself."""
    total = said = 0
    extra, reworded = [], []
    for i, sentence in enumerate(sentences(short)):
        n = len(words(sentence))
        total += n
        found, heard = said_in(sentence, long)
        if not found and unsaid is not None and i not in unsaid and _could_say(sentence, long):
            found, heard = True, sentences(long)[closest(sentence, sentences(long))]
        if found:
            said += n
            if heard:
                reworded.append((sentence, heard))
        else:
            extra.append(sentence)
    return Overlap(said / total if total else 0.0, tuple(extra), tuple(reworded))


def _could_say(sentence: str, answer: str) -> bool:
    """False for what code won't take a judge's word on: a figure the answer lacks; a near-copy that goes on to say
    what the answer nowhere does; or, the answer's two closest sentences taken together, a "not" they don't have or
    hardly any shared vocabulary (a heading of a word or two, "That helped.", has too little to compare)."""
    if set(_figures(words(sentence))) - set(words(answer)):
        return False
    if _near_copy(sentence, answer) and len(vocabulary(sentence) - vocabulary(answer)) >= LOST:
        return False
    mine, theirs = vocabulary(sentence), sentences(answer)
    near = [theirs[i] for i in sorted(range(len(theirs)), key=lambda i: -len(mine & vocabulary(theirs[i])))[:2]]
    there = words(" ".join(near))
    if _negations(words(sentence)) and not _negations(there):
        return False
    return len(mine) < 3 or len(mine & vocabulary(" ".join(near))) / len(mine) >= FAR


def _enough(found: Overlap) -> bool:
    return len(found.extra) <= 1 and found.share >= SHARED


def candidate(short: str, long: str) -> bool:
    """True when two answers use enough of the same words to be worth a judge's look."""
    mine = vocabulary(short)
    return len(mine) >= MIN_VOCABULARY and len(mine & vocabulary(long)) / len(mine) >= CANDIDATE


def relate(short: Pair, long: Pair, judge: Judge | None = None) -> Overlap | None:
    """What `long`'s answer says of `short`'s when it can be said once for both; None when it can't."""
    if words(short[1]) == words(long[1]):
        return overlap(short[1], long[1])
    if len(words(short[1])) < MIN_WORDS:
        return None
    found = overlap(short[1], long[1])
    if _enough(found):
        return found
    if judge is None or not candidate(short[1], long[1]):
        return None
    unsaid = judge(short, long)
    if unsaid is None:
        return None
    found = overlap(short[1], long[1], unsaid)
    return found if _enough(found) else None


def _longest(pairs: Sequence[Pair]) -> int:
    """The answer to say: the longest, the earliest of equals."""
    return max(range(len(pairs)), key=lambda i: (len(words(pairs[i][1])), -i))


def fits(pairs: Sequence[Pair], judge: Judge | None = None) -> list[Overlap | None] | None:
    """When one answer (the longest) can be said for all of them: what it says of each (None for itself)."""
    at = _longest(pairs)
    out: list[Overlap | None] = []
    for i, pair in enumerate(pairs):
        found = None if i == at else relate(pair, pairs[at], judge)
        if i != at and found is None:
            return None
        out.append(found)
    return out


def _pair(card) -> Pair:
    return card.question, card.answer


def group(cards: Sequence, judge: Judge | None = None) -> list[list[int]]:
    """The cards (anything with a question and an answer) that share one, by position: [[first, then the others], ...],
    groups of two or more only. The longest answers come first: each card joins a longer one that can be said for it
    (plain code is tried on all of them, closest vocabulary first, then the judge on the closest JUDGED), or stands as
    one for shorter ones. So every member is held against the very answer said, never against another member."""
    pairs = [_pair(c) for c in cards]
    groups: dict[int, list[int]] = {}   # the card whose answer is said: the others that join it
    for i in sorted(range(len(pairs)), key=lambda i: (-len(words(pairs[i][1])), i)):
        mine = vocabulary(pairs[i][1])
        near = sorted(groups, key=lambda b: (-len(mine & vocabulary(pairs[b][1])), b))
        home = next((b for b in near if relate(pairs[i], pairs[b])), None)
        if home is None and judge is not None:
            close = [b for b in near if candidate(pairs[i][1], pairs[b][1])][:JUDGED]
            home = next((b for b in close if relate(pairs[i], pairs[b], judge)), None)
        if home is None:
            groups[i] = []
        else:
            groups[home].append(i)
    return sorted(sorted([base, *others]) for base, others in groups.items() if others)


def merge(base: str, others: Sequence[tuple[str, Sequence[str]]]) -> str:
    """`base` with the sentences only another answer has ((that answer, those sentences) each) put in after the sentence
    that stood before them there; one that is a said sentence and more takes that sentence's place."""
    out = sentences(base)
    for answer, extra in others:
        at = -1  # where in `out` the last sentence of `answer` that is already said sits
        for sentence in sentences(answer):
            if sentence in extra:
                inside = next((i for i, s in enumerate(out)
                               if len(words(s)) >= MIN_REWORD and _run_in(words(s), words(sentence))), None)
                if inside is None:
                    at += 1
                    out.insert(at, sentence)
                else:
                    at = inside
                    out[at] = sentence
            else:
                at = next((i for i, s in enumerate(out) if _run_in(words(sentence), words(s))), closest(sentence, out))
    return " ".join(out)


def _tells(kept: str, sentence: str) -> bool:
    """True when a sentence already kept from another answer tells this one too, in much the same words."""
    mine, theirs = vocabulary(sentence), vocabulary(kept)
    small = min(len(mine), len(theirs))
    return (small >= MIN_REWORD and len(mine & theirs) / small >= TOLD
            and not set(_figures(words(sentence))) - set(words(kept))
            and bool(_negations(words(sentence))) == bool(_negations(words(kept))))


def _once(extras: Sequence[str]) -> dict[str, str]:
    """{sentence: the kept sentence that tells it too} among the sentences only the other answers have: of two that
    tell the same, the longer is kept."""
    kept: list[str] = []
    told = {}
    for sentence in sorted(dict.fromkeys(extras), key=lambda s: -len(words(s))):
        if by := next((k for k in kept if _tells(k, sentence)), None):
            told[sentence] = by
        else:
            kept.append(sentence)
    return told


def combine(cards: Sequence[drill.Card], found: Sequence[Overlap | None]) -> Clubbed:
    """The cards as one, in the order given (`found` is what fits() gave for them): the first question leads, the
    longest answer is said, and every sentence only another one has is put into it, once when several of them tell
    the same."""
    at = _longest([_pair(c) for c in cards])
    told = _once([s for f in found if f for s in f.extra])
    said = merge(cards[at].answer, [(c.answer, [s for s in f.extra if s not in told])
                                    for c, f in zip(cards, found, strict=True) if f])
    also, seen = [], {" ".join(words(cards[0].question))}
    extras, reworded = [], []
    for card, over in zip(cards, found, strict=True):
        if (key := " ".join(words(card.question))) not in seen:
            seen.add(key)
            also.append(card.question)
        if over:
            extras += [(card.question, s) for s in over.extra if s not in told]
            reworded += [(card.question, s, told[s]) for s in over.extra if s in told]
            reworded += [(card.question, mine, theirs) for mine, theirs in over.reworded]
    images = tuple(dict.fromkeys(img for c in cards for img in getattr(c, "images", ())))
    return Clubbed(cards[0].question, said, images, tuple(also), tuple(_pair(c) for c in cards), tuple(extras),
                   tuple(reworded), note=" ".join(dict.fromkeys(c.note for c in cards if getattr(c, "note", ""))))


def club(cards: Sequence[drill.Card], judge: Judge | None = None) -> list[drill.Card]:
    """The review before a render: the cards with the ones that share an answer made one, where the first stood."""
    groups = group(cards, judge)
    lead = {g[0]: combine([cards[i] for i in g], fits([_pair(cards[i]) for i in g], judge)) for g in groups}
    gone = {i for g in groups for i in g[1:]}
    return [lead.get(i, c) for i, c in enumerate(cards) if i not in gone]


def accounts_for(card: drill.Card, question: str, answer: str) -> bool:
    """True when the card asks `question` and what it says leaves none of `answer` out: each sentence is said, or is
    one listed as heard in other words."""
    if question not in asked(card) and all(question != q for q, _ in getattr(card, "members", ())):
        return False
    heard = {mine for q, mine, _ in getattr(card, "reworded", ()) if q == question}
    return all(s in heard or said_in(s, card.answer)[0] for s in sentences(answer))


def asked(card: drill.Card) -> list[str]:
    """Every question a card asks."""
    return [card.question, *getattr(card, "also", ())]


def seconds_saved(card: drill.Card) -> float:
    """About how much shorter the video is for saying a clubbed card's answer once: the words not read again, and the
    quiet after each answer not repeated."""
    members = getattr(card, "members", ())
    if not members:
        return 0.0
    spared = sum(len(words(a)) for _, a in members) - len(words(card.answer))
    return max(0.0, spared / WORDS_PER_SEC + (len(members) - 1) * drill.TAIL)


def clock(seconds: float) -> str:
    return f"{round(seconds) // 60}:{round(seconds) % 60:02d}"


def report(cards: Sequence[drill.Card]) -> list[str]:
    """What was clubbed, as lines for a person, with the time saved and the sentences to review; empty when nothing
    was."""
    found = [c for c in cards if getattr(c, "members", ())]
    if not found:
        return []
    saved = sum(seconds_saved(c) for c in found)
    spared = sum(len(c.members) - 1 for c in found)
    lines = [f"Clubbed {spared} repeated answer{'s' * (spared != 1)} into {len(found)} "
             f"card{'s' * (len(found) != 1)}: about {clock(saved)} shorter."]
    for card in found:
        lines.append(f"- {card.members[0][0]}")
        lines += [f"    {OR_ASKED.lower()}: {q}" for q, _ in card.members[1:]]
        lines += [f"    review, a sentence kept from \"{q}\": {s}" for q, s in card.extras]
        lines += [f"    review, \"{q}\" now hears: {theirs}\n        in place of: {mine}"
                  for q, mine, theirs in card.reworded]
    return lines


def spoken_question(card: drill.Card) -> str:
    """What the asking voice says for a card: the question, then each other way it is asked."""
    also = getattr(card, "also", ())
    return " ".join([card.question, *(f"{OR_ASKED if i == 0 else 'Or'}: {q}" for i, q in enumerate(also))])


def question_body(card: drill.Card) -> str:
    """The body of a clubbed card's question slide: the first question large, the others listed under it."""
    e = _html.escape
    others = "".join(f"<li>{e(q)}</li>" for q in card.also)
    return f"<h1>{e(card.question)}</h1><p class='q'>{OR_ASKED.lower()}</p><ul>{others}</ul>"


def segments(cards: Sequence[drill.Card], title: str, pause: float = drill.PAUSE,
             theme: str = "dark") -> list[drill.Segment]:
    """drill.segments, with a clubbed card's question slide showing and saying every way it is asked."""
    out = drill.segments(list(cards), title, pause, theme)
    total, at = len(cards), 1  # out[0] is the title card
    for n, card in enumerate(cards, 1):
        if getattr(card, "also", ()):
            slide = drill._page_slide(f"Question {n} of {total}", question_body(card), n, total, dark=theme == "dark")
            out[at] = replace(out[at], html=slide, line=spoken_question(card))
        at += 1 + bool(pause) + len(drill.pages(card.answer))
    return out


_JUDGE_SYSTEM = (
    "You review the script of a spoken interview practice video, to stop it reading the same answer twice. You are "
    "strict: two answers about the same topic or system that tell different things are NOT the same answer. "
    "{reply_format}")
# Fixed, whatever an edited prompt says (see promptbook.py): read_verdict reads the reply as this JSON.
JUDGE_SYSTEM_FORMAT = "Reply with JSON only."
JUDGE_FORMAT = 'Reply exactly like {{"same": true, "missing": [2]}}.'
_JUDGE_ASK = """SHORT question: {short_q}
SHORT answer, sentence by sentence:
{numbered}

LONG question: {long_q}
LONG answer:
{long_a}

1. "same": true only if the two answers tell the same story or make the same main points, so that someone asked the
SHORT question could be given the LONG answer, and a listener would feel they heard the same answer twice.
2. "missing": the numbers of the SHORT sentences that state a fact, step, example, figure or claim the LONG answer does
not state in any words. A sentence the LONG answer states in other words is not missing.

{reply_format}"""


def judge_prompt(short: Pair, long: Pair, cfg=None) -> str:
    from . import promptbook
    numbered = "\n".join(f"{i}. {s}" for i, s in enumerate(sentences(short[1]), 1))
    return promptbook.render(cfg, "drill_judge", short_q=short[0], numbered=numbered, long_q=long[0], long_a=long[1])


def read_verdict(reply: str) -> frozenset[int] | None:
    """The sentences (from 0) a judge's reply says are missing; None for "not the same", or a reply that can't be
    read: a doubt keeps the cards apart."""
    if not (found := re.search(r"\{.*\}", reply, re.DOTALL)):
        return None
    try:
        data = json.loads(found.group(0))
        if data.get("same") is not True:
            return None
        return frozenset(int(n) - 1 for n in data["missing"])
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def _ask_local(system: str, prompt: str) -> str:
    from . import chat

    url = chat.local_url()
    host = urllib.parse.urlsplit(url).hostname or ""
    if host not in _LOOPBACK and not host.endswith(".localhost"):
        raise JudgeUnavailable(f"answers are only judged by a model on this computer; the local model address is {url}")
    body = {"model": "local", "temperature": 0, "max_tokens": 200,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    try:
        with chat._local_call("/chat/completions", body) as resp:
            return json.loads(resp.read())["choices"][0]["message"]["content"] or ""
    except (chat.ChatUnavailable, OSError, ValueError, KeyError, IndexError) as e:
        raise JudgeUnavailable(str(e)) from e


def local_judge(ask: Callable[[str, str], str] | None = None, cfg=None) -> Judge:
    """A judge that asks the model server on this computer (LOCAL_LLM_URL, a loopback address only), each pair once.
    `ask(system, prompt)` stands in for the server in tests. Raises JudgeUnavailable when it can't be asked. cfg: the
    watchlist, for its edited judge prompts (promptbook.py)."""
    from . import promptbook
    seen: dict[tuple[Pair, Pair], frozenset[int] | None] = {}
    system = promptbook.render(cfg, "drill_judge_system")

    def judge(short: Pair, long: Pair) -> frozenset[int] | None:
        if (short, long) not in seen:
            seen[short, long] = read_verdict((ask or _ask_local)(system, judge_prompt(short, long, cfg)))
        return seen[short, long]

    return judge
