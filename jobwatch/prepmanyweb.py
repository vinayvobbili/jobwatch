"""The page's side of "Prepare several" and the nightly packets (prepmany.py, prepnight.py): what each job's Prepare
is doing, the cost said before one starts, starting, retrying and taking jobs off, the morning's review, and the
person's notes for tonight (prepnotes.py). Each handler takes the App (web.py) and the query or body, as its routes
do; the work itself runs on the App's prepmany.Runner, never in a request."""

from __future__ import annotations

from datetime import datetime, timedelta

from . import applylimit, prepbatch, prepgate, prepmany, prepnight, prepnotes
from .store import STAGES


def _error(text: str, status=None):
    from .web import ApiError  # web.py imports this module
    return ApiError(text, status) if status else ApiError(text)


def _keys(body) -> list[str]:
    keys = body.get("keys")
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k for k in keys):
        raise _error("keys: the jobs to prepare, a list of job keys")
    return keys[:100]


def _mode(body) -> str:
    mode = body.get("mode") or "live"
    if mode not in prepmany.MODES:
        raise _error('mode is "live" (now, the normal price) or "batch" (overnight, half price)')
    return mode


def view(cfg, store) -> dict:
    """{items, hold, night, notes, review}: each job's Prepare with its state and seconds in it; the cap hold on the
    next batch round; the nightly setting, the next run and last night's summary; the notes waiting for tonight; and
    the keys of packets ready to review (not reviewed, not applied to), in the order they were asked for."""
    data = prepmany.load(store)
    now = datetime.now().astimezone()
    book = applylimit.Book.read(store)
    items = []
    for item in data["items"].values():
        try:
            job, rec = store.find(item["key"])
        except KeyError:
            continue
        since = datetime.fromisoformat(item.get("since") or now.isoformat())
        gate = prepgate.state(cfg, store, item["key"]) if item["state"] == "ready" else None
        applied = rec.get("status") in STAGES
        items.append({**item, "seconds": max(0, int((now - since).total_seconds())),
                      "applied": applied, "gate": gate,
                      # the company's limit on applications: a packet at one used up waits for the day it opens
                      "limit": None if applied else book.card(job)})
    items.sort(key=lambda i: (i.get("added") or "", i["key"]))
    o = cfg.prepare.overnight
    night = {"on": o.on, "at": o.at, "ready": o.ready, "min_fit": o.min_fit, "last": data["night"].get("last", ""),
             "summary": data["night"].get("summary"), "next": _next(o.at, now) if o.on else ""}
    review = [i["key"] for i in items if i["state"] == "ready" and not i["reviewed"] and not i["applied"]
              and not (i["limit"] or {}).get("full")]  # one that can't be sent yet waits on its own row
    return {"items": items, "hold": data["hold"], "night": night, "notes": prepnotes.listing(store), "review": review,
            "at_once": prepmany.LIVE_AT_ONCE, "each": prepbatch.quote(store, 1, True)}


def _next(at: str, now: datetime) -> str:
    return (prepnight.last_time(at, now) + timedelta(days=1)).isoformat(timespec="minutes")


def get_many(app, q) -> dict:
    return app._with_store(view)


def post_quote(app, body) -> dict:
    """{keys, mode}: what Preparing them should cost, and what the caps leave: {usd, each, from_n, batch, left, why}."""
    keys, mode = _keys(body), _mode(body)

    def run(cfg, store):
        left, why, lifts = prepbatch.room(cfg, store)
        return {**prepbatch.quote(store, len(keys), mode == "batch"), "left": round(left, 2), "why": why,
                "lifts": lifts.isoformat() if lifts else ""}
    return app._with_store(run)


def post_start(app, body) -> dict:
    """{keys, mode}: queue them; {added, skipped, ...view}."""
    keys, mode = _keys(body), _mode(body)

    def run(cfg, store):
        got = prepmany.add(cfg, store, keys, mode)
        return {**got, **view(cfg, store)}
    out = app._with_store(run)
    app.prep_runner.wake()
    return out


def _one(app, body, fn) -> dict:
    key = str(body.get("key") or "")

    def run(cfg, store):
        try:
            fn(store, key)
        except KeyError:
            raise _error("That job isn't stopped here: nothing to do") from None
        return view(cfg, store)
    out = app._with_store(run)
    app.prep_runner.wake()
    return out


def post_retry(app, body) -> dict:
    """{key}: run a stopped job again, now, at the normal price."""
    return _one(app, body, prepmany.retry)


def post_dismiss(app, body) -> dict:
    return _one(app, body, prepmany.dismiss)


def post_reviewed(app, body) -> dict:
    return _one(app, body, prepmany.reviewed)


def post_note(app, body) -> dict:
    """{text, what: resume|cover, scope: job|night, key (a job's), keep}: a note for tonight's batch. {note, notes}."""
    def run(cfg, store):
        try:
            note = prepnotes.add(store, str(body.get("text") or ""), str(body.get("what") or ""),
                                 str(body.get("scope") or ""), str(body.get("key") or ""), bool(body.get("keep")))
        except ValueError as e:
            raise _error(str(e)) from None
        return {"note": note, "notes": prepnotes.listing(store), "night_on": cfg.prepare.overnight.on}
    return app._with_store(run)


def post_note_remove(app, body) -> dict:
    def run(cfg, store):
        prepnotes.remove(store, str(body.get("id") or ""))
        return {"notes": prepnotes.listing(store)}
    return app._with_store(run)


ROUTES = {
    ("GET", "/api/prepare/many"): get_many,
    ("POST", "/api/prepare/many"): post_start,
    ("POST", "/api/prepare/many/quote"): post_quote,
    ("POST", "/api/prepare/many/retry"): post_retry,
    ("POST", "/api/prepare/many/dismiss"): post_dismiss,
    ("POST", "/api/prepare/many/reviewed"): post_reviewed,
    ("POST", "/api/prepare/note"): post_note,
    ("POST", "/api/prepare/note/remove"): post_note_remove,
}
