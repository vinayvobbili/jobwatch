"""The page's side of `jobwatch relink KEY URL` (relink.py): Details gives a job that came in by an alert email the
company's own link. The old link stays as its second link; the posting's text is read from the new page."""

from __future__ import annotations

from urllib.parse import urlsplit

from . import relink


def _error(text: str):
    from .web import ApiError  # web.py imports this module
    return ApiError(text)


def _said(r: relink.Relinked) -> str:
    """What happened, in a sentence for the page's toast."""
    host = (urlsplit(r.url).hostname or "").removeprefix("www.")
    out = [f"Linked to {host}" + ("; the old link stays as Also on" if r.also_on else "")]
    if r.text in ("saved", "replaced"):
        out.append(f"the posting's text was read ({r.chars:,} characters)")
    elif r.text == "unread":
        out.append(f"the text wasn't read: {r.why}")
    return "; ".join(out)


def post_relink(app, body) -> dict:
    """{key, url}: make url the job's link, keeping the old one as its second (relink.relink).
    {key, url, also_on, text, said}. Only a job added by hand or from an alert; anything wrong with the link comes back
    in plain words."""
    def run(cfg, store):
        try:
            r = relink.relink(cfg, store, str(body.get("key") or ""), str(body.get("url") or ""))
        except (ValueError, KeyError) as e:
            raise _error(str(e.args[0] if isinstance(e, KeyError) else e)) from None
        return {"key": r.key, "url": r.url, "also_on": r.also_on, "text": r.text, "said": _said(r)}
    got = app._with_store(run)
    if got["text"] in ("saved", "replaced"):
        app.score_in_background()  # it has text to score now
    return got


ROUTES = {("POST", "/api/relink"): post_relink}
