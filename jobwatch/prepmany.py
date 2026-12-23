"""Prepare several jobs at once: "Prepare selected" on the Queue, and the nightly packets (prepnight.py).

Each job gets what one Prepare gives it (prepsteps.py: the open check, the tailored resume, the keyword check, the
letter, the final check and, live, the resume score), in one of two modes:

- live: now, at the normal price, LIVE_AT_ONCE jobs at a time;
- batch: at half price through the Message Batches API (prepbatch.py). Each job's chain runs against its own call
  book (callbook.py) under BOOKS: it goes as far as the answers it has, every job's new asks go out together in one
  batch, and when the batch has answered the chains run on. A few rounds and the packets are done. A round is held,
  not sent, while the credit's daily or cycle cap has no room for it (prepbatch.room); a request the batch couldn't
  answer stops its job with the reason and a retry at the normal price, never sent again by itself.

Where every job stands is kept in FILE beside the store (written under a lock), so a reload or a restart of the page
finds it: a step that was running when the server stopped starts again, a batch already sent is polled again by its
id. Nothing here applies to a job, marks one applied or sends anything but the model requests.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path

from . import callbook, filelock, prepbatch, prepnotes, prepsteps
from .config import Config
from .store import STAGES, Store

FILE = "prep-many.json"
BOOKS = "prep-many"
LIVE_AT_ONCE = 3
ROUNDS_MOST = 20      # batch rounds one job may take: a chain whose questions keep changing stops here
MADE_KEPT = 30        # packets whose cost and time are kept for the quote
TICK = 5.0            # seconds between looks at the work
POLL_EVERY = 60.0     # seconds between asking the Batches API whether a batch has ended
ACTIVE = ("waiting", "running", "asking")
MODES = ("live", "batch")

log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _path(store: Store) -> Path:
    return store.packages.parent / FILE


def book(store: Store, key: str) -> Path:
    return store.packages.parent / BOOKS / hashlib.sha256(key.encode()).hexdigest()[:20]


def load(store: Store) -> dict:
    try:
        got = json.loads(_path(store).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    return {"items": got.get("items") or {}, "batches": got.get("batches") or [], "night": got.get("night") or {},
            "hold": got.get("hold") or {}, "made": got.get("made") or []}


def _packet(item: dict) -> dict | None:
    """{usd, minutes} of a whole packet made through the batch service (not a redo, or a job part of it was made for
    already); None for anything else."""
    if item.get("mode") != "batch" or item.get("state") != "ready" or item.get("redo") or not item.get("usd") \
            or "tailor" not in (item.get("steps") or []):  # a packet has no cover letter since the extension drafts it
        return None
    try:
        span = datetime.fromisoformat(item["finished"]) - datetime.fromisoformat(item["added"])
    except (KeyError, ValueError):
        return None
    return {"usd": item["usd"], "minutes": round(span.total_seconds() / 60)}


def made(store: Store) -> list[dict]:
    """The last MADE_KEPT whole batch packets' {usd, minutes}, what the quote is made of (prepbatch.quote); before any
    was kept, those still on the list."""
    data = load(store)
    return data["made"] or [p for item in data["items"].values() if (p := _packet(item))]


def edit(store: Store, fn):
    """Change the saved state under its lock; fn's answer."""
    with filelock.locked(_path(store)):
        data = load(store)
        out = fn(data)
        filelock.write_json(_path(store), data)
        return out


def _set(store: Store, key: str, **change) -> None:
    def put(data):
        if key in data["items"]:
            data["items"][key].update(change)
    edit(store, put)


