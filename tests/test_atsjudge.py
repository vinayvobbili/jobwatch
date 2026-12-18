"""The keyword pass's judgement of your facts (atsjudge.py): each missing keyword shown, implied, absent or unsure as a
fake model reads them, with the quote checked against the facts and the proposed line against the fact it came from;
guardrails over any verdict; the page's check not waiting for the model; and the word match alone with no model."""

import json

import pytest

from jobwatch import ats, atsai, atsjudge, atswording, config
from jobwatch.store import Store

POSTING = """Requirements:
- Build retrieval systems for our support agents
- Design agent memory for long conversations
- Infrastructure as code with Terraform
- Own service ownership and service reliability
Nice to have:
- DataForge
"""
RESUME = """Jordan Rivera
jordan@example.com  3035550142

Experience
Platform Engineer, Globex (2019-2024)
- Wrote Python tooling for the deploy pipeline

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
      b_oncall: Ran the on-call rotation for the billing service and wrote its runbooks
      b_uptime: Kept the billing service at 99.9% uptime with automatic failover across two regions
"""
TERMS = {"must": ["retrieval systems", "agent memory", "Terraform", "service ownership", "service reliability"],
         "nice": ["DataForge"]}
# The model's answer: retrieval systems shown (a real quote); Terraform "shown" by a quote no fact has (an invention);
# agent memory unsure, the cache coming closest; service ownership implied, with a line drawn from its fact; service
# reliability implied, with a line that names a tool the fact doesn't (dropped: the quote stands in); DataForge absent.
JUDGED = {"keywords": [
    {"keyword": "retrieval systems", "verdict": "shown", "fact": "b_search",
     "quote": "vector-search pipeline over 2M support tickets"},
    {"keyword": "Terraform", "verdict": "shown", "fact": "b_cache",
     "quote": "Wrote Terraform modules for every service"},
    {"keyword": "agent memory", "verdict": "unsure", "fact": "b_cache", "quote": "Added a Redis cache"},
    {"keyword": "service ownership", "verdict": "implied", "fact": "b_oncall",
     "quote": "Ran the on-call rotation for the billing service",
     "wording": "Ran the on-call rotation and runbooks for the billing service"},
    {"keyword": "service reliability", "verdict": "implied", "fact": "b_uptime",
     "quote": "99.9% uptime with automatic failover across two regions",
     "wording": "Kept 99.99% uptime with PagerDuty"},
    {"keyword": "DataForge", "verdict": "absent", "why": "a platform none of the facts names"}]}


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


def test_each_keyword_lands_by_its_verdict_with_nothing_invented(ctx):
    cfg, store, key, calls = ctx
    r = ats.check(cfg, store, key, plans=False)
    m = by_term(r["missing"])
    shown = m["retrieval systems"]
    assert shown["sort"] == "judged" and shown["evidence"][0]["how"] == "judged"
    assert shown["said"] == "vector-search pipeline over 2M support tickets"
    implied = m["service ownership"]
    assert implied["sort"] == "judged" and implied["evidence"][0]["how"] == "implied"
    assert implied["said"] == "Ran the on-call rotation and runbooks for the billing service"
    # a line naming a tool and a figure the fact doesn't have is dropped: the fact's own words confirm it
    assert m["service reliability"]["said"] == "99.9% uptime with automatic failover across two regions"
    assert m["Terraform"]["sort"] == "ask" and "near" not in m["Terraform"]  # its quote is in no fact
    assert m["agent memory"]["sort"] == "ask"
    assert m["agent memory"]["near"] == {"id": "b_cache", "text": "Added a Redis cache",
                                         "where": "Platform Engineer, Globex"}
    assert (m["DataForge"]["sort"], m["DataForge"]["why"]) == ("absent", "a platform none of the facts names")
    assert (r["covered_n"], r["facts_by"], r["found_n"]) == (3, "Fake model", 0)  # the text count stays literal
    ats.check(cfg, store, key, plans=False)
    assert len(calls) == 1 and len(calls[0]) == 6  # one call for all of them, kept: a second check asks nothing


def test_add_confirms_with_the_proposed_line_and_not_true_of_me_still_works(ctx, monkeypatch):
    cfg, store, key, _ = ctx
    added = []
    monkeypatch.setattr(ats.tailor, "add_term", lambda c, s, k, term, **kw: added.append((term, kw)) or {"line": {}})
    ats.act(cfg, store, key, "add", "service ownership")
    assert added == [("service ownership", {"near": "b_oncall", "backed_by": ("b_oncall",),
                                            "said": "Ran the on-call rotation and runbooks for the billing service"})]
    with pytest.raises(ValueError, match="isn't one your facts show"):
        ats.act(cfg, store, key, "add", "DataForge")
    r = ats.act(cfg, store, key, "gap", "retrieval systems")
    assert by_term(r["missing"])["retrieval systems"]["sort"] == "gap"


def test_a_guardrail_wins_over_any_verdict(ctx, tmp_path):
    cfg, store, key, _ = ctx
    (tmp_path / "guardrails.yaml").write_text(
        "forbidden:\n  - id: no_retrieval\n    pattern: retrieval systems\n    why: never claimed\n")
    m = by_term(ats.check(cfg, store, key, plans=False)["missing"])
    assert (m["retrieval systems"]["sort"], m["retrieval systems"]["why"]) == ("absent", atsjudge.GUARDRAIL_WHY)


def test_the_page_never_waits_the_word_match_shows_until_the_verdicts_land(ctx):
    cfg, store, key, calls = ctx
    ats.check(cfg, store, key, plans=False, wait=False)  # asks on a thread of its own and answers at once
    job, _ = store.find(key)
    assert not atsjudge.running_at(atsjudge.where(store, job), 10)  # the thread is done
    later = ats.check(cfg, store, key, plans=False, wait=False)
    assert by_term(later["missing"])["service ownership"]["sort"] == "judged" and not later["facts_pending"]
    assert len(calls) == 1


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
    reply = json.dumps({"keywords": [
        {"keyword": "automated testing", "verdict": "shown", "fact": "a", "quote": "pytest suite run on every merge"},
        {"keyword": "service ownership", "verdict": "implied", "fact": "a", "quote": "on-call"},  # too short
        {"keyword": "Kubernetes", "verdict": "shown", "fact": "b", "quote": "Wrote a pytest suite"}]})  # never asked
    got = atsjudge.parse(reply, ["automated testing", "service ownership"], facts)
    assert got == {"automated testing": {"verdict": "shown", "id": "b", "quote": "pytest suite run on every merge",
                                         "wording": ""},
                   "service ownership": {"verdict": "unsure", "id": "", "quote": ""}}


def test_a_proposed_line_says_only_what_its_fact_does():
    fact = "Kept the billing service at 99.9% uptime with automatic failover across two regions"
    assert atswording.drawn_from("Kept billing at 99.9% uptime with automated failover", fact, "service reliability")
    for more in ("Kept 99.99% uptime", "Ran failover drills with PagerDuty", "Owned reliability for three teams"):
        assert atswording.drawn_from(more, fact, "service reliability") == ""
