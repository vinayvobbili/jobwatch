"""A fit score's gaps in tiers: hard, soft or close, from the scorer, and always hard when a guardrail forbids the
claim (gaptier.py). A score with no tiers reads as it always did."""

import json
import re
import shutil
import subprocess
from types import SimpleNamespace as NS

import pytest
import yaml

from jobwatch import gaptier, prep
from jobwatch.score import requirement_rows
from jobwatch.scorecontext import Rule
from jobwatch.store import Store

from .test_page_js import page_const, page_function
from .test_prep import setup  # noqa: F401  (a fixture)


def row(rid, requirement, verdict="not_met", kind="must_have", **more):
    return {"id": rid, "requirement": requirement, "kind": kind, "verdict": verdict, "evidence": [], "reasoning": "r",
            **more}


AWS = "Hands-on AWS experience running production workloads"
LEAD = "Experience leading cross-functional programs"
WORDS = "Writing runbooks and design docs"  # not a trait line (softtraits.py would drop "Strong written communication")

FIT = {
    "score": 62.0, "must_haves_met": 2, "must_haves_total": 5, "summary": "Fair.", "flags": [],
    "gaps": [WORDS, AWS, LEAD],
    "requirements": [
        row("words", WORDS, "partial", tier="close"),
        row("aws", AWS, tier="hard"),
        row("lead", LEAD, "partial", tier="soft", covered_by="twenty years running large programs"),
        row("py", "Python", "met"),
    ],
}

def RULES(*patterns):
    return tuple(Rule(f"rule-{i}", re.compile(p, re.I)) for i, p in enumerate(patterns))


def test_each_gap_takes_the_scorer_s_tier_and_a_soft_one_says_what_covers_it():
    got = gaptier.tiers(FIT)
    assert got == [{"gap": WORDS, "tier": "close"}, {"gap": AWS, "tier": "hard"},
                   {"gap": LEAD, "tier": "soft", "covered_by": "twenty years running large programs"}]


def test_a_fit_with_no_tiers_is_left_exactly_as_it_was():
    old = {**FIT, "requirements": [{k: v for k, v in r.items() if k not in ("tier", "covered_by")}
                                   for r in FIT["requirements"]]}
    assert gaptier.tiers(old) == [] and gaptier.annotate(old) is old
    assert gaptier.annotate(None) is None
    assert gaptier.annotate({**old, "requirements": None}) == {**old, "requirements": None}


def test_a_gap_the_scorer_did_not_place_stays_untiered_beside_the_placed_ones():
    fit = {**FIT, "gaps": FIT["gaps"] + ["Familiarity with Umbrella tooling"]}
    assert [t["gap"] for t in gaptier.tiers(fit)] == [WORDS, AWS, LEAD]
    assert [(i["gap"], i["tier"]) for i in gaptier.ordered(gaptier.annotate(fit))] == [
        (AWS, "hard"), (LEAD, "soft"), (WORDS, "close"), ("Familiarity with Umbrella tooling", None)]


def test_a_joined_gap_is_tiered_part_by_part_and_a_soft_gap_by_its_requirement():
    fit = {**FIT, "gaps": [f"{AWS} · {LEAD}"]}
    assert [(t["gap"], t["tier"]) for t in gaptier.tiers(fit)] == [(AWS, "hard"), (LEAD, "soft")]
    soft = {**FIT, "gaps": [], "requirements": [row("x", "Kafka", "partial", "nice_to_have", tier="close"),
                                                row("y", "Go", "not_met", "nice_to_have", tier="hard")]}
    assert [(t["gap"], t["tier"]) for t in gaptier.tiers(soft)] == [
        ("Go (nice to have, missing)", "hard"), ("Kafka (nice to have, partly)", "close")]


def test_a_guardrail_makes_a_gap_hard_whatever_the_scorer_said():
    rules = RULES(r"\bAWS\b", r"never claimed")
    fit = {**FIT, "requirements": [row("aws", AWS, "partial", tier="soft", covered_by="years in the cloud"),
                                   *FIT["requirements"][2:]]}
    got = {t["gap"]: t for t in gaptier.tiers(fit, rules)}
    assert got[AWS]["tier"] == "hard" and "guardrails" in got[AWS]["covered_by"]
    assert got[LEAD]["tier"] == "soft"


def test_a_guardrail_makes_an_old_untiered_gap_hard_too():
    old = {"score": 50.0, "gaps": ["Deep AWS operations", LEAD], "requirements": []}
    assert gaptier.annotate(old, RULES(r"aws"))["gap_tiers"] == [
        {"gap": "Deep AWS operations", "tier": "hard", "covered_by": gaptier.GUARDRAIL_WHY}]
    assert gaptier.annotate(old, ()) is old


