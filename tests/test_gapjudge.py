"""A gap line that trips a guardrail is hard only when it really asks for the claim: a model reads it, and the
pattern is the answer with no model."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

from jobwatch import atsai, gapjudge, gaptier
from jobwatch.scorecontext import Rule

RULES = (Rule("no-kettle", re.compile(r"\bKettle Cloud\b", re.I), why="Never used Kettle Cloud."),)
ANY_OF = "Experience with a hosted model API (Alpha, Beta or Kettle Cloud)"
ONLY = "Runs production workloads on Kettle Cloud"


def cfg(rules=RULES):
    return SimpleNamespace(gap_rules=rules)


def test_a_model_overrules_the_pattern_on_a_list_of_alternatives(tmp_path, monkeypatch):
    asked = []

    def ask(_cfg, content):
        asked.append(content)
        return json.dumps({"verdicts": [{"item": 1, "needs": False}, {"item": 2, "needs": True}]})
    monkeypatch.setattr(gapjudge, "ask", ask)
    fit = {"gaps": [ANY_OF, ONLY], "requirements": [{"requirement": ANY_OF, "tier": "close"}]}
    state = tmp_path / "jobs.db"

    assert gapjudge.judge(cfg(), state, [fit]) == (2, 2)
    got = {t["gap"]: t["tier"] for t in gaptier.tiers(fit, RULES, gapjudge.load(state))}
    assert got == {ANY_OF: "close", ONLY: "hard"}
    assert gapjudge.judge(cfg(), state, [fit]) == (0, 0) and len(asked) == 1  # kept: asked once


def test_with_no_model_the_pattern_decides(tmp_path, monkeypatch):
    def none(_cfg, _content):
        raise atsai.NoModel("none")
    monkeypatch.setattr(gapjudge, "ask", none)
    fit = {"gaps": [ANY_OF]}
    state = tmp_path / "jobs.db"

    assert gapjudge.judge(cfg(), state, [fit]) == (1, 0)
    assert gaptier.tiers(fit, RULES, gapjudge.load(state))[0]["tier"] == "hard"


def test_an_edited_rule_is_asked_again_and_internal_rules_are_never_sent(tmp_path):
    edited = (Rule("no-kettle", RULES[0].pattern, why="Only ever read about Kettle Cloud."),)
    known = {gapjudge.key(ANY_OF, list(RULES)): False}
    assert gapjudge.pending([{"gaps": [ANY_OF]}], RULES, known) == []
    assert len(gapjudge.pending([{"gaps": [ANY_OF]}], edited, known)) == 1
    internal = (Rule("internal-name", RULES[0].pattern, internal=True),)
    assert gapjudge.pending([{"gaps": [ANY_OF]}], internal, {}) == []


def test_a_line_is_matched_once_per_rules_and_new_rules_match_it_again():
    # each read of a score asks again of the same lines: the answer is kept, but only for the rules it came from
    accented = "Runs workloads on Kéttle Cloud"
    assert gapjudge.tripped(accented, RULES) == list(RULES)       # matched with its accents dropped
    assert gapjudge.tripped(accented, RULES) == list(RULES)       # the kept answer is the same
    other = (Rule("no-teapot", re.compile(r"\bTeapot\b", re.I)),)
    assert gapjudge.tripped(accented, other) == []                # other rules: matched afresh
    assert gapjudge.tripped("Teapot fleet", other) == list(other)
    assert gapjudge.tripped(accented, RULES) == list(RULES)       # and back
    gapjudge.tripped(accented, RULES).clear()                     # a caller changing its list changes no kept answer
    assert gapjudge.tripped(accented, RULES) == list(RULES)


def test_a_reply_that_is_not_an_answer_keeps_nothing():
    items = [("k1", ANY_OF, list(RULES))]
    for reply in ("", "no idea", '{"verdicts": [{"item": 2, "needs": false}]}',
                  '{"verdicts": [{"item": 1, "needs": "no"}]}'):
        assert gapjudge.parse(reply, items) == {}
