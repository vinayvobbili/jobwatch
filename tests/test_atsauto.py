"""Keywords you confirmed go on a tailored resume by themselves and a new one waits for a click (atsauto.py,
ats.auto_add: facts): resume-kit is faked, as in test_tailor.py."""

import json
import subprocess

import pytest

from jobwatch import ats, config, tailor
from jobwatch.store import Store
from jobwatch.web import App

from .test_tailor import FakeKit

LITERAL = "roles:\n  - title: Data Engineer\n    org: Globex\n    bullets:\n" \
          "      b_rag: Built RAG pipelines over support tickets\n"
OTHER = "roles:\n  - title: Data Engineer\n    org: Globex\n    bullets:\n" \
        "      b_search: Built semantic search over FAISS for support tickets\n"


class CapKit(FakeKit):
    """A resume-kit whose plan says what the real one does: a limit on some terms, a cap on the line."""

    def __init__(self, *a, limited=(), cap=8, **kw):
        super().__init__(*a, **kw)
        self.limited, self.cap = set(limited), cap

    def __call__(self, argv, *a, **kw):
        done = super().__call__(argv, *a, **kw)
        if len(argv) > 1 and argv[1] == "plan-terms":
            plans = []
            for p in json.loads(done.stdout):
                if p["term"] in self.limited:
                    p["limit"] = "a personal project"
                if len(self.terms) >= self.cap:
                    p["note"] = f"{len(self.terms) + 1} on the Key skills line: past {self.cap} it reads as stuffing"
                plans.append(p)
            return subprocess.CompletedProcess(argv, 0, json.dumps(plans), "")
        return done


@pytest.fixture
def ctx(watchlist, web):
    App(watchlist).post_fetch({})


NOTHING = "terms: {}\n"
CONFIRMED = "terms:\n  RAG:\n    said: Built RAG pipelines over support tickets\n"
AGENTS = "  Agents:\n    said: Built agents for the support desk\n"


def setup(watchlist, monkeypatch, facts, on=True, confirmed=CONFIRMED, **kit_args):
    (watchlist.parent / "profile.yaml").write_text(facts)
    (watchlist.parent / "terms.yaml").write_text(confirmed)
    if not on:
        watchlist.write_text(watchlist.read_text() + "\nats:\n  auto_add: off\n")
    fake = CapKit(**kit_args)
    monkeypatch.setattr(tailor.subprocess, "run", fake)
    monkeypatch.setattr(tailor.shutil, "which", lambda name: "/bin/" + name.rsplit("/", 1)[-1])
    cfg = config.load(watchlist)
    return cfg, Store(cfg.state), fake


def test_a_keyword_you_have_not_confirmed_waits_for_your_click(ctx, watchlist, monkeypatch):
    facts = LITERAL.replace("Built RAG pipelines", "Filed requests in Azure RAG, a product")
    cfg, store, fake = setup(watchlist, monkeypatch, facts, confirmed=NOTHING)
    seen = []
    run = tailor.subprocess.run

    def spy(argv, *a, **kw):
        seen.append(argv)
        return run(argv, *a, **kw)
    monkeypatch.setattr(tailor.subprocess, "run", spy)
    got = tailor.tailor(cfg, store, "c1")
    assert got["auto_added"] == [] and fake.terms == []
    assert not any("add-term" in argv for argv in seen)  # nothing that could write a confirmation
    rag = next(m for m in ats.check(cfg, store, "c1")["missing"] if m["add"] == "RAG")
    assert rag["literal"] and "Azure RAG" in rag["evidence"][0]["text"]  # offered, with the fact to judge
    ats.act(cfg, store, "c1", "add", "RAG")  # your click confirms it from that fact
    assert fake.terms == ["RAG"] and any("--backed-by" in argv for argv in seen)


def test_a_keyword_you_confirmed_is_added_and_listed_with_its_evidence(ctx, watchlist, monkeypatch):
    cfg, store, fake = setup(watchlist, monkeypatch, LITERAL)
    got = tailor.tailor(cfg, store, "c1")
    assert fake.terms and got["auto_added"] == fake.terms
    check = ats.check(cfg, store, "c1")
    added = check["auto_added"]
    assert [a["term"] for a in added] == fake.terms
    assert added[0]["evidence"][0]["how"] == "confirmed" and "RAG pipelines" in added[0]["evidence"][0]["text"]
    assert all(m["term"] != added[0]["for"] for m in check["missing"])  # printed: not a gap


def test_tailoring_raises_the_ats_score_from_facts_and_leaves_a_real_gap_open(ctx, watchlist, monkeypatch):
    cfg, store, fake = setup(watchlist, monkeypatch, LITERAL, on=False)
    tailor.tailor(cfg, store, "c1")
    before = ats.check(cfg, store, "c1")
    watchlist.write_text(watchlist.read_text().replace("auto_add: off", "auto_add: facts"))
    cfg = config.load(watchlist)  # the same resume, rebuilt with the setting at its default
    tailor.tailor(cfg, store, "c1")
    after = ats.check(cfg, store, "c1")
    assert after["score"] > before["score"] and fake.terms == ["RAG"]
    open_ask = [m["term"] for m in after["missing"] if m["sort"] == "ask"]
    assert open_ask and not set(open_ask) & set(fake.terms)  # no fact says them: still real gaps, nothing printed