def add(cfg: Config, store: Store, keys: list[str], mode: str, by: str = "you", redo: dict | None = None,
        notes: dict | None = None) -> dict:
    """Queue jobs for Prepare: {added: [keys], skipped: [{key, why}]}. `redo`: {key: documents to redo with the
    job's note}; `notes`: {key: [note]} that shape what is made (prepnotes.py)."""
    if mode not in MODES:
        raise ValueError(f"mode is one of {', '.join(MODES)}")
    redo, notes = redo or {}, notes or {}
    fresh, skipped = {}, []
    for key in dict.fromkeys(keys):
        try:
            job, rec = store.find(key)
        except KeyError:
            skipped.append({"key": key, "why": "not tracked"})
            continue
        if rec.get("status") in STAGES:
            skipped.append({"key": key, "why": "already applied"})
            continue
        steps = prepsteps.redo_steps(redo[key]) if redo.get(key) else prepsteps.missing(cfg, store, job.key)
        later = [s for s in steps if mode == "batch" and s in prepsteps.NO_BATCH]
        steps = [s for s in steps if s not in later]
        fresh[job.key] = {
            "key": job.key, "company": job.display_company, "title": job.title, "mode": mode, "by": by,
            "state": "waiting" if steps else "ready", "steps": ["open", *steps] if steps else [], "done": [],
            "said": {}, "step": "", "since": _now(), "added": _now(), "why": "" if steps else
            "Everything was prepared already", "rounds": 0, "batch": "", "later": later, "redo": redo.get(key) or [],
            "notes": [{k: n[k] for k in ("id", "text", "what", "scope")} for n in notes.get(key) or []],
            "usd": 0.0, "reviewed": False}

    def put(data):
        added = []
        for key, item in fresh.items():
            if data["items"].get(key, {}).get("state") in ACTIVE:
                skipped.append({"key": key, "why": "already being prepared"})
                continue
            data["items"][key] = item
            callbook.forget(book(store, key))
            added.append(key)
        return added
    return {"added": edit(store, put), "skipped": skipped}


def retry(store: Store, key: str) -> None:
    """Run a job that stopped again, now and at the normal price, from the step it stopped at."""
    def put(data):
        item = data["items"].get(key)
        if not item or item["state"] in ACTIVE:
            raise KeyError(key)
        item.update(state="waiting", mode="live", why="", batch="", since=_now())
    edit(store, put)


def dismiss(store: Store, key: str) -> None:
    """Take a job off the list (one that is not running); what it made stays with the job."""
    edit(store, lambda data: data["items"].pop(key, None) if data["items"].get(key, {}).get("state") != "running"
         else None)


def reviewed(store: Store, key: str) -> None:
    _set(store, key, reviewed=True)


def recover(store: Store) -> None:
    """After a restart: a step that was running starts again (its job waits); a sent batch is polled as before."""
    def put(data):
        for item in data["items"].values():
            if item["state"] == "running":
                item.update(state="waiting", since=_now())
    edit(store, put)


def _notes(item: dict) -> dict[str, str]:
    return {w: prepnotes.text_for(item.get("notes") or [], w) for w in prepnotes.WHAT}


def work(cfg: Config, store: Store, key: str) -> None:
    """Run the job's steps that aren't done, in order, until one stops it: done, a question for the batch, or a
    failure."""
    item = load(store)["items"].get(key)
    if not item:
        return
    notes, redo = _notes(item), bool(item.get("redo"))
    with callbook.using(book(store, key)) if item["mode"] == "batch" else contextlib.nullcontext():
        for step in [s for s in item["steps"] if s not in item["done"]]:
            _set(store, key, step=step, since=_now())
            try:
                if step == "open":
                    ok, said = prepsteps.is_open(cfg, store, key)
                    if not ok:
                        _set(store, key, state="stopped", why=said, step="")
                        return
                else:
                    said = prepsteps.run(cfg, store, key, step, notes, redo)
            except callbook.Deferred:
                rounds = item["rounds"] = item["rounds"] + 1
                if rounds > ROUNDS_MOST:
                    _set(store, key, state="failed", why=f"It took over {ROUNDS_MOST} batch rounds without finishing "
                         "(its questions kept changing): retry it at the normal price", rounds=rounds)
                else:
                    _set(store, key, state="asking", rounds=rounds, since=_now())
                return
            except prepsteps.StepFailed as e:
                _set(store, key, state="failed", why=f"{prepsteps.WORDS[step].capitalize()}: {e}")
                return
            except Exception as e:  # anything else stops this job only, said plainly
                log.exception("prepare of %s, step %s", key, step)
                _set(store, key, state="failed", why=f"{prepsteps.WORDS[step].capitalize()}: {type(e).__name__}: {e}")
                return
            item["done"].append(step)
            item["said"][step] = said
            _set(store, key, done=item["done"], said=item["said"])
    if item["mode"] == "live":  # a batch job's cost is added as each round is collected
        _set(store, key, usd=_live_usd(store, key))
    def finish(data):
        if not (kept := data["items"].get(key)):
            return
        kept.update(state="ready", step="", since=_now(), finished=_now())
        if packet := _packet(kept):
            data["made"] = [*data["made"], packet][-MADE_KEPT:]
    edit(store, finish)


