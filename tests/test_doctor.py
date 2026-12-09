"""`jobwatch doctor`: the UI log's errors grouped by root cause, the draft requests it logged, the local model probe
(cold or warm), the launchd job, and one sentence for a likely cause. On a copy of an invented log (Initech)."""

import json
import plistlib
import shutil
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobwatch import chat, cli, config, doctor, localmodel
from jobwatch.store import Store

FIXTURE = Path(__file__).parent / "fixtures" / "ui_log.txt"
NOW = datetime(2026, 12, 2, 12, 0)
TODAY = datetime(2026, 12, 2)
PRIVATE = ("I like platform work", "ashby:initech:c1")  # in the log, and never in the report


@pytest.fixture
def log(tmp_path):
    path = tmp_path / "jobwatch-ui.log"
    shutil.copy(FIXTURE, path)
    return path


@pytest.fixture
def cfg(watchlist):
    return config.load(watchlist)


@pytest.fixture
def store(cfg):
    s = Store(cfg.state)
    yield s
    s.close()


def causes(read):
    return {g["cause"]: g["count"] for g in read["errors"]}


def test_errors_are_grouped_by_root_cause_with_the_pipe_fallout_folded(log):
    read = doctor.read_log(log)
    got = causes(read)
    # the hang-up line, its traceback (which chains a second BrokenPipe), the draft that says client-gone and the
    # "client gone" line: one group, each counted once
    assert got[doctor.CLIENT] == 3
    assert got["TimeoutError: timed out"] == 2 and got["ConnectionError: server 7 refused"] == 1
    assert got["ValueError"] == 1
    assert not any("Traceback" in c or "Errno" in c or "File " in c for c in got)
    assert [g["count"] for g in read["errors"]] == sorted((g["count"] for g in read["errors"]), reverse=True)


def test_a_group_says_when_it_was_last_written(log):
    last = {g["cause"]: g["last"] for g in doctor.read_log(log)["errors"]}
    assert last[doctor.CLIENT] == datetime(2026, 12, 2, 9, 20)
    assert last["TimeoutError: timed out"] == datetime(2026, 12, 2, 9, 27)


def test_since_cuts_the_log_and_leaves_out_what_came_before_the_first_time(log):
    read = doctor.read_log(log, doctor.cutoff("today", NOW))
    assert causes(read)["TimeoutError: timed out"] == 1  # the 12-01 one is cut
    assert "ConnectionError: Max retries exceeded" not in causes(read)  # written before the log had times
    assert len(read["drafts"]) == 5 and read["dated"] is True  # the 12-01 one is cut
    assert len(doctor.read_log(log, doctor.cutoff("1h", NOW))["drafts"]) == 0


def test_a_log_from_before_times_is_read_whole(tmp_path, log):
    old = tmp_path / "old.log"
    old.write_text(log.read_text().split("2026-12-01T16:30")[0])  # as the log was before the UI wrote times
    read = doctor.read_log(old, doctor.cutoff("today", NOW))
    assert read["dated"] is False and causes(read) == {doctor.CLIENT: 1,
                                                       "ConnectionError: Max retries exceeded": 1}


def test_no_log_is_none(tmp_path):
    assert doctor.read_log(tmp_path / "missing.log") is None


@pytest.mark.parametrize("text, expected", [
    ("", None), ("today", datetime(2026, 12, 2)), ("30m", datetime(2026, 12, 2, 11, 30)),
    ("2h", datetime(2026, 12, 2, 10)), ("1d", datetime(2026, 12, 1, 12)),
])
def test_since(text, expected):
    assert doctor.cutoff(text, NOW) == expected


def test_a_bad_since_says_what_it_takes():
    with pytest.raises(ValueError, match="today, or a time ago"):
        doctor.cutoff("lately", NOW)


def fake_probe(**found):
    base = {"url": "http://127.0.0.1:8010/v1", "reachable": True, "model": "gemma", "first_s": 0.6, "second_s": None,
            "cold": False, "busy": False, "error": ""}
    return lambda url: {**base, **found}


def no_launchd(url):
    return {"label": "io.example.local-llm", "state": "running", "pid": 321, "exit": "(never exited)"}


def report(cfg, store, log, probe, since="today", drafts=10):
    return doctor.run(cfg, store, since=since, drafts=drafts, log=log, probe=probe, now=NOW, launchd=no_launchd)


def test_the_last_drafts_come_slowest_first_with_their_outcome(cfg, store, log):
    rep = report(cfg, store, log, fake_probe())
    assert [d["ms"] for d in rep["drafts"]] == [120004, 27500, 800, 580, 40]
    assert [d["outcome"] for d in rep["drafts"]] == ["client-gone", "ok", "error", "ok", "error"]
    assert [d["ms"] for d in report(cfg, store, log, fake_probe(), drafts=2)["drafts"]] == [800, 40]  # the last 2


