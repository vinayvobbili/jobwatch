"""Prepare several at once (prepmany.py), its half-price batch rounds over the call book (callbook.py, prepbatch.py),
the nightly packets (prepnight.py) and the notes for tonight (prepnotes.py). The model and the Batches API are fakes."""

import json
import threading
from datetime import datetime
from types import SimpleNamespace

import pytest
import yaml

from jobwatch import (
    callbook,
    callrec,
    chat,
    config,
    credit,
    filelock,
    prepbatch,
    prepcost,
    prepmany,
    prepmanyweb,
    prepnight,
    prepnotes,
    prepset,
    prepsteps,
    resumeredo,
)
from jobwatch.config import ConfigError
from jobwatch.store import Store
from jobwatch.web import App

MODEL = "claude-opus-5-5"


def ask_claude(prompt: str) -> str:
    """A Prepare call the way chat._claude makes it: answered from the book, or Deferred."""
    params = chat.claude_params("system", [{"role": "user", "content": prompt}], MODEL, 900)
    return "".join(p for p in callbook.replay(params, MODEL) if isinstance(p, str))


class FakeBatches:
    """The Batches API: what was sent, and the answers (or a failure kind) it gives back once it has ended."""

    def __init__(self, fail: str = ""):
        self.sent: list[dict] = []
        self.fail = fail

    def create(self, requests):
        self.sent.append({r["custom_id"]: r["params"] for r in requests})
        return SimpleNamespace(id=f"batch_{len(self.sent)}")

    def retrieve(self, batch_id):
        return SimpleNamespace(processing_status="ended")

    def results(self, batch_id):
        for cid, params in self.sent[int(batch_id.split("_")[1]) - 1].items():
            text = "answer to " + params["messages"][0]["content"]
            if self.fail:
                yield SimpleNamespace(custom_id=cid, result=SimpleNamespace(type=self.fail, error=None))
                continue
            msg = SimpleNamespace(stop_reason="end_turn", model=MODEL,
                                  content=[SimpleNamespace(type="text", text=text)],
                                  usage=SimpleNamespace(input_tokens=1000, output_tokens=200,
                                                        cache_creation_input_tokens=0, cache_read_input_tokens=0))
            yield SimpleNamespace(custom_id=cid, result=SimpleNamespace(type="succeeded", message=msg))


@pytest.fixture
def ctx(watchlist, web, monkeypatch):
    with watchlist.open("a") as f:
        f.write("scoring:\n  credit: {daily_usd: 5, total_usd: 50}\n")
    App(watchlist).post_fetch({})
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    made: dict[str, list[str]] = {}

    def run(cfg, store, key, step, notes=None, redo=False):
        """Each step asks Claude twice, the second question built from the first answer: a chain, like Prepare."""
        first = ask_claude(f"{step} of {key}")
        second = ask_claude(f"then, after {first!r}")
        made.setdefault(key, []).append(step)
        return second

    monkeypatch.setattr(prepsteps, "run", run)
    monkeypatch.setattr(prepsteps, "is_open", lambda cfg, store, key: (True, ""))
    monkeypatch.setattr(prepsteps, "missing", lambda cfg, store, key: ["tailor", "cover", "score"])
    fake = FakeBatches()
    monkeypatch.setattr(prepbatch, "_client", lambda cfg: SimpleNamespace(messages=SimpleNamespace(batches=fake)))
    yield cfg, store, made, fake
    store.close()


def _drive(cfg, store, rounds: int = 10):
    """The runner's work, in this thread: each job's steps, then a batch round sent and collected."""
    for _ in range(rounds):
        items = prepmany.load(store)["items"]
        for key, item in items.items():
            if item["state"] == "waiting":
                prepmany.work(cfg, store, key)
        if prepmany.send_round(cfg, store):
            for b in prepmany.load(store)["batches"]:
                if b["state"] == "sent":
                    prepmany.collect(cfg, store, b)


def test_a_batch_prepare_runs_its_chain_in_rounds_at_half_price_and_puts_the_cost_in_the_ledger(ctx):
    cfg, store, made, fake = ctx
    got = prepmany.add(cfg, store, ["c1", "101"], "batch")
    assert len(got["added"]) == 2
    _drive(cfg, store)
    items = prepmany.load(store)["items"]
    assert {i["state"] for i in items.values()} == {"ready"}
    # one batch per round, holding both jobs' questions; the score has no batch path and waits for the morning
    assert all(len(sent) == 2 for sent in fake.sent) and len(fake.sent) == 4
    assert all(i["later"] == ["score"] and i["done"] == ["open", "tailor", "cover"] for i in items.values())
    assert all(made[k] == ["tailor", "cover"] for k in items)
    spent = store.credit_spent(credit.today_eastern())[1]
    each = prepbatch.spent({"input_tokens": 1000, "output_tokens": 200}, MODEL)
    assert spent == pytest.approx(each * 8)
    assert each == pytest.approx(prepbatch.price(MODEL, {"input_tokens": 1000, "output_tokens": 200}, batch=False) / 2)
    assert all(i["usd"] == pytest.approx(each * 4) for i in items.values())