def _live_usd(store: Store, key: str) -> float:
    """What the job's Claude API calls cost, at the normal price, from How this was made (callrec.py)."""
    from . import callrec, cover
    kept = callrec.load(cover.folder_of(store, key))
    rows = [r for step in kept.values() if isinstance(step, dict) for r in step.get("rows") or []]
    return round(sum(prepbatch.price(r.get("model") or "", r["usage"], bool(r.get("batch"))) for r in rows
                     if r.get("route") == "claude" and isinstance(r.get("usage"), dict) and not r.get("cached")), 4)


def send_round(cfg: Config, store: Store, now: datetime | None = None) -> str:
    """Send the open asks of every job waiting on the batch as one batch; its id, or "" (nothing to send, or held by a
    cap: `hold` says why and until when)."""
    data = load(store)
    asking = [k for k, it in data["items"].items() if it["state"] == "asking" and not it.get("batch")]
    requests, owners = {}, {}
    for n, key in enumerate(asking):
        for fp, params in callbook.asks(book(store, key)).items():
            requests[f"j{n}-{fp}"] = params
            owners[f"j{n}-{fp}"] = [key, fp]
    answered = [k for k in asking if k not in {o[0] for o in owners.values()}]
    if answered:  # every question already has its answer: they go on
        edit(store, lambda d: [d["items"][k].update(state="waiting") for k in answered if k in d["items"]])
    if not requests:
        return ""
    cost = round(sum(prepbatch.estimate(p) for p in requests.values()), 4)
    left, why, lifts = prepbatch.room(cfg, store, now)
    if cost > left:
        hold = {"why": why or f"the next batch (about ${cost:.2f}) is more than the ${left:.2f} the caps leave today",
                "until": lifts.isoformat() if lifts else "", "usd": cost}
        edit(store, lambda d: d.update(hold=hold))
        return ""
    keys = sorted({o[0] for o in owners.values()})
    try:
        bid = prepbatch.submit(cfg, requests)
    except Exception as e:  # no key, no SDK, the API refused: nothing was spent
        log.warning("prepare batch not sent: %s", e)
        why = f"The overnight batch couldn't be sent ({type(e).__name__}: {str(e)[:160]}): retry at the normal price"
        edit(store, lambda d: [d["items"][k].update(state="failed", why=why) for k in keys if k in d["items"]])
        return ""

    def put(d):
        d["hold"] = {}
        d["batches"].append({"id": bid, "at": _now(), "owners": owners, "usd_guess": cost, "state": "sent"})
        for k in keys:
            if k in d["items"]:
                d["items"][k]["batch"] = bid
    edit(store, put)
    return bid


