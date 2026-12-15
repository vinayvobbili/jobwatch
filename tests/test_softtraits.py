"""Personality traits aren't requirements: the scorer is told to skip them, and a stored score read back leaves them out
of its gaps, requirement rows and must-haves count without being rescored or changed (softtraits.py)."""

import json

import pytest
import yaml

from jobwatch import cli, config, score, softtraits
from jobwatch.score import brief, resume_id, soft_gaps
from jobwatch.softtraits import is_soft_trait, reconcile
from jobwatch.store import Store
from jobwatch.web import App

from .test_profilegaps import PROFILE, RESUME

SOFT = [
    "Positive mindset and can-do attitude",
    "Strong communication skills",
    "Excellent written and verbal communication skills",
    "Self-starter",
    "Self-motivated and able to work independently",
    "Team player",
    "Collaborative team player",
    "Passion for distributed systems",
    "Passionate about developer tools",
    "Growth mindset",
    "Fast learner",
    "A positive attitude",
    "Strong interpersonal skills",
    "Ability to work well in a team environment",
    "Strong analytical and problem-solving skills",
    "Positive mindset and can-do attitude (must-have, missing)",  # as score.soft_gaps words one
]
REQUIREMENTS = [
    "Technical writing: TDRs and design docs",
    "Experience partnering across product, data science and distributed teams",
    "Cross-team collaboration on platform migrations",
    "Strong communication with executive stakeholders about outages",
    "Mentoring junior engineers",
    "Python",
    "Team leadership of 5+ engineers",
    "Experience in a fast-paced environment shipping Kafka pipelines",
    "Analytical SQL",
    "",
    None,
]


@pytest.mark.parametrize("line", SOFT)
def test_a_trait_line_is_soft(line):
    assert is_soft_trait(line)


@pytest.mark.parametrize("line", [*REQUIREMENTS, "Kafka (nice to have, partly)"])
def test_a_line_with_a_skill_or_a_work_product_stays_a_requirement(line):
    assert not is_soft_trait(line)


def row(text, verdict="not_met", kind="must_have"):
    return {"id": text[:12].lower(), "requirement": text, "kind": kind, "verdict": verdict, "evidence": [],
            "evidence_verified": True, "reasoning": "why"}


def fit(rows, gaps, met, total, **more):
    return {"score": 61.5, "must_haves_met": met, "must_haves_total": total, "gaps": list(gaps), "summary": "ok",
            "flags": [], "requirements": rows, **more}


def test_soft_rows_leave_the_gaps_the_rows_and_the_count_and_the_score_stands():
    rows = [row("Python", "met"), row("Positive mindset and can-do attitude"), row("Kafka"),
            row("Strong communication skills", "partial"), row("Growth mindset", "met", "nice_to_have")]
    given = fit(rows, ["Positive mindset and can-do attitude", "Kafka", "Strong communication skills"], met=1, total=4)
    out = reconcile(given)
    assert out["gaps"] == ["Kafka"]
    assert [r["requirement"] for r in out["requirements"]] == ["Python", "Kafka"]
    assert (out["must_haves_met"], out["must_haves_total"]) == (1, 2)
    assert out["score"] == 61.5  # what the scorer made of them is still in the number
    assert out["soft_traits"] == ["Positive mindset and can-do attitude", "Strong communication skills",
                                  "Growth mindset"]
    assert given["gaps"] and len(given["requirements"]) == 5  # the stored fit isn't touched


def test_a_soft_must_have_that_was_met_leaves_both_counts():
    rows = [row("Python", "met"), row("Team player", "met"), row("Kafka")]
    out = reconcile(fit(rows, ["Kafka"], met=2, total=3))
    assert (out["must_haves_met"], out["must_haves_total"]) == (1, 2)


def test_a_score_with_no_rows_counts_each_soft_gap_out_of_the_total():
    given = {"score": 40.0, "must_haves_met": 3, "must_haves_total": 6, "summary": "ok", "flags": [],
             "gaps": ["Kafka", "Self-starter · Terraform", "Team player"]}
    out = reconcile(given)
    assert out["gaps"] == ["Kafka", "Terraform"]
    assert (out["must_haves_met"], out["must_haves_total"]) == (3, 4)
    assert out["soft_traits"] == ["Self-starter", "Team player"] and "requirements" not in out


def test_a_fit_with_no_soft_trait_is_the_same_object_and_reading_twice_changes_nothing():
    clean = fit([row("Python", "met"), row("Kafka")], ["Kafka"], met=1, total=2)
    assert reconcile(clean) is clean
    assert reconcile(None) is None
    dirty = fit([row("Python", "met"), row("Team player")], ["Team player"], met=1, total=2)
    once = reconcile(dirty)
    assert reconcile(once) is once
    assert once["gaps"] == [] and (once["must_haves_met"], once["must_haves_total"]) == (1, 1)


def test_counts_never_go_below_zero():
    out = reconcile({"score": 1.0, "must_haves_met": 0, "must_haves_total": 0, "gaps": ["Team player"]})
    assert (out["must_haves_met"], out["must_haves_total"]) == (0, 0)


def test_the_soft_gaps_fallback_no_longer_lists_a_trait():
    rows = [row("Growth mindset", "not_met", "nice_to_have"), row("Kafka", "not_met", "nice_to_have")]
    out = reconcile(fit(rows, [], met=0, total=0))
    assert soft_gaps(out) == ["Kafka (nice to have, missing)"]
    assert brief(out)["soft_gaps"] == ["Kafka (nice to have, missing)"]


