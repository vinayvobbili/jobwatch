"""The page's side of "Suggest times" on an application's rounds (slots.py): free times for the next round, said in the
recruiter's time zone, as text for a reply the person sends. Nothing is sent or booked."""

from __future__ import annotations

from . import slots


def _error(text: str):
    from .web import ApiError  # web.py imports this module
    return ApiError(text)


def get_suggest(app, q) -> dict:
    """?key=&zone=&length=: {times, text, zone, length, calendar, busy, clashes} (slots.suggest, slots.clashes)."""
    key = (q.get("key") or [""])[0]
    zone = (q.get("zone") or [""])[0]
    try:
        length = int((q.get("length") or ["0"])[0] or 0) or None
    except ValueError:
        raise _error("length is whole minutes") from None

    def run(cfg, store):
        try:
            got = slots.suggest(cfg, store, key, zone, length)
            return {**got, "clashes": slots.clashes(cfg, store, key) if key else []}
        except (ValueError, KeyError) as e:
            raise _error(str(e.args[0] if isinstance(e, KeyError) else e)) from None
    return app._with_store(run)


ROUTES = {("GET", "/api/rounds/suggest"): get_suggest}