def collect(cfg: Config, store: Store, batch: dict) -> bool:
    """Keep an ended batch's answers in each job's book and send its jobs on (or stop the ones it couldn't answer);
    False while it is still running."""
    if not prepbatch.ended(cfg, batch["id"]):
        return False
    got = prepbatch.collect(cfg, store, batch["id"])
    failed: dict[str, str] = {}
    usd: dict[str, float] = {}
    for cid, (key, fp) in batch["owners"].items():
        r = got.get(cid) or {"ok": False, "why": "the batch gave no answer for one of its requests"}
        if r["ok"]:
            callbook.keep(book(store, key), fp, r["text"], r["usage"], r["model"])
            usd[key] = usd.get(key, 0.0) + prepbatch.spent(r["usage"], r["model"])
        else:
            failed.setdefault(key, r["why"])

    def put(d):
        for b in d["batches"]:
            if b["id"] == batch["id"]:
                b["state"] = "collected"
        for key in {o[0] for o in batch["owners"].values()}:
            item = d["items"].get(key)
            if not item:
                continue
            item.update(batch="", usd=round(item.get("usd", 0.0) + usd.get(key, 0.0), 4))
            if key in failed:
                item.update(state="failed", why=f"{failed[key][0].upper()}{failed[key][1:]}: retry at the normal price")
            else:
                item.update(state="waiting")
    edit(store, put)
    return True


class Runner:
    """The one thread that moves the work along: starts waiting jobs (LIVE_AT_ONCE at a time), sends a batch round
    once no job is still moving towards one, and polls sent batches. `with_store(fn)` runs fn(cfg, store) with the
    watchlist as it is now (App._with_store)."""

    def __init__(self, with_store, night=None):
        self.with_store, self.night = with_store, night
        self._wake, self._stop = threading.Event(), threading.Event()
        self._busy: set[str] = set()
        self._lock = threading.Lock()
        self._polled = 0.0
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="jobwatch-prepare-many", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def wake(self) -> None:
        self._wake.set()

    def _safe(self, fn) -> None:
        try:
            self.with_store(fn)
        except Exception:
            log.exception("prepare several")

    def _loop(self) -> None:
        self._safe(lambda cfg, store: recover(store))
        while not self._stop.is_set():
            self._safe(self.tick)
            self._wake.wait(TICK)
            self._wake.clear()

    def tick(self, cfg: Config, store: Store, now: datetime | None = None) -> None:
        if self.night:
            self.night(cfg, store, now)
        data = load(store)
        for key, item in data["items"].items():
            with self._lock:
                if item["state"] != "waiting" or key in self._busy or len(self._busy) >= LIVE_AT_ONCE:
                    continue
                self._busy.add(key)
            _set(store, key, state="running", since=_now())
            threading.Thread(target=self._work, args=(key,), name="jobwatch-prepare-job", daemon=True).start()
        with self._lock:
            moving = any(data["items"].get(k, {}).get("mode") == "batch" for k in self._busy)
        hold = data["hold"].get("until", "")
        held = bool(hold) and datetime.fromisoformat(hold) > (now or datetime.now().astimezone())
        if not moving and not held and not any(i["state"] == "waiting" and i["mode"] == "batch"
                                               for i in data["items"].values()):
            send_round(cfg, store, now)
        if time.monotonic() - self._polled >= POLL_EVERY:
            self._polled = time.monotonic()
            for b in [b for b in data["batches"] if b["state"] == "sent"]:
                try:
                    collect(cfg, store, b)
                except Exception:  # the API out of reach: asked again next time
                    log.warning("prepare batch %s not collected yet", b["id"], exc_info=True)

    def _work(self, key: str) -> None:
        def stuck(cfg, store):  # work() itself failed (a file it couldn't write): say so rather than spin
            if load(store)["items"].get(key, {}).get("state") == "running":
                _set(store, key, state="failed", why="It stopped unexpectedly: see the server log, then retry")
        try:
            self._safe(lambda cfg, store: work(cfg, store, key))
            self._safe(stuck)
        finally:
            with self._lock:
                self._busy.discard(key)
            self.wake()
