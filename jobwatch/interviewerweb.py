"""The page's side of "Who's interviewing you" (interviewer.py): what each person on an application's rounds does,
the round changes that suggests, turning one down (taking one is an ordinary round edit, /api/rounds, with an Undo
that edits it back), and reading an invite pasted in. The extension's "Read
this profile" comes in at /ext/interviewer-profile (ext_profile, interviewerprofile.py). Each handler takes the App
(web.py) and the query or body, as its routes do."""

from __future__ import annotations

from . import interviewer, interviewerdb, interviewerprofile, rounds, timeline


def _error(text: str):
    from .web import ApiError  # web.py imports this module
    return ApiError(text)


def _view(cfg, store, key: str, ask_model: bool) -> dict:
    job, rec = store.find(key)
    store.sync_rounds(job.key)
    items = store.rounds_for([job.key]).get(job.key, [])
    tl = timeline.build(rec, items, job.description)
    return {"key": job.key, **interviewer.view(cfg, store, job, rec, tl["items"], ask_model)}


def get_interviewers(app, q) -> dict:
    """?key=: the people on the application's rounds and what each does, and the round changes that suggests. The
    page asks once it has drawn the rounds: the model reads the invite text here when it hasn't yet (cached), and the
    web search runs when it is turned on."""
    key = (q.get("key") or [""])[0]
    return app._with_store(lambda cfg, store: _view(cfg, store, key, True))


def post_keep(app, body) -> dict:
    """{key, round_id, to}: keep the round as it is; the change to `to` isn't suggested for it again."""
    if body.get("to") not in rounds.ROUNDS:
        raise _error("to must be the round kind that was suggested")

    def run(cfg, store):
        try:
            interviewerdb.keep(store, int(body.get("round_id")), body["to"])
        except (ValueError, TypeError) as e:
            raise _error(str(e)) from None
        return _view(cfg, store, body.get("key") or "", False)
    return app._with_store(run)


def post_invite(app, body) -> dict:
    """{key, text}: read an invite pasted in for what the people on the rounds do. The text isn't kept."""
    text = body.get("text")
    if not isinstance(text, str):
        raise _error("send the invite's text")

    def run(cfg, store):
        job, rec = store.find(body.get("key") or "")
        try:
            interviewer.read_invite(cfg, store, job, rec, store.rounds_for([job.key]).get(job.key, []), text)
        except ValueError as e:
            raise _error(str(e)) from None
        return _view(cfg, store, job.key, False)
    return app._with_store(run)


def ext_profile(app, body) -> dict:
    """POST /ext/interviewer-profile from the extension's "Read this profile": {name, headline, text, url}."""
    def run(cfg, store):
        try:
            return interviewerprofile.read(cfg, store, body)
        except ValueError as e:
            raise _error(str(e)) from None
    return app._with_store(run)


ROUTES = {
    ("GET", "/api/interviewers"): get_interviewers,
    ("POST", "/api/interviewers/keep"): post_keep,
    ("POST", "/api/interviewers/invite"): post_invite,
}
