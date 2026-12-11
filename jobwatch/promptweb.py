"""The page's side of Settings > Prompts: every prompt jobwatch sends a model (promptbook.py), and your edits to them
with their versions (promptfiles.py). Each takes the App (web.py) and the query or body, as its routes do."""

from __future__ import annotations

from http import HTTPStatus

from . import promptbook, promptfiles


def _app_path(app):
    if not app.path.is_file():
        from .web import ApiError
        raise ApiError("No watchlist yet. Add companies in Settings first.", HTTPStatus.CONFLICT)
    return app.path


def _name(src: dict) -> str:
    name = src.get("name")
    name = (name[0] if isinstance(name, list) and name else name) or ""
    return promptbook.entry(str(name)).name  # a PromptError (400) for one that doesn't exist


def _arg(q: dict, key: str, default: str) -> str:
    return str((q.get(key) or [default])[0])


def _after(app, name: str, got: dict) -> dict:
    """What a change answers with: the prompt as it is now. A fit-score prompt changes what a score is stored
    under, so the jobs on Today are scored again in the background."""
    if got["changed"] and promptbook.entry(name).home == promptbook.SCORING:
        app.score_in_background()
    row = next(r for r in promptfiles.listing(app.path) if r["name"] == name)
    return {**got, "prompt": row}


def get_prompts(app, q) -> dict:
    """{folder, groups, prompts: [...]}: each prompt with its text in use, the built-in one, what it must keep and
    what stays fixed (promptfiles.listing)."""
    path = _app_path(app)
    return {"folder": str(promptfiles.folder(path)), "groups": list(promptbook.GROUPS),
            "prompts": promptfiles.listing(path)}


def get_prompt_history(app, q) -> dict:
    """?name= -> {name, versions: [{v, at, action, text, from}], newest last}."""
    path = _app_path(app)
    name = _name(q)
    return {"name": name, "versions": promptfiles.history(path, name)}


def get_prompt_diff(app, q) -> dict:
    """?name=&a=&b= -> {name, a, b, lines}: a unified diff of two versions (a number, default or current)."""
    path = _app_path(app)
    name = _name(q)
    a, b = _arg(q, "a", "default"), _arg(q, "b", "current")
    return {"name": name, "a": a, "b": b, "lines": promptfiles.diff(path, name, a, b)}


def post_prompt_save(app, body) -> dict:
    """{name, text} -> the edit kept as a new version (refused, 400, when it lost a placeholder it must keep)."""
    path = _app_path(app)
    name = _name(body)
    with app.lock:
        got = promptfiles.save(path, name, str(body.get("text") or ""))
    return _after(app, name, got)


def post_prompt_restore(app, body) -> dict:
    """{name, version} -> that version back in use, as a new version."""
    path = _app_path(app)
    name = _name(body)
    with app.lock:
        got = promptfiles.restore(path, name, str(body.get("version") or ""))
    return _after(app, name, got)


def post_prompt_reset(app, body) -> dict:
    """{name} -> the built-in prompt back in use (kept as a version too)."""
    path = _app_path(app)
    name = _name(body)
    with app.lock:
        got = promptfiles.reset(path, name)
    return _after(app, name, got)


def post_prompt_forget(app, body) -> dict:
    """{name, version} or {name, old: true} -> those versions removed from the history for good (the one in use is
    refused, 400); the prompt itself is unchanged."""
    path = _app_path(app)
    name = _name(body)
    with app.lock:
        got = promptfiles.forget(path, name, body.get("version"), old=bool(body.get("old")))
    row = next(r for r in promptfiles.listing(path) if r["name"] == name)
    return {**got, "prompt": row}


ROUTES = {
    ("POST", "/api/prompts/forget"): post_prompt_forget,
    ("GET", "/api/prompts"): get_prompts,
    ("GET", "/api/prompts/history"): get_prompt_history,
    ("GET", "/api/prompts/diff"): get_prompt_diff,
    ("POST", "/api/prompts/save"): post_prompt_save,
    ("POST", "/api/prompts/restore"): post_prompt_restore,
    ("POST", "/api/prompts/reset"): post_prompt_reset,
}
