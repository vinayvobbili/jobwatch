"""The keywords confirmed in terms.yaml reach the fit scorer as profile facts, under the facts' own checks."""

from __future__ import annotations

import yaml

from jobwatch import config, scorecontext

TERMS = {"terms": {
    "Terraform": {"said": "ran it on the billing platform"},
    "Ansible": {"said": "Ran it for Zorblat Industries across 40 sites"},
    "Python": {"backed_by": ["b1"]},
    "Kettle Cloud": {"said": "used it once at home"},
}}
PROFILE = {"name": "Sam Example", "roles": [{"id": "r1", "title": "Engineer", "org": "Initech",
                                             "bullets": {"b1": "Built the billing platform in Python"}}]}


def test_confirmed_terms_reach_the_scorer_with_the_facts(watchlist):
    base = watchlist.parent
    (base / "cv.md").write_text("Sam Example. Python engineer.")
    (base / "profile.yaml").write_text(yaml.safe_dump(PROFILE))
    (base / "guardrails.yaml").write_text(yaml.safe_dump(
        {"forbidden": [{"id": "no-kettle", "pattern": "Kettle Cloud", "why": "never used it"}]}))
    (base / "terms.yaml").write_text(yaml.safe_dump(TERMS))
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "resume": "cv.md", "scoring": {"context": "resume_facts"}}))
    cfg = config.load(watchlist)

    sent = scorecontext.current(cfg).text
    assert "Confirmed skill or keyword: Terraform (ran it on the billing platform)" in sent
    assert "Confirmed skill or keyword: Ansible" in sent and "Zorblat" not in sent  # a name nothing else says
    assert "keyword: Python" not in sent and "Kettle" not in sent  # on the resume already; forbidden

    before = scorecontext.context_id(cfg)
    (base / "terms.yaml").write_text(yaml.safe_dump({"terms": {**TERMS["terms"], "Grafana": {"backed_by": ["b1"]}}}))
    assert "keyword: Grafana" in scorecontext.current(cfg).text and scorecontext.context_id(cfg) != before
    assert "Terraform" not in scorecontext.build(cfg, "resume").text  # the resume alone sends no terms