def test_a_first_call_over_ten_seconds_that_the_next_beats_is_a_cold_model(monkeypatch):
    times = iter([27.5, 0.58])
    monkeypatch.setattr(localmodel, "running_model", lambda url: "gemma")
    monkeypatch.setattr(chat, "local_busy", lambda: False)
    monkeypatch.setattr(doctor, "_timed", lambda ask: next(times))
    got = doctor.probe_model("http://127.0.0.1:8010/v1", ask=lambda: "ok")
    assert (got["first_s"], got["second_s"], got["cold"]) == (27.5, 0.58, True)


def test_a_slow_model_that_stays_slow_is_not_cold(monkeypatch):
    times = iter([27.5, 26.0])
    monkeypatch.setattr(localmodel, "running_model", lambda url: "gemma")
    monkeypatch.setattr(chat, "local_busy", lambda: False)
    monkeypatch.setattr(doctor, "_timed", lambda ask: next(times))
    assert doctor.probe_model("http://127.0.0.1:8010/v1", ask=lambda: "ok")["cold"] is False


def test_a_fast_first_call_is_not_asked_twice(monkeypatch):
    times = iter([0.6])
    monkeypatch.setattr(localmodel, "running_model", lambda url: "gemma")
    monkeypatch.setattr(chat, "local_busy", lambda: False)
    monkeypatch.setattr(doctor, "_timed", lambda ask: next(times))
    got = doctor.probe_model("http://127.0.0.1:8010/v1", ask=lambda: "ok")
    assert got["second_s"] is None and got["cold"] is False


def test_a_server_that_does_not_answer_is_not_reachable(monkeypatch):
    monkeypatch.setattr(localmodel, "running_model", lambda url: None)
    got = doctor.probe_model("http://127.0.0.1:8010/v1", ask=lambda: pytest.fail("no completion when down"))
    assert got["reachable"] is False and got["first_s"] is None


def test_a_server_that_is_up_but_cannot_complete_says_how(monkeypatch):
    monkeypatch.setattr(localmodel, "running_model", lambda url: "gemma")
    monkeypatch.setattr(chat, "local_busy", lambda: False)

    def refuse():
        raise chat.ChatUnavailable("the local model server said 500: out of memory")
    got = doctor.probe_model("http://127.0.0.1:8010/v1", ask=refuse)
    assert got["reachable"] is True and "out of memory" in got["error"]


