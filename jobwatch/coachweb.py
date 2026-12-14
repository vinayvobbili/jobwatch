"""The page's side of the Coaching tab: the Resume section's checks (coaching.py), the Profile section's checklist, the
Roles section (rolefit.py) and the Skills section's practice projects (practice.py).

The checklist's items are in data/coaching/profile.yaml; what you tick is kept beside the store (coaching/profile.json,
the day each was ticked), on this computer only. jobwatch never opens LinkedIn or GitHub to see for itself. The Skills
section is the Skills report as it always was (/api/skills). Each handler takes the App (web.py) and the query or body,
as its routes do."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import coaching, practice, rolefit
from .config import Config

TICKS = "profile.json"


def _ticks_path(cfg: Config) -> Path:
    return Path(cfg.state).expanduser().parent / coaching.FOLDER / TICKS


def ticks(cfg: Config) -> dict[str, str]:
    """{item id: the day it was ticked}; {} when nothing is kept or the file can't be read."""
    try:
        got = json.loads(_ticks_path(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    done = got.get("done") if isinstance(got, dict) else None
    return {str(k): str(v) for k, v in done.items()} if isinstance(done, dict) else {}


def item_ids() -> list[str]:
    return [i["id"] for g in coaching.advice("profile")["groups"] for i in g["items"]]


def tick(cfg: Config, item: str, done: bool) -> dict[str, str]:
    """Marks one item done (today) or not, and returns every tick. ValueError for an item the checklist doesn't have."""
    if item not in item_ids():
        raise ValueError(f"no checklist item {item!r}")
    now = ticks(cfg)
    if done:
        now.setdefault(item, date.today().isoformat())
    else:
        now.pop(item, None)
    where = _ticks_path(cfg)
    where.parent.mkdir(parents=True, exist_ok=True)
    tmp = where.with_name(TICKS + ".new")
    tmp.write_text(json.dumps({"done": now}, indent=1), encoding="utf-8")
    tmp.replace(where)
    return now


def profile(cfg: Config) -> dict:
    """{groups: [{id, title, icon, blurb, items: [{id, title, how, why, done}]}], done, total, terms}."""
    kept = ticks(cfg)
    groups = [{**{k: g.get(k, "") for k in ("id", "title", "icon", "blurb")},
               "items": [{"id": i["id"], "title": i["title"], "how": i.get("how", ""),
                          "why": str(i.get("why") or "").strip(), "done": kept.get(i["id"], "")} for i in g["items"]]}
              for g in coaching.advice("profile")["groups"]]
    every = [i for g in groups for i in g["items"]]
    return {"groups": groups, "done": sum(bool(i["done"]) for i in every), "total": len(every),
            "terms": coaching.terms()}


def get_resume(app, q) -> dict:
    """The Resume section's checks; the model's reading of the bullets is kept until the resume changes."""
    got = app._with_store(lambda cfg, store: coaching.check(cfg, store))
    return {**got, "terms": coaching.terms()}


def post_resume(app, body) -> dict:
    """Check again, asking the model afresh (a changed prompt or a better model since)."""
    got = app._with_store(lambda cfg, store: coaching.check(cfg, store, fresh=True))
    return {**got, "terms": coaching.terms()}


def get_profile(app, q) -> dict:
    return profile(app._cfg())


def post_profile(app, body) -> dict:
    """{id, done: bool} ticks one item; answers with the checklist as it is now."""
    from .web import ApiError
    cfg = app._cfg()
    try:
        tick(cfg, str(body.get("id") or ""), bool(body.get("done")))
    except ValueError as e:
        raise ApiError(str(e)) from None
    return profile(cfg)


def get_roles(app, q) -> dict:
    """The Roles section: fit, pay and main gaps by kind of role, from the stored scores (rolefit.py)."""
    return app._with_store(lambda cfg, store: rolefit.report(cfg, store))


def post_roles(app, body) -> dict:
    """Group again: the kinds of role named afresh."""
    return app._with_store(lambda cfg, store: rolefit.report(cfg, store, fresh=True))


def post_practice(app, body) -> dict:
    """{gaps: [{id, name}], fresh: a gap id to write again}: a practice project for each (practice.py)."""
    from .web import ApiError
    gaps = body.get("gaps")
    if not isinstance(gaps, list) or len(gaps) > 200:
        raise ApiError("gaps must be a list of up to 200 {id, name}")
    return practice.projects(app._cfg(), gaps, str(body.get("fresh") or ""))


def post_practice_done(app, body) -> dict:
    """{id, done: bool} ticks a gap's project; the resume is never touched."""
    from .web import ApiError
    try:
        day = practice.tick(app._cfg(), str(body.get("id") or ""), bool(body.get("done")))
    except ValueError as e:
        raise ApiError(str(e)) from None
    except OSError as e:
        raise ApiError(f"Couldn't save the tick: {e.strerror or e}") from None
    return {"id": body.get("id"), "done": day}


ROUTES = {
    ("GET", "/api/coaching/roles"): get_roles,
    ("POST", "/api/coaching/roles"): post_roles,
    ("POST", "/api/coaching/practice"): post_practice,
    ("POST", "/api/coaching/practice/done"): post_practice_done,
    ("GET", "/api/coaching/resume"): get_resume,
    ("POST", "/api/coaching/resume"): post_resume,
    ("GET", "/api/coaching/profile"): get_profile,
    ("POST", "/api/coaching/profile"): post_profile,
}
