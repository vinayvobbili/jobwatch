"""The ready bar (prepgate.py, `prepare.ats_floor`): a packet under it gets your confirmed keywords, one rebuild at most
(within the Claude caps, also in the batch's rounds), then "needs work"; the overnight run doesn't count it."""

from types import SimpleNamespace

import pytest

from jobwatch import applynext, ats, atsauto, atsterms, callbook, prepbatch, prepgate, prepnight, prepset, resumeredo
from jobwatch.config import ConfigError


def _check(found: int, total: int, missing=()) -> dict:
    return {"found_n": found, "total": total,
            "missing": [{"term": t, "sort": s} for t, s in missing]}


@pytest.fixture
def gate(tmp_path, monkeypatch):
    """The gate with its ATS check, keyword adds and rebuild faked: `checks` are the checks it reads, in turn."""
    w = SimpleNamespace(checks=[], added=[], redos=[], room=5.0, defer=0, resume="r1")
    cfg = SimpleNamespace(prepare=prepset.Prepare(ats_floor=70))
    monkeypatch.setattr(prepgate, "_path", lambda store, key: tmp_path / key / prepgate.FILE)
    monkeypatch.setattr(prepgate, "_resume", lambda cfg, store, key: w.resume)
    monkeypatch.setattr(ats, "check", lambda cfg, store, key, wait=True, general=True:
                        w.checks.pop(0) if len(w.checks) > 1 else w.checks[0])
    monkeypatch.setattr(atsauto, "run", lambda cfg, store, key: [{"term": t} for t in w.added])
    monkeypatch.setattr(prepbatch, "room", lambda cfg, store, now=None: (w.room, "" if w.room else "today's cap", None))
    monkeypatch.setattr(prepbatch, "quote", lambda store, jobs, batch: {"each": 0.4})

    def redo(cfg, store, key, note):
        if w.defer:
            w.defer -= 1
            raise callbook.Deferred()
        w.redos.append(note)
        w.resume = "r2"
        return {}
    monkeypatch.setattr(resumeredo, "redo", redo)
    w.cfg = cfg
    w.run = lambda: prepgate.run(cfg, None, "k1")
    return w


def test_a_packet_at_the_bar_is_ready_with_nothing_added_or_rebuilt(gate):
    gate.checks = [_check(8, 10)]
    assert gate.run().startswith("Ready: 80%")
    assert gate.redos == [] and prepgate.kept(None, "k1")["passed"] is True


def test_confirmed_keywords_go_on_first_and_lift_it_without_a_rebuild(gate):
    gate.checks = [_check(6, 10, [("Terraform", atsterms.SUPPORTED)]), _check(7, 10)]
    gate.added = ["Terraform"]
    assert "1 added" in gate.run()
    assert gate.redos == []


def test_one_rebuild_names_only_keywords_facts_show_then_it_needs_work(gate):
    missing = [("Terraform", atsterms.SUPPORTED), ("Kafka", atsterms.JUDGED), ("Rust", atsterms.ASK),
               ("COBOL", atsterms.GAP)]
    gate.checks = [_check(5, 10, missing), _check(6, 10, missing[2:])]
    said = gate.run()
    assert said.startswith("Needs work: 60%") and "Rust" in said
    assert len(gate.redos) == 1 and "Terraform, Kafka." in gate.redos[0]
    assert "Rust" not in gate.redos[0] and "COBOL" not in gate.redos[0]  # never asks for what no fact shows
    gate.run()  # judged again on the rebuilt resume: no second rebuild
    assert len(gate.redos) == 1
    under = prepgate.kept(None, "k1")
    assert under["passed"] is False and under["missing"] == ["Rust", "COBOL"]


def test_no_rebuild_when_the_claude_caps_leave_no_room(gate):
    gate.checks = [_check(5, 10, [("Terraform", atsterms.SUPPORTED)])]
    gate.room = 0.0
    gate.run()
    assert gate.redos == [] and "today's cap" in prepgate.kept(None, "k1")["why"]


def test_a_batch_rebuild_goes_on_in_the_next_round_and_never_starts_twice(gate):
    gate.checks = [_check(5, 10, [("Terraform", atsterms.SUPPORTED)])]
    gate.defer = 1
    with pytest.raises(callbook.Deferred):
        gate.run()
    assert prepgate.kept(None, "k1")["redo"] == "started"
    gate.room = 0.0  # the batch's answer came: the rebuild already began, so the cap check isn't asked again
    gate.run()
    assert len(gate.redos) == 1 and prepgate.kept(None, "k1")["redo"] == "done"


def test_no_bar_is_no_step(gate):
    gate.cfg = SimpleNamespace(prepare=prepset.Prepare(ats_floor=0))
    assert prepgate.run(gate.cfg, None, "k1") == "No bar set"


def test_the_setting_is_checked(tmp_path):
    assert prepset.parse({}, tmp_path).ats_floor == 70
    assert prepset.parse({"ats_floor": 80}, tmp_path).ats_floor == 80
    assert prepset.parse({"ats_floor": False}, tmp_path).ats_floor == 0
    with pytest.raises(ConfigError, match="ats_floor"):
        prepset.parse({"ats_floor": 140}, tmp_path)


def test_the_night_counts_only_packets_at_the_bar_and_names_the_rest(monkeypatch):
    def entry(key, fit):
        job = SimpleNamespace(key=key, display_company="Initech", title=f"Engineer {key}")
        return SimpleNamespace(entry=SimpleNamespace(job=job, fit={"score": fit}, duplicate=None, record={}), hold="")
    ranked = [entry("a", 95), entry("b", 90), entry("c", 85)]
    monkeypatch.setattr("jobwatch.watch.queue", lambda cfg, store: [])
    monkeypatch.setattr(applynext, "order", lambda cfg, store, q: SimpleNamespace(ranked=ranked, not_now=[]))
    monkeypatch.setattr(prepnight.prepnotes, "redo_keys", lambda store: {})
    monkeypatch.setattr(prepnight, "_packet_done", lambda cfg, store, key: key in ("a", "b"))
    monkeypatch.setattr(prepgate, "state", lambda cfg, store, key: {"percent": 50, "floor": 70, "missing": ["Go"]}
                        if key == "b" else None)
    cfg = SimpleNamespace(prepare=prepset.Prepare(overnight=prepset.Overnight(on=True, ready=3, min_fit=80)))
    got = prepnight.pick(cfg, None, {})
    assert got["shelf"] == 1 and [p["key"] for p in got["picked"]] == ["c"]
    assert any(left["why"] == "Needs work: 50% of the keywords (bar 70%), missing Go" for left in got["left"])