def test_the_probe_reads_the_url_the_chat_uses_not_a_port_of_its_own(cfg, store, log, monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_URL", "http://127.0.0.1:9123/v1")
    seen = []
    doctor.run(cfg, store, log=log, probe=lambda url: seen.append(url) or fake_probe()(url), launchd=no_launchd)
    assert seen == ["http://127.0.0.1:9123/v1"]


def test_the_cold_rule_names_a_client_that_gave_up_before_a_cold_model(cfg, store, log):
    rep = report(cfg, store, log, fake_probe(first_s=27.5, second_s=0.58, cold=True))
    assert rep["likely_cause"].startswith("the extension gave up waiting (120 s) before a cold local model answered")
    assert "27.5 s" in rep["likely_cause"] and "0.6 s" in rep["likely_cause"]
    assert "likely cause: the extension gave up" in "\n".join(doctor.render(rep, NOW))


def test_a_warm_model_after_a_hang_up_is_busy_or_loading(cfg, store, tmp_path):
    path = tmp_path / "ui.log"
    path.write_text("2026-12-02T09:10:01 jobwatch ui: ext /ext/draft backend=local ms=5000 outcome=client-gone\n")
    assert "busy or loading" in report(cfg, store, path, fake_probe())["likely_cause"]
    assert "probe took 0.6 s now" in report(cfg, store, path, fake_probe())["likely_cause"]
    assert "ran past the 120 s" in report(cfg, store, FIXTURE, fake_probe())["likely_cause"]


def test_a_server_that_is_down_comes_before_every_other_cause(cfg, store, log):
    rep = report(cfg, store, log, fake_probe(reachable=False, model=None, first_s=None, error="no answer"))
    assert rep["likely_cause"].startswith("the local model server is not answering")
    assert "NOT reachable" in "\n".join(doctor.render(rep, NOW))


def test_a_model_server_nothing_uses_is_no_cause():
    """A fresh install on Claude, with no errors, was told its local model server was down and to run launchctl."""
    scoring = {"steps": [{"step": "claude:claude-sonnet-5-5", "paused": ""}], "credit": [], "chat": "claude"}
    down = {"reachable": False, "cold": False, "first_s": None}
    assert doctor.likely_cause([], [], down, scoring) == ""
    assert "not answering" in doctor.likely_cause([], [], down, {**scoring, "chat": "local"})


def test_no_cause_without_a_match(cfg, store, tmp_path):
    quiet = tmp_path / "quiet.log"
    quiet.write_text("2026-12-02T09:10:01 jobwatch ui: ext /ext/draft backend=local ms=900 outcome=ok\n")
    rep = report(cfg, store, quiet, fake_probe())
    assert rep["likely_cause"] == "" and doctor.render(rep, NOW)[-1].startswith("likely cause: none found")


@pytest.mark.parametrize("line, cause", [
    ("2026-12-02T09:10:01 jobwatch ui: ext /ext/draft backend=claude:claude-sonnet-5-5 ms=900 outcome=error "
     "error=BadRequestError msg=Your credit balance is too low to access the API", "credit or quota is used up"),
    ("2026-12-02T09:10:01 jobwatch ui: ext /ext/draft backend=claude:claude-sonnet-5-5 ms=60000 outcome=error "
     "error=APITimeoutError msg=Request timed out", "an API call timed out"),
    ("2026-12-02T09:10:01 jobwatch ui: ext /ext/reply backend=local ms=40 outcome=error error=ChatUnavailable "
     "msg=no local model server at http://127.0.0.1:8010/v1 (start one)", "model server is not answering"),
    ("2026-12-02T09:10:01 jobwatch ui: ext /ext/cover backend=local ms=119000 outcome=client-gone",
     "ran past the 120 s"),
])
def test_the_other_rules(cfg, store, tmp_path, line, cause):
    path = tmp_path / "ui.log"
    path.write_text(line + "\n")
    assert cause in report(cfg, store, path, fake_probe())["likely_cause"]


def test_credit_taken_by_the_scoring_chain_counts_only_when_drafts_use_claude(cfg, store, log):
    scoring = {"steps": [{"step": "claude:x", "paused": "out of credit"}], "credit": [], "chat": "local"}
    assert "credit" not in doctor.likely_cause([], [], fake_probe()(""), scoring)
    assert "credit" in doctor.likely_cause([], [], fake_probe()(""), {**scoring, "chat": "claude"})


def test_the_report_fits_under_forty_lines_and_ends_with_the_cause(cfg, store, log):
    lines = doctor.render(report(cfg, store, log, fake_probe(first_s=27.5, second_s=0.58, cold=True)), NOW)
    assert len(lines) < 40
    assert lines[-1].startswith("likely cause: the extension gave up")
    text = "\n".join(lines)
    assert "client gave up" in text and "COLD" in text and "launchd io.example.local-llm: running, pid 321" in text
    assert "Backends:" in text and "slowest 5 of 5" in text


def test_the_report_copies_nothing_but_shapes_out_of_the_log(cfg, store, log):
    old = log.read_text()
    assert all(p in old for p in PRIVATE)
    for since in ("", "today"):
        text = "\n".join(doctor.render(report(cfg, store, log, fake_probe(), since=since), NOW))
        assert not any(p in text for p in PRIVATE) and "Traceback" not in text and "/srv/initech" not in text


def test_an_error_line_that_names_a_job_is_reported_without_it(cfg, store, tmp_path):
    path = tmp_path / "ui.log"
    path.write_text("jobwatch ui: looking for ashby:initech:c1 on its company's board: ConnectionError: Max retries\n")
    rep = report(cfg, store, path, fake_probe(), since="")
    assert [g["cause"] for g in rep["errors"]] == ["ConnectionError: Max retries"]


def test_the_command_prints_the_report_and_json(cfg, store, watchlist, log, capsys, monkeypatch):
    monkeypatch.setattr(doctor, "launchd_of", no_launchd)
    cli.main(["-c", str(watchlist), "doctor", "--log", str(log), "--no-probe", "--since", "today"])
    out = capsys.readouterr().out
    assert out.startswith("jobwatch doctor, since today") and "Local model: not probed" in out
    cli.main(["-c", str(watchlist), "doctor", "--log", str(log), "--no-probe", "--format", "json", "--drafts", "1"])
    got = json.loads(capsys.readouterr().out)
    assert got["model"] is None and len(got["drafts"]) == 1 and got["errors"][0]["cause"] == doctor.CLIENT


def test_a_missing_log_is_said_not_crashed_on(cfg, store, tmp_path):
    rep = report(cfg, store, tmp_path / "none.log", fake_probe())
    assert rep["found"] is False and "no UI log there" in "\n".join(doctor.render(rep, NOW))


def test_the_launchd_job_is_found_by_the_port_it_serves(tmp_path):
    for label, port in (("io.example.other", "9000"), ("io.example.local-llm", "8010")):
        (tmp_path / f"{label}.plist").write_bytes(plistlib.dumps(
            {"Label": label, "ProgramArguments": ["/bin/serve", "--model", "m", "--port", port]}))
    (tmp_path / "broken.plist").write_text("not a plist")
    assert doctor.launchd_job("http://127.0.0.1:8010/v1", tmp_path) == "io.example.local-llm"
    assert doctor.launchd_job("http://127.0.0.1:7777/v1", tmp_path) == ""


def test_launchd_state_reads_launchctl_print():
    out = "io.example.local-llm = {\n\tstate = running\n\tpid = 321\n\tlast exit code = (never exited)\n}\n"
    got = doctor.launchd_state("io.example.local-llm", run=lambda *a, **k: SimpleNamespace(returncode=0, stdout=out))
    assert got == {"label": "io.example.local-llm", "state": "running", "pid": 321, "exit": "(never exited)"}
    gone = doctor.launchd_state("x", run=lambda *a, **k: SimpleNamespace(returncode=113, stdout=""))
    assert gone["state"] == "not loaded"