def test_the_gaps_come_out_hard_first_each_with_its_tier_in_words():
    fit = gaptier.annotate(FIT)
    assert [gaptier.say(i) for i in gaptier.ordered(fit)] == [
        f"{AWS} (hard gap)",
        f"{LEAD} (soft gap: twenty years running large programs)",
        f"{WORDS} (close gap)"]
    assert [i["gap"] for i in gaptier.ordered({"gaps": [WORDS, AWS]})] == [WORDS, AWS]  # none tiered: as they came
    assert gaptier.ordered(None) == []


def test_rules_come_from_the_guardrails_beside_the_profile(tmp_path):
    profile = tmp_path / "profile.yaml"
    profile.write_text("name: Jane Doe\n")
    assert gaptier.load_rules(profile) == () and gaptier.load_rules(None) == ()
    guard = tmp_path / "guardrails.yaml"
    guard.write_text(yaml.safe_dump({"forbidden": [{"id": "no-aws", "pattern": r"hands-on aws", "why": "never did"},
                                                   {"id": "bad", "pattern": "(unclosed"}]}))
    rules = gaptier.load_rules(profile)
    assert [r.id for r in rules] == ["no-aws"]
    assert gaptier.tiers({"gaps": [AWS], "requirements": []}, rules)[0]["tier"] == "hard"


def test_the_rows_a_scorer_makes_keep_the_tier_and_older_ones_have_none():
    made = NS(requirement_id="aws", kind="must_have", verdict="not_met", evidence=[], unverified_quotes=[],
              evidence_verified=True, reasoning="r", tier="soft", covered_by="ten years of platform work")
    old = NS(requirement_id="py", kind="must_have", verdict="met", evidence=["Python"], unverified_quotes=[],
             evidence_verified=True, reasoning="r")  # a shortlist-ai from before tiers: no such attributes
    plain = NS(**{**vars(made), "tier": None, "covered_by": ""})
    rows = requirement_rows(NS(requirements=[made, old, plain]), NS(requirements=[
        NS(id="aws", description=AWS), NS(id="py", description="Python")]))
    assert rows[0]["tier"] == "soft" and rows[0]["covered_by"] == "ten years of platform work"
    assert "tier" not in rows[1] and "tier" not in rows[2]


def test_a_stored_score_is_read_back_with_its_tiers_and_the_guardrails(tmp_path):
    path = tmp_path / "state.db"
    store = Store(path, gap_rules=RULES(r"\bterraform\b"))
    plain = {**FIT, "gaps": [WORDS, "Terraform at scale"], "requirements": [row("w", WORDS, "partial", tier="close")]}
    store.save_score("lever:initech:1", "cv.md:abc:scorer-1", plain)
    got = store.score("lever:initech:1", "cv.md:abc:scorer-1")
    assert [(t["gap"], t["tier"]) for t in got["gap_tiers"]] == [(WORDS, "close"), ("Terraform at scale", "hard")]
    assert [t["tier"] for t in store.scores("cv.md:abc:scorer-1")["lever:initech:1"]["gap_tiers"]] == ["close", "hard"]
    assert store.score("lever:initech:1", "cv.md:abc:scorer-1")["gaps"] == plain["gaps"]  # the stored gaps stay as made
    store.close()
    other = Store(path)
    assert [t["tier"] for t in other.score("lever:initech:1", "cv.md:abc:scorer-1")["gap_tiers"]] == ["close"]
    other.close()


def test_a_prep_sheet_lists_the_hard_gaps_first_with_their_tier(setup):  # noqa: F811
    from dataclasses import replace

    cfg, store, _ = setup
    job = store.add("Initech", "Staff Detection Engineer (R0123456)")
    sheet = replace(prep.build(cfg, store, job.key), fit=gaptier.annotate(FIT))
    md = prep.markdown(sheet).split("## Be ready to be honest about")[1]
    assert md.index(f"- {AWS} (hard gap)") < md.index(f"- {LEAD} (soft gap: twenty years") < md.index(
        f"- {WORDS} (close gap)")
    assert f"<li>{AWS} (hard gap)</li>" in prep.html(sheet)


GAPS = [f"{WORDS}", f"{AWS}", f"{LEAD} · Familiarity with Umbrella tooling"]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_orders_and_words_the_tiers_the_way_the_server_does(tmp_path):
    fit = {**gaptier.annotate({**FIT, "gaps": GAPS})}
    js = tmp_path / "tiers.js"
    js.write_text(page_function("splitGap") + page_const("GAP_TIERS") + page_const("gapRank")
                  + page_function("gapRows") + page_const("gapSay") + f"""
const fit = {json.dumps(fit)};
console.log(JSON.stringify(gapRows(fit, fit.gaps).map(gapSay)));
console.log(JSON.stringify(gapRows({{ gaps: ["B", "A"] }}, ["B", "A"]).map(r => r.text)));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    tiered, untiered = r.stdout.splitlines()
    assert json.loads(tiered) == [gaptier.say(i) for i in gaptier.ordered(fit)]
    assert json.loads(tiered)[-1] == "Familiarity with Umbrella tooling"
    assert json.loads(untiered) == ["B", "A"]