def test_a_new_draft_is_given_the_checks_own_reading_of_the_posting_with_its_patterns(ctx, watchlist, monkeypatch):
    cfg, store, _ = setup(watchlist, monkeypatch, LITERAL)
    seen = {}
    run = tailor.subprocess.run

    def spy(argv, *a, **kw):
        if "--terms" in argv:
            seen["terms"] = json.loads(open(argv[argv.index("--terms") + 1], encoding="utf-8").read())
        return run(argv, *a, **kw)
    monkeypatch.setattr(tailor.subprocess, "run", spy)
    tailor.tailor(cfg, store, "c1")
    rows = {r["term"]: r for r in seen["terms"]}
    assert rows and all(r["kind"] in ("must", "nice", "mentioned") and r["pattern"] for r in rows.values())
    check = ats.check(cfg, store, "c1")  # the check's own JSON carries the same patterns
    assert all(m["pattern"] == rows[m["term"]]["pattern"] for m in check["missing"] if m["term"] in rows)


def test_a_keyword_a_fact_shows_only_in_other_words_is_not_added(ctx, watchlist, monkeypatch):
    cfg, store, fake = setup(watchlist, monkeypatch, OTHER, confirmed=NOTHING)
    tailor.tailor(cfg, store, "c1")
    assert fake.terms == []
    rag = next(m for m in ats.check(cfg, store, "c1")["missing"] if m["term"] == "RAG and vector search")
    assert rag["sort"] == "supported" and rag["literal"] is False


def test_a_keyword_a_fact_says_only_inside_a_hyphenated_word_is_not_added(ctx, watchlist, monkeypatch):
    # 12/18: a fact about a "<term>-compatible" product put the term on a Key skills line as a skill of the person's own
    cfg, store, fake = setup(watchlist, monkeypatch, LITERAL.replace("Built RAG pipelines", "Built RAG-ready indexes"),
                             confirmed=NOTHING)
    tailor.tailor(cfg, store, "c1")
    assert fake.terms == []
    rag = next(m for m in ats.check(cfg, store, "c1")["missing"] if m["term"] == "RAG and vector search")
    assert rag["literal"] is False and rag["evidence"][0]["how"] == "other words"


def test_off_in_the_watchlist_leaves_every_add_to_a_click(ctx, watchlist, monkeypatch):
    cfg, store, fake = setup(watchlist, monkeypatch, LITERAL, on=False)
    tailor.tailor(cfg, store, "c1")
    assert fake.terms == [] and ats.check(cfg, store, "c1")["auto_added"] == []


def test_a_keyword_with_a_limit_is_never_added_by_itself(ctx, watchlist, monkeypatch):
    cfg, store, fake = setup(watchlist, monkeypatch, LITERAL, limited={"RAG"})
    tailor.tailor(cfg, store, "c1")
    assert fake.terms == []


def test_the_line_stops_at_its_cap(ctx, watchlist, monkeypatch):
    cfg, store, fake = setup(watchlist, monkeypatch, LITERAL + "      b_ag: Built agents for the support desk\n",
                             confirmed=CONFIRMED + AGENTS, cap=1)
    tailor.tailor(cfg, store, "c1")
    assert len(fake.terms) == 1  # the second would be past the line's cap
    left = [m for m in ats.check(cfg, store, "c1")["missing"] if m["literal"]]
    assert len(left) == 1  # still offered: a click may add it


def test_undo_takes_it_off_and_it_is_not_added_again(ctx, watchlist, monkeypatch):
    cfg, store, fake = setup(watchlist, monkeypatch, LITERAL)
    tailor.tailor(cfg, store, "c1")
    term = fake.terms[0]
    back = ats.act(cfg, store, "c1", "remove", term)
    assert back["did"]["undone"] and fake.terms == [] and back["auto_added"] == []
    tailor.tailor(cfg, store, "c1")
    assert fake.terms == []
    ats.act(cfg, store, "c1", "add", term)  # your own click puts it back
    assert fake.terms == [term]
    ats.act(cfg, store, "c1", "remove", term)  # and taken off after a click, it stays off too
    tailor.tailor(cfg, store, "c1")
    assert fake.terms == []


@pytest.mark.parametrize("bad", ["facts please", 3, ["facts"]])
def test_a_wrong_setting_says_what_is_allowed(watchlist, bad):
    watchlist.write_text(watchlist.read_text() + f"\nats:\n  auto_add: {json.dumps(bad)}\n")
    with pytest.raises(config.ConfigError, match="auto_add"):
        config.load(watchlist)
