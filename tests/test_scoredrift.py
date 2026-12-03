"""`jobwatch scores --drift`: the fit scores' spread by week, by setup, over jobs scored twice and by the mix of roles,
and what the 90+ scores rest on. Read only."""

import json
from datetime import UTC, date, datetime

import pytest
import yaml

from jobwatch import cli, scoredrift
from jobwatch.store import Store

OLD = "cv.pdf:aaaaaaaaaaaa:scorer-11111111"
NEW = "cv.pdf:aaaaaaaaaaaa:scorer-11111111:context-cccccccccccc"


def _row(key, score, day, rid=OLD, who="claude:claude-sonnet-5-5", **fit):
    at = datetime(2026, 11, day, 15, tzinfo=UTC).isoformat()
    return scoredrift.parse(key, rid, json.dumps({"score": score, "scored_by": who, **fit}), at)


def test_parse_reads_the_id_and_who():
    r = _row("greenhouse:initech:1", 72.5, 3, NEW, who="agy:gemini-4-hydrogen-high")
    assert (r.resume, r.scorer, r.context, r.who, r.score) == ("aaaaaaaaaaaa", "11111111", "cccccccccccc",
                                                                "agy:gemini-4-hydrogen-high", 72.5)
    old = scoredrift.parse("k", "cv.pdf:bbbbbbbbbbbb", json.dumps({"score": 40}), "2026-10-01T12:00:00+00:00")
    assert (old.resume, old.scorer, old.context, old.who) == ("bbbbbbbbbbbb", "", "", scoredrift.UNLABELLED)
    kept = scoredrift.parse("k", OLD, json.dumps({"score": 40, "kept_from": "x"}), "2026-10-01T12:00:00+00:00")
    assert kept.copy


def test_spread_shares():
    s = scoredrift.spread([50, 80, 85, 90, 95])
    assert s == {"n": 5, "median": 85, "p80": 80, "p90": 40}
    assert scoredrift.spread([])["n"] == 0


def test_by_week_counts_first_scores_apart_and_leaves_copies_out():
    rows = [_row("a", 60, 2), _row("b", 70, 3), _row("a", 92, 10, NEW),
            _row("c", 91, 11, NEW, kept_from="x")]
    weeks = scoredrift.by_week(rows)
    assert [w["week"] for w in weeks] == [date(2026, 11, 2), date(2026, 11, 9)]
    assert weeks[1]["all"]["n"] == 1 and weeks[1]["first"]["n"] == 0  # a's rescore, and c is a copy
    assert weeks[1]["context"] == 100


def test_pairs_say_what_changed():
    rows = [_row("a", 60, 2), _row("b", 70, 3), _row("c", 50, 3),
            _row("b", 75, 4, who="agy:gemini-4-hydrogen-high"), _row("a", 92, 10, NEW)]
    ps = scoredrift.pairs(rows)
    assert [(p.old.key, p.changed, p.delta) for p in ps] == [("b", ("who",), 5.0), ("a", ("context added",), 32.0)]
    summary = dict(scoredrift.pair_summary(ps))
    assert summary["context added"]["into90"] == 1 and summary["who"]["mean"] == 5.0


def test_transitions_group_pairs_by_old_and_new_value():
    rows = [_row(k, 50, 2) for k in "abc"] + [_row(k, 70, 5, who="agy:gemini-4-hydrogen-high") for k in "ab"] \
        + [_row("c", 40, 6, who="local:local-server")]
    ts = dict(scoredrift.transitions(scoredrift.pairs(rows), "who", least=1))
    assert ts["claude:claude-sonnet-5-5 -> agy:gemini-4-hydrogen-high"]["mean"] == 20.0
    assert ts["claude:claude-sonnet-5-5 -> local:local-server"]["n"] == 1
    assert scoredrift.transitions(scoredrift.pairs(rows), "who") == []  # none with 5 pairs


