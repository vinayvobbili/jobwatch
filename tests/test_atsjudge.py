"""The keyword pass's judgement of your facts (atsjudge.py): a missing keyword a fact shows in other words, as a fake
model reads them, with the quote checked against the facts; and the word match alone when no model answers."""

import json

import pytest

from jobwatch import ats, atsai, atsjudge, config
from jobwatch.store import Store

POSTING = """Requirements:
- Build retrieval systems for our support agents
- Design agent memory for long conversations
- Infrastructure as code with Terraform
"""
RESUME = """Jordan Rivera
jordan@example.com  3035550142

Experience
Platform Engineer, Globex (2019-2024)
- Wrote Python tooling for the on-call rotation

Education
BS Computer Science, Boulder, CO

Skills
Python
"""
PROFILE = """roles:
  - title: Platform Engineer
    org: Globex, Boulder, CO
    bullets:
      b_search: Built a vector-search pipeline over 2M support tickets so agents find past fixes
      b_cache: Added a Redis cache in front of the pricing API
"""
TERMS = {"must": ["retrieval systems", "agent memory", "Terraform"], "nice": []}
# The model's answer: retrieval systems shown (a real quote); Terraform "shown" by a quote no fact has (an invention);
# agent memory left out (a cache is related, not the same thing).
JUDGED = {"shown": [
    {"keyword": "retrieval systems", "fact": "b_search", "quote": "vector-search pipeline over 2M support tickets"},
    {"keyword": "Terraform", "fact": "b_cache", "quote": "Wrote Terraform modules for every service"}]}


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    (tmp_path / "resume.txt").write_text(RESUME)
    (tmp_path / "profile.yaml").write_text(PROFILE)
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: []\nresume: resume.txt\nstate: state.db\n")
    cfg = config.load(path)
    store = Store(cfg.state)
    job = store.add("Initech", "Senior Platform Engineer", status="queued", description=POSTING)
    monkeypatch.setattr(atsai, "ask", lambda cfg, posting: (json.dumps(TERMS), "Fake model"))
    calls: list[list[str]] = []

    def judge(cfg, terms, facts):
        calls.append(terms)
        return json.dumps(JUDGED), "Fake model"
    monkeypatch.setattr(atsjudge, "ask", judge)
    yield cfg, store, job.key, calls
    store.close()


def by_term(rows):
    return {r["term"]: r for r in rows}


def test_a_fact_the_model_quotes_moves_the_keyword_and_an_invented_or_related_one_stays_asked(ctx):
    cfg, store, key, calls = ctx
    r = ats.check(cfg, store, key, plans=False)
    missing = by_term(r["missing"])
    shown = missing["retrieval systems"]
    assert shown["sort"] == "judged" and shown["add"] == "retrieval systems"
    assert shown["evidence"][0]["id"] == "b_search"
    assert shown["evidence"][0]["text"] == "vector-search pipeline over 2M support tickets"
    assert missing["Terraform"]["sort"] == "ask"      # its quote is in no fact: dropped
    assert missing["agent memory"]["sort"] == "ask"   # related, not the same: the model left it out
    assert (r["covered_n"], r["facts_by"], r["found_n"]) == (1, "Fake model", 0)  # the text count stays literal
    ats.check(cfg, store, key, plans=False)
    assert len(calls) == 1  # kept: a second check asks nothing


def test_add_confirms_with_the_quoted_fact_and_not_true_of_me_still_works(ctx, monkeypatch):
    cfg, store, key, _ = ctx
    added = []
    monkeypatch.setattr(ats.tailor, "add_term", lambda c, s, k, term, **kw: added.append((term, kw)) or {"line": {}})
    ats.act(cfg, store, key, "add", "retrieval systems")
    quote = "vector-search pipeline over 2M support tickets"
    assert added == [("retrieval systems", {"near": "b_search", "said": quote, "backed_by": ("b_search",)})]
    with pytest.raises(ValueError, match="isn't one your facts show"):
        ats.act(cfg, store, key, "add", "Terraform")
    r = ats.act(cfg, store, key, "gap", "retrieval systems")
    assert by_term(r["missing"])["retrieval systems"]["sort"] == "gap"


def test_with_no_model_the_word_match_stands_and_says_no_more_than_it_knows(ctx, monkeypatch):
    cfg, store, key, _ = ctx

    def none(cfg, terms, facts):
        raise atsai.NoModel("no model")
    monkeypatch.setattr(atsjudge, "ask", none)
    r = ats.check(cfg, store, key, plans=False)
    assert {m["sort"] for m in r["missing"]} == {"ask"} and (r["covered_n"], r["facts_by"]) == (0, "")
    assert "no model checked for other wording" in ats.render(r)


def test_a_quote_is_kept_only_from_a_fact_that_has_it():
    facts = [{"id": "a", "text": "Ran the on-call rotation for the billing service", "where": ""},
             {"id": "b", "text": "Wrote a pytest suite run on every merge", "where": ""}]
    reply = json.dumps({"shown": [
        {"keyword": "automated testing", "fact": "a", "quote": "pytest suite run on every merge"},  # wrong id
        {"keyword": "incident response", "fact": "a", "quote": "on-call"},                         # too short
        {"keyword": "Kubernetes", "fact": "b", "quote": "Wrote a pytest suite"}]})                  # never asked
    got = atsjudge.parse(reply, ["automated testing", "incident response"], facts)
    assert got == {"automated testing": {"id": "b", "quote": "pytest suite run on every merge"}}
