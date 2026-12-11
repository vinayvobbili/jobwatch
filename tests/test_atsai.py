"""The ATS check's keywords read by a model (atsai.py): the model is faked; what it names is kept only when the posting
has it, kept per posting text, and the patterns read the posting when no model answers."""

import json

import pytest

from jobwatch import ats, atsai, config
from jobwatch.store import Store

POSTING = """About Initech
Initech builds forecasting tools for regional grocers.

What you'll do:
- Build evaluation frameworks for our ranking models and run experimentation at scale
- Own model serving and fine-tuning for the forecasting stack on Kubernetes

Nice to have:
- Experience with signal extraction from noisy sales data
"""
RESUME = """Casey Morgan
casey@example.com  7205550199

Experience
ML Engineer, Globex (2019-2024)
- Built an evaluation framework for demand models; ran K8s jobs for fine tuning

Education
BS Statistics, Boulder, CO

Skills
Python, Kubernetes
"""
REPLY = json.dumps({"must": ["evaluation frameworks", "model serving", "fine-tuning", "experimentation",
                             "Kubernetes", "quantum annealing"],
                    "nice": ["signal extraction", "Fine-tuning"]})


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    (tmp_path / "resume.txt").write_text(RESUME)
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: []\nresume: resume.txt\nstate: state.db\n")
    cfg = config.load(path)
    store = Store(cfg.state)
    job = store.add("Initech", "Senior ML Engineer", status="queued", description=POSTING)
    asked = []

    def ask(cfg, posting):
        asked.append(posting)
        return f"Here they are:\n{REPLY}", "Claude (test)"
    monkeypatch.setattr(atsai, "ask", ask)
    yield cfg, store, job.key, asked
    store.close()


def test_the_model_reads_plain_word_keywords_and_only_what_the_posting_has(ctx):
    cfg, store, key, asked = ctx
    r = ats.check(cfg, store, key)
    found = {f["term"] for f in r["found"]}
    missing = {m["term"]: m["kind"] for m in r["missing"]}
    # a plural, a hyphen and a catalog alias (K8s) still count
    assert {"evaluation frameworks", "fine-tuning", "Kubernetes"} <= found
    assert missing == {"model serving": "must", "experimentation": "must", "signal extraction": "nice"}
    assert "quantum annealing" not in json.dumps(r)  # the posting never says it
    assert r["terms_by"] == "Claude (test)" and "Keywords read by Claude (test)" in ats.render(r)
    ats.check(cfg, store, key)
    assert len(asked) == 1  # kept per posting text
    store.set_description(key, POSTING + "\n- Python a plus\n")
    ats.check(cfg, store, key)
    assert len(asked) == 2  # a changed posting is read again


def test_with_no_model_the_patterns_read_the_posting(ctx, monkeypatch):
    cfg, store, key, _ = ctx

    def unavailable(cfg, posting):
        raise atsai.NoModel("none")
    monkeypatch.setattr(atsai, "ask", unavailable)
    r = ats.check(cfg, store, key)
    assert r["terms_by"] == "" and "Keywords read by patterns" in ats.render(r)
    assert "Kubernetes" in {f["term"] for f in r["found"]}


@pytest.mark.parametrize("term, text, hit", [
    ("evaluation frameworks", "an evaluation framework", True),
    ("fine-tuning", "fine tuning", True),
    ("LLMs", "LLM agents", True),
    ("model serving", "model-serving", True),
    ("Go", "Google", False),
])
def test_a_term_matches_its_plural_and_hyphen_forms_as_whole_words(term, text, hit):
    assert bool(atsai.pattern(term).search(text)) is hit