def test_mix_reweights_the_after_share_to_the_before_mix():
    titles = {"s1": "Security Engineer", "s2": "Detection Engineer", "w1": "Software Engineer",
              "s3": "Security Analyst", "w2": "Backend Developer", "w3": "Platform Engineer"}
    rows = [_row("s1", 70, 2), _row("s2", 72, 2), _row("w1", 50, 2),
            _row("s3", 95, 20), _row("w2", 60, 20), _row("w3", 55, 20)]
    m = scoredrift.mix(rows, titles, date(2026, 11, 15))
    kinds = {k: (b, a) for k, b, a in m["kinds"]}
    assert kinds["security"][0]["n"] == 2 and kinds["security"][1]["p90"] == 100
    assert m["after"]["p90"] == 33
    assert m["reweighted_p90"] == 67  # 2/3 security (100%) + 1/3 software (0%)


def test_high_finds_rescored_jumps_and_quotes_from_outside_the_resume():
    reqs = [{"id": "py", "kind": "must_have", "verdict": "met", "evidence": ["Wrote Python services"]},
            {"id": "soar", "kind": "must_have", "verdict": "met", "evidence": ["Built SOAR playbooks"]},
            {"id": "go", "kind": "nice_to_have", "verdict": "not_met", "evidence": []}]
    rows = [_row("a", 64, 2), _row("a", 93, 10, NEW, requirements=reqs), _row("b", 95, 10, NEW, requirements=reqs[:1])]
    sources = {"resume": "Wrote Python services at Initech", "where based": "Based in Boulder, CO",
               "facts": "Built SOAR playbooks for Globex", "stories": ""}
    h = scoredrift.high(rows, 90, sources)
    assert (h["n"], h["rescored"], h["was_under80"], h["was_median"]) == (2, 1, 1, 64)
    assert h["few_musts"] == 2 and h["context"] == 2
    assert h["outside_jobs"] == 1 and h["outside_resume"] == {"facts": 1}
    assert h["doubtful"] == 2  # both rest on two must-haves or fewer
    local = [_row("d", 60, 2), _row("d", 94, 10, who="local:local-server", requirements=reqs * 2)]
    assert scoredrift.high(local)["local_more"] == 0  # under 80 before: already doubtful
    assert scoredrift.high(local[1:])["local_more"] == 1


def test_found_in_ignores_case_punctuation_and_elisions():
    assert scoredrift.found_in("built a SOAR ... playbooks", "Built a SOAR platform; wrote playbooks.")
    assert not scoredrift.found_in("built a SOAR ... runbooks", "Built a SOAR platform; wrote playbooks.")
    assert not scoredrift.found_in("Rust", "Python, Go")
    assert not scoredrift.found_in("", "anything")


@pytest.fixture
def watchlist(tmp_path):
    state = tmp_path / "state.db"
    s = Store(state)
    with s.db:
        for key, rid, score, day in (("greenhouse:initech:1", OLD, 62, 2), ("greenhouse:initech:1", NEW, 91, 20),
                                     ("greenhouse:globex:2", NEW, 55, 21)):
            s.db.execute("INSERT INTO scores (key, resume, result, scored_at) VALUES (?, ?, ?, ?)",
                         (key, rid, json.dumps({"score": score, "scored_by": "claude:claude-sonnet-5-5"}),
                          datetime(2026, 11, day, 15, tzinfo=UTC).isoformat()))
    s.close()
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({"companies": ["greenhouse:initech"], "state": str(state)}))
    return path, state


def test_cli_drift_prints_the_views_and_changes_nothing(watchlist, capsys):
    path, state = watchlist
    before = state.read_bytes()
    cli.main(["--config", str(path), "scores", "--drift", "--split", "2026-11-15"])
    out = capsys.readouterr().out
    assert "Fit scores by week made" in out
    assert "context added" in out and "under 80 -> 90+   1" in out
    assert "Job mix, first scores before 11/15" in out
    assert "jobs first seen from 11/15: 0, scored 0" in out
    assert "Newest scores of 90+: 1" in out
    assert state.read_bytes() == before