def test_a_batch_request_writes_no_prompt_cache_and_the_quote_is_what_batched_packets_cost(ctx):
    cfg, store, _made, fake = ctx
    assert prepbatch.quote(store, 2, True)["usd"] == pytest.approx(prepbatch.DEFAULT_JOB_USD)  # none batched yet
    keys = prepmany.add(cfg, store, ["c1"], "batch")["added"]
    _drive(cfg, store)
    assert all("cache_control" not in p for sent in fake.sent for p in sent.values())
    spent = prepmany.load(store)["items"][keys[0]]["usd"]
    prepmany.dismiss(store, keys[0])  # what it cost is still known
    quote = prepbatch.quote(store, 5, True)
    assert quote["from_n"] == 1 and quote["each"] == pytest.approx(spent, abs=0.001)
    assert prepbatch.quote(store, 5, False)["each"] == pytest.approx(2 * spent, abs=0.001)


def test_the_final_check_runs_once_however_often_its_step_is_replayed(tmp_path):
    ran = []

    def check():
        ran.append(1)
        callrec.note("claude", MODEL)
        return {"changed": True}

    for _ in range(3):
        with callbook.using(tmp_path / "book"), callrec.recording(tmp_path / "job", "check"):
            assert callbook.once("verify", check) == {"changed": True}
    assert len(ran) == 1 and len(callrec.load(tmp_path / "job")["check"]["rows"]) == 1
    callbook.forget(tmp_path / "book")  # a new run of the job checks again
    with callbook.using(tmp_path / "book"):
        callbook.once("verify", check)
    assert len(ran) == 2


def test_the_cost_report_counts_each_round_and_says_nothing_of_what_was_asked(ctx):
    cfg, store, _made, _fake = ctx
    prepmany.add(cfg, store, ["c1"], "batch")
    _drive(cfg, store)
    job = prepcost.jobs(store)[0]
    assert job["rounds"] == 4 and [c["round"] for c in job["calls"]] == [1, 2, 3, 4]
    assert job["calls"][0]["input_tokens"] == 1000 and job["calls"][1]["like"] == 1
    text = prepcost.report([job])
    assert "Job 1 (ready): 4 rounds" in text and "answer to" not in text and "then, after" not in text


def test_a_replayed_answer_joins_how_this_was_made_at_half_price(ctx, tmp_path):
    with callbook.using(tmp_path / "book"):
        params = chat.claude_params("system", [{"role": "user", "content": "hi"}], MODEL, 900)
        callbook.keep(tmp_path / "book", callbook.fingerprint(params), "hello", {"input_tokens": 100,
                                                                                 "output_tokens": 10}, MODEL)
        with callrec.recording(tmp_path / "job", "cover"):
            assert ask_claude("hi") == "hello"
    row = callrec.load(tmp_path / "job")["cover"]["rows"][0]
    assert row["batch"] is True and row["usage"]["input_tokens"] == 100


def test_an_expired_request_stops_its_job_with_a_retry_at_normal_price_and_is_never_sent_again(ctx):
    cfg, store, _made, fake = ctx
    fake.fail = "expired"
    prepmany.add(cfg, store, ["c1"], "batch")
    _drive(cfg, store)
    item = prepmany.load(store)["items"][next(iter(prepmany.load(store)["items"]))]
    assert item["state"] == "failed" and "ran out of time" in item["why"] and "normal price" in item["why"]
    assert len(fake.sent) == 1  # nothing sent again by itself
    prepmany.retry(store, item["key"])
    assert prepmany.load(store)["items"][item["key"]]["mode"] == "live"


def test_a_round_the_caps_have_no_room_for_is_held_not_sent(ctx, monkeypatch):
    cfg, store, _made, fake = ctx
    monkeypatch.setattr(prepbatch, "room", lambda cfg, store, now=None: (0.0, "today's Claude cap is spent", None))
    prepmany.add(cfg, store, ["c1"], "batch")
    _drive(cfg, store, rounds=2)
    data = prepmany.load(store)
    assert not fake.sent and "cap" in data["hold"]["why"]
    assert next(iter(data["items"].values()))["state"] == "asking"


