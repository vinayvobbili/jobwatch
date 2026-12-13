"""What you answered about a missing keyword is applied to the same keyword written another way (case, hyphen, plural,
a name of an any-of row) at every job; and a slash list or a team's description is no keyword (atsai.parse)."""

import json

import pytest

from jobwatch import atsai, atsterms
from jobwatch.store import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    yield s
    s.close()


def row(term):
    return {"term": term, "kind": "must", "count": 1, "found": False, "pattern": atsai.pattern(term)}


@pytest.mark.parametrize("answered, asked_again", [
    ("production-grade AI systems", "Production Grade AI System"),
    ("Data pipelines", "data-pipeline"),
    ("Experiment tracking", "experiment  tracking"),
])
def test_a_gap_and_an_ignored_word_hold_whatever_the_case_hyphen_or_plural(store, answered, asked_again):
    atsterms.remember(store, "job-a", answered, atsterms.GAP)
    r = row(asked_again)
    atsterms.sort([r], "job-b", store, None)
    assert r["sort"] == atsterms.GAP
    atsterms.remember(store, "job-a", answered, atsterms.IGNORED)
    r = row(asked_again)
    atsterms.sort([r], "job-a", store, None)
    assert r["sort"] == atsterms.IGNORED
    assert atsterms.forget(store, "job-a", asked_again) is True  # undo finds it by the other spelling too
    assert not atsterms.memory(store)["gaps"]


def test_an_answer_kept_under_the_old_plain_key_still_applies(store):
    old = {"ignored": {"fine-tuning": {"term": "fine-tuning", "jobs": ["job-a"], "at": "x"}},
           "gaps": {"production-grade ai systems": {"term": "production-grade AI systems", "at": "x"}}}
    atsterms._path(store).write_text(json.dumps(old))
    rows = [row("Fine tuning"), row("production grade AI system")]
    atsterms.sort(rows, "job-a", store, None)
    assert [r["sort"] for r in rows] == [atsterms.IGNORED, atsterms.GAP]


def test_an_answer_to_an_any_of_row_holds_when_a_later_job_lists_only_one_name(store):
    atsterms.remember(store, "job-a", "JAX / Quillon", atsterms.GAP)
    r = row("Quillon")
    atsterms.sort([r], "job-b", store, None)
    assert r["sort"] == atsterms.GAP


def test_a_slash_list_is_split_and_team_and_role_descriptions_are_dropped():
    posting = ("Experience in Forward Deployed Engineering / Solutions Engineering / early-stage startups / founding "
               "engineering teams. We use CI/CD and A/B testing; Docker/Kubernetes shops welcome.")
    reply = json.dumps({"must": ["Forward Deployed Engineering / Solutions Engineering / early-stage startups / "
                                 "founding engineering teams", "CI/CD", "A/B testing"],
                        "nice": ["Docker / Kubernetes"]})
    assert [t["term"] for t in atsai.parse(reply, posting)] == ["CI/CD", "A/B testing", "Docker", "Kubernetes"]
    assert atsai.split_names("Docker / Kubernetes") == ["Docker", "Kubernetes"]
    assert atsai.split_names("model serving/feature stores") == ["model serving", "feature stores"]
