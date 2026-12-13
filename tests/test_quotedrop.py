"""A verdict the scorer downgraded for one quote it couldn't find, beside quotes it did find, reads back as the model
judged it (quotedrop.py): from the stored score alone, with no model call and the stored score unchanged."""

import pytest

from jobwatch import quotedrop
from jobwatch.store import Store

LLM = "Experience integrating LLM APIs and frameworks and vector or search stores"
PY = "Python services in production"
K8S = "Kubernetes operations"
CLOUD = "AWS or GCP"
DOWNGRADE_LLM = ("'llm_apis': evidence not found in profile (“Built a LangGraph multi-agent system”); "
                 "downgraded met -> partial")
DOWNGRADE_CLOUD = "'cloud': evidence not found in profile (“Ran GCP for Initech”); downgraded met -> partial"


def stored() -> dict:
    """A score as shortlist-ai 0.3.1 saved it: the rows keep only the quotes found in the resume."""
    return {
        "score": 50.0, "must_haves_met": 1, "must_haves_total": 3, "gaps": [LLM, K8S], "summary": "s",
        "flags": [DOWNGRADE_LLM, DOWNGRADE_CLOUD, "missing must-have: k8s"],
        "requirements": [
            {"id": "llm_apis", "requirement": LLM, "kind": "must_have", "core": False, "verdict": "partial",
             "evidence": ["a LangGraph multi-agent system", "Skills: Claude API, pgvector"],
             "evidence_verified": False, "reasoning": "r", "tier": "close"},
            {"id": "python", "requirement": PY, "kind": "must_have", "core": False, "verdict": "met",
             "evidence": ["Skills: Python"], "evidence_verified": True, "reasoning": "r"},
            {"id": "k8s", "requirement": K8S, "kind": "must_have", "core": False, "verdict": "not_met",
             "evidence": [], "evidence_verified": True, "reasoning": "r"},
            # only a made-up quote: nothing found is left, so it stays downgraded
            {"id": "cloud", "requirement": CLOUD, "kind": "nice_to_have", "core": False, "verdict": "partial",
             "evidence": [], "evidence_verified": False, "reasoning": "r"},
        ],
    }


def weighted(requirements, judged=None):
    """shortlist-ai's weights (must-have 3, nice-to-have 1; met 1, partial 0.5), without its core caps."""
    weight = {"must_have": 3.0, "nice_to_have": 1.0}
    credit = {"met": 1.0, "partial": 0.5, "not_met": 0.0}
    total = sum(weight[r.kind] for r in requirements)
    return round(100 * sum(weight[r.kind] * credit[r.verdict] for r in requirements) / total, 1), []


@pytest.fixture
def scorer(monkeypatch):
    monkeypatch.setattr(quotedrop, "_scorer", lambda: weighted)


def test_a_must_have_with_quotes_found_is_met_again_and_leaves_the_gaps(scorer):
    fit = quotedrop.reconcile(stored())
    rows = {r["id"]: r for r in fit["requirements"]}
    assert rows["llm_apis"]["verdict"] == "met" and rows["llm_apis"]["evidence_verified"]
    assert "tier" not in rows["llm_apis"]
    assert fit["gaps"] == [K8S]
    assert (fit["must_haves_met"], fit["must_haves_total"]) == (2, 3)
    assert fit["score"] == 65.0  # (3 + 3 + 0 + 0.5) / 10
    assert ("'llm_apis': evidence not found in profile (“Built a LangGraph multi-agent system”); dropped, met kept "
            "on 2 quotes found") in fit["flags"]
    assert "missing must-have: k8s" in fit["flags"]
    assert fit["quotes_dropped"] == [f"{LLM}: met on the quotes found in your resume; a quote not found there was "
                                     "dropped, not counted"]


def test_a_verdict_resting_on_made_up_quotes_alone_stays_downgraded(scorer):
    fit = quotedrop.reconcile(stored())
    cloud = next(r for r in fit["requirements"] if r["id"] == "cloud")
    assert cloud["verdict"] == "partial" and not cloud["evidence_verified"]
    assert DOWNGRADE_CLOUD in fit["flags"]
    only_made_up = stored()
    only_made_up["requirements"][0]["evidence"] = []
    assert quotedrop.reconcile(only_made_up) == only_made_up


def test_reading_it_twice_changes_nothing_more(scorer):
    once = quotedrop.reconcile(stored())
    assert quotedrop.reconcile(once) == once


def test_without_the_scorer_or_with_verdicts_that_miss_the_score_the_number_is_left(monkeypatch):
    monkeypatch.setattr(quotedrop, "_scorer", lambda: None)
    fit = quotedrop.reconcile(stored())
    assert fit["score"] == 50.0 and fit["gaps"] == [K8S]
    assert fit["quotes_dropped"][0].endswith("(the score was not made again)")
    monkeypatch.setattr(quotedrop, "_scorer", lambda: weighted)
    off = {**stored(), "score": 61.0}  # not what its verdicts give: some other math made it
    assert quotedrop.reconcile(off)["score"] == 61.0


def test_the_store_reads_it_corrected_and_keeps_the_stored_score(scorer, tmp_path):
    store = Store(tmp_path / "state.db")
    store.save_score("lever:globex:aaaa-1111", "cv.pdf:111", stored())
    for got in (store.score("lever:globex:aaaa-1111", "cv.pdf:111"),
                store.scores("cv.pdf:111")["lever:globex:aaaa-1111"]):
        assert got["gaps"] == [K8S] and got["must_haves_met"] == 2
    assert store.scores("cv.pdf:111").for_min_fit("lever:globex:aaaa-1111")["score"] == 65.0
    raw = store.db.execute("SELECT result FROM scores").fetchone()["result"]
    assert "downgraded met -> partial" in raw and '"score": 50.0' in raw