def test_a_restart_starts_a_running_step_again_and_live_jobs_run_their_steps(ctx):
    cfg, store, _made, _fake = ctx
    key = prepmany.add(cfg, store, ["c1"], "live")["added"][0]
    prepmany.edit(store, lambda d: d["items"][key].update(state="running"))
    prepmany.recover(store)
    assert prepmany.load(store)["items"][key]["state"] == "waiting"


def test_parallel_writers_of_one_file_lose_nothing(tmp_path):
    path = tmp_path / "shared.json"
    filelock.write_json(path, {})

    def bump(n):
        for i in range(20):
            with filelock.locked(path):
                data = json.loads(path.read_text())
                data[f"{n}-{i}"] = i
                filelock.write_json(path, data)
    threads = [threading.Thread(target=bump, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(json.loads(path.read_text())) == 80


def test_the_nightly_run_is_due_once_after_its_time_and_a_missed_night_runs_at_the_next_start(tmp_path):
    cfg = SimpleNamespace(prepare=prepset.Prepare(overnight=prepset.Overnight(on=True, at="22:00")))
    at = datetime.fromisoformat
    assert prepnight.due(cfg, {}, at("2026-12-19T21:00:00-05:00")) is None  # just turned on: next time, not now
    night = {"last": "2026-12-19T21:00:00-05:00"}
    assert not prepnight.due(cfg, night, at("2026-12-19T21:59:00-05:00"))
    assert prepnight.due(cfg, night, at("2026-12-19T22:00:00-05:00"))
    assert prepnight.due(cfg, night, at("2026-12-20T08:30:00-05:00"))  # the Mac slept through it
    assert not prepnight.due(cfg, {"last": "2026-12-20T08:30:00-05:00"}, at("2026-12-20T09:00:00-05:00"))


def test_the_overnight_setting_is_checked(tmp_path):
    # as a person types it in the watchlist: YAML reads the bare `on` key as true and an unquoted 21:30 as minutes
    raw = yaml.safe_load("overnight: {on: true, at: 21:30, ready: 10, min_fit: 85}")
    got = prepset.parse(raw, tmp_path)
    assert got.overnight == prepset.Overnight(on=True, at="21:30", ready=10, min_fit=85)
    for bad in ({"at": "22:15"}, {"ready": 0}, {"on": "yes"}, {"often": 2}):
        with pytest.raises(ConfigError):
            prepset.parse({"overnight": bad}, tmp_path)


def test_a_night_note_shapes_tonights_packets_and_goes_unless_kept(ctx):
    _cfg, store, _made, _fake = ctx
    once = prepnotes.add(store, "Lead with the platform work", "resume", "night")
    kept = prepnotes.add(store, "Keep it to one page", "resume", "night", keep=True)
    mine = prepnotes.add(store, "Open with the migration", "cover", "job", key="c1")
    assert prepnotes.redo_keys(store) == {"c1": ["cover"]}
    assert [n["id"] for n in prepnotes.for_job(store, "c1")] == [mine["id"], once["id"], kept["id"]]
    prepnotes.used(store, [mine["id"], once["id"], kept["id"]])
    assert [n["id"] for n in prepnotes.listing(store)] == [kept["id"]]


def test_the_page_starts_jobs_lists_ready_ones_for_review_and_takes_notes(ctx, watchlist):
    cfg, store, _made, _fake = ctx
    app = SimpleNamespace(_with_store=lambda fn: fn(cfg, store), prep_runner=SimpleNamespace(wake=lambda: None))
    got = prepmanyweb.post_start(app, {"keys": ["c1", "101"], "mode": "batch"})
    assert [i["state"] for i in got["items"]] == ["waiting", "waiting"]
    _drive(cfg, store)
    view = prepmanyweb.get_many(app, {})
    first, second = view["review"]
    assert view["each"]["batch"] is True
    assert prepmanyweb.post_reviewed(app, {"key": first})["review"] == [second]
    with pytest.raises(Exception, match="write what should change"):
        prepmanyweb.post_note(app, {"text": " ", "what": "resume", "scope": "job", "key": "c1"})
    note = prepmanyweb.post_note(app, {"text": "Lead with the platform work", "what": "resume", "scope": "night"})
    assert [n["text"] for n in note["notes"]] == ["Lead with the platform work"]
    assert prepmanyweb.post_note_remove(app, {"id": note["note"]["id"]})["notes"] == []


def test_a_redo_says_which_lines_changed():
    before = "Headline\n- Built the data platform\n- Ran the on-call rotation\n"
    after = "Headline\n- Ran the on-call rotation\n- Led the detection program\n"
    assert resumeredo.changes(before, after) == {"added": ["- Led the detection program"],
                                                 "removed": ["- Built the data platform"]}