# -- the scorer is told

def test_the_rule_is_added_to_the_job_prompt_whatever_its_text_and_only_once():
    shortlist = pytest.importorskip("shortlist_ai.prompts")
    plain = score.sent_prompts(None)
    assert plain["job_system"].startswith(shortlist.PROMPTS["job_system"].default.rstrip())
    assert plain["job_system"].endswith(f"{softtraits.RULE}\n{score.aireading.RULE}")  # (the posting's reading last)
    edited = score.sent_prompts({"job_system": "Pick requirements.", "score_system": "Judge."})
    # an edit that dropped shortlist-ai's guard line gets it back, whichever lines the installed version has
    judged = "\n".join(["Judge.", *score.guard_lines(shortlist.PROMPTS["score_system"].default)])
    assert edited == {"job_system": f"Pick requirements.\n{softtraits.RULE}\n{score.aireading.RULE}",
                      "score_system": judged}
    assert score.sent_prompts(edited)["job_system"] == edited["job_system"]


def test_the_rule_does_not_change_the_id_scores_are_kept_under(tmp_path):
    cv = tmp_path / "cv.md"
    cv.write_text("Jane Doe")
    assert resume_id(cv, {}) == resume_id(cv)  # resume_id only hashes the edited prompts, never the added line


def test_without_a_shortlist_ai_that_takes_prompts_nothing_is_added(monkeypatch):
    monkeypatch.setattr(score, "_editable_prompts", lambda: None)
    assert score.sent_prompts(None) == {}


# -- reading a stored score

def _scored(web, watchlist, rows, gaps, met, total):
    cli.main(["-c", str(watchlist), "fetch"])
    cv = watchlist.parent / "cv.md"
    cv.write_text(RESUME)
    (watchlist.parent / "profile.yaml").write_text(yaml.safe_dump(PROFILE))
    config.save(watchlist, {"resume": str(cv)})
    cfg = config.load(watchlist)
    rid = resume_id(cfg.resume)
    store = Store(cfg.state)
    store.save_score("lever:globex:aaaa-1111", rid, fit(rows, gaps, met, total))
    store.close()
    return cfg, rid


ROWS = [row("Python", "met"), row("Positive mindset and can-do attitude"), row("Passion for QuuxDB"), row("Barpy")]
GAPS = ["Positive mindset and can-do attitude", "Passion for QuuxDB", "Barpy"]


def test_the_store_reads_a_stored_score_without_its_traits_and_keeps_the_stored_one(web, watchlist):
    cfg, rid = _scored(web, watchlist, ROWS, GAPS, met=1, total=4)
    store = Store(cfg.state)
    for got in (store.score("lever:globex:aaaa-1111", rid), store.scores(rid)["lever:globex:aaaa-1111"]):
        assert got["gaps"] == ["Barpy"] and (got["must_haves_met"], got["must_haves_total"]) == (1, 2)
        assert got["score"] == 61.5 and not got.get("stale")
        assert len(got["soft_traits"]) == 2
    raw = json.loads(store.db.execute("SELECT result FROM scores").fetchone()["result"])
    assert raw["gaps"] == GAPS and raw["must_haves_total"] == 4 and "soft_traits" not in raw
    assert store.db.execute("SELECT count(*) FROM score_stale").fetchone()[0] == 0  # nothing marked for rescoring
    store.close()


def test_the_page_lists_the_gap_and_the_count_without_the_trait(web, watchlist):
    _scored(web, watchlist, ROWS, GAPS, met=1, total=4)
    shown = {j["key"]: j for j in App(watchlist).get_digest({})["jobs"]}["lever:globex:aaaa-1111"]["fit"]
    assert shown["gaps"] == ["Barpy"] and shown["must_haves_total"] == 2 and shown["score"] == 61.5
    assert shown["soft_traits"] == ["Positive mindset and can-do attitude", "Passion for QuuxDB"]


def test_show_prints_no_trait_gap(web, watchlist, capsys):
    _scored(web, watchlist, ROWS, GAPS, met=1, total=4)
    capsys.readouterr()
    cli.main(["-c", str(watchlist), "show", "aaaa-1111"])
    out = capsys.readouterr().out
    assert "missing [must] Barpy" in out and "must-haves 1/2" in out
    assert "[must] Positive mindset" not in out and "[must] Passion" not in out  # not listed as requirements
    assert "Not counted, personality traits a resume can't show" in out  # but said once, so the count is explained


def test_profile_gaps_tallies_no_trait(web, watchlist, capsys):
    _scored(web, watchlist, ROWS, GAPS, met=1, total=4)
    capsys.readouterr()
    cli.main(["-c", str(watchlist), "profile-gaps", "--min-jobs", "1", "--format", "json"])
    names = {t["term"] for t in json.loads(capsys.readouterr().out)["terms"]}
    assert "Barpy" in names and "QuuxDB" not in names  # "Passion for QuuxDB" is no skill gap
    cli.main(["-c", str(watchlist), "profile-gaps", "--job", "aaaa-1111"])
    out = capsys.readouterr().out
    assert "1 gaps" in out and "Positive mindset" not in out


def test_show_prompts_says_what_jobwatch_adds(web, watchlist, capsys):
    pytest.importorskip("shortlist_ai")
    cli.main(["-c", str(watchlist), "score", "--show-prompts"])
    assert softtraits.RULE in capsys.readouterr().out
