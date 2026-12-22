"""Giving a tracked job a different link: `jobwatch relink KEY URL`.

A job tracked from a LinkedIn or Indeed alert keeps that link as its own, and the title on its card opens it, even
after a recruiter sends the real posting (a company's page, a hiring tool's page). `relink` makes the new link the
job's primary one and keeps the old link as its second (the card's "Also on" link, the way a job matched to its
company's board keeps the LinkedIn link: store.set_alert_url). The job's text is read from the new link when it has none
(or has only what LinkedIn or Indeed showed), by the readers jobwatch already has (sources.posting, a page's JobPosting
markup, then the page's plain text), or comes from a file. A page that can't be read changes nothing about the text:
the link is still set, and the reason is said plainly.

Only the link, the second link, the text, the posted pay (read from new text, only when the job has none) and a dated
line in the note change. The key, status, applied day, the notes
already there, rounds, package and follow-ups are never touched. A link that is another tracked job's own is refused
(the two are probably the same opening: `jobwatch dupes`). The note line holds the old link, so the change can be
undone by hand.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from urllib.parse import urlsplit

from . import alerts, filltext, scorestate, sources
from .store import MANUAL, Store
from .text import parse_pay


class ReadError(ValueError):
    """A link whose posting text couldn't be read, in plain words."""


@dataclass
class Relinked:
    key: str
    label: str            # "Company: Title"
    old_url: str
    url: str
    also_on: str = ""     # the link now kept as the second link, "" when none
    also_on_why: str = ""  # when the old link isn't the second link: why
    text: str = "none"    # saved (set now), replaced, kept (already had it), unread (couldn't be read), none
    chars: int = 0
    old_chars: int = 0
    source: str = ""      # where the saved text came from: "pasted", or the page's host
    why: str = ""         # when the text wasn't read: why
    note: str = ""        # the line added to the note
    stale: bool = False   # a score was marked stale because the text changed
    pay: str = ""         # the posted pay as the card shows it, when text was saved: the one found, or the one kept
    pay_state: str = ""   # "set" (read from the text), "kept" (the job already had one), "none" (the text has none)
    dry_run: bool = False


def check_url(url: str) -> str:
    """The link as it is kept: http or https, a host, no login in it. ValueError, saying what is wrong, otherwise."""
    url = (url or "").strip()
    if not url:
        raise ValueError("give the new link")
    if any(c.isspace() for c in url):
        raise ValueError(f"{url!r} isn't a web address: it has a space in it (put the link in quotes)")
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError(f"{url!r} isn't a link jobwatch can keep: give the whole address, starting http:// or https://")
    host = parts.hostname or ""
    if "." not in host:
        raise ValueError(f"{url!r} has no host name in it")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise ValueError("that link has a sign-in (a user name or password) in it: jobwatch keeps no credentials, "
                         "so give the link without it")
    return sources.zoho_link(url)


def _variants(url: str) -> list[str]:
    """The ways one link may be kept: as given, cleaned of tracking, with and without a closing slash."""
    out = []
    for u in (url, alerts.clean_link(url)):
        out += [u, u.rstrip("/"), u.rstrip("/") + "/"]
    return list(dict.fromkeys(out))


def read_posting(url: str, get=None):
    """(the posting's text, the job read from it or None) from a link: a board jobwatch reads, else the page's
    JobPosting markup, else its plain text. ReadError, saying why, when it can't be read."""
    if site := filltext.browser_site(url):
        raise ReadError(f"{filltext.SITES[site]} shows a posting only to a signed-in browser, so jobwatch can't read "
                        "it (the extension's Read posting button can)")
    try:
        posting = sources.posting(url, get)
        if posting is None:
            try:
                posting = sources.page_posting(url, get)
            except sources.NotFound:
                raise
            except sources.SourceError:
                posting = None  # no markup on the page: its plain text is next
        if posting and posting.description.strip():
            return posting.description.strip(), posting
        return sources.page_text(url, get), None
    except sources.SourceError as e:
        raise ReadError(str(e).removeprefix(f"{url}: ")) from None


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def _pay_after(job, posting, text: str) -> tuple[str, str]:
    """(state, pay) once `text` is the job's: what store.set_description will do with the posted pay. A job that has
    one keeps it, unless it is only what a job site showed and the new link was read; else the pay the page's markup
    gave, else the pay read from the text."""
    weak = job.pay_from_card and posting is not None
    if job.salary_min is not None and not weak:
        return "kept", job.pay()
    seen = copy.copy(job)
    if posting and posting.salary_min is not None:
        seen.set_pay(posting.salary_min, posting.salary_max, posting.currency, posting.pay_per)
    if (seen.salary_min is None or seen.pay_from_card) and (found := parse_pay(text)):
        seen.set_pay(*found[:2], "USD", found[2], read="text")
    if seen.salary_min is None:
        return "none", ""
    return ("kept" if seen.pay() == job.pay() else "set"), seen.pay()


def relink(cfg, store: Store, key: str, url: str, text: str | None = None, keep_old: bool = True,
           reason: str = "", dry_run: bool = False, get=None, keep_text: bool = False) -> Relinked:
    """Make `url` the link of the job `key`, keeping the old link as its second link (keep_old), and give it posting
    text: `text` when given (it replaces what is there), else what the new link's page says when the job has none or
    has only what LinkedIn or Indeed showed. keep_text: the text there stays and the new link is never read (a site
    that doesn't allow it, or a posting known to be the same). dry_run reads the page and records nothing. ValueError
    when the job isn't one added by hand, the link is bad, is the job's own already, or is another tracked job's."""
    job, rec = store.find(key)
    label = f"{job.display_company}: {job.title}"
    if job.source != MANUAL:
        raise ValueError(f"{label} comes from its board, which sets its link; relink is for jobs added by hand or "
                         "from an alert")
    url = check_url(url)
    if alerts.clean_link(job.url or "") == alerts.clean_link(url):
        raise ValueError(f"{job.key} already has that link")
    if others := [k for k in store.keys_with_url(_variants(url)) if k != job.key]:
        ref = store.find(others[0])[0]
        raise ValueError(f"that link is already {others[0]} ({ref.display_company}: {ref.title}). If it is the same "
                         "opening, `jobwatch dupes` lists such pairs; relink would make two jobs share a link")
    out = Relinked(job.key, label, job.url or "", url, dry_run=dry_run)
    had = job.description.strip()
    out.old_chars = len(had)

    new_text, posting = (text or "").strip(), None
    if new_text:
        out.source = "pasted"
    elif keep_text:
        out.text, out.chars = ("kept" if had else "none"), len(had)
    elif had and not filltext.browser_site(job.url):
        out.text, out.chars = "kept", len(had)  # the link isn't LinkedIn's or Indeed's: its text was the posting's
    else:
        try:
            new_text, posting = read_posting(url, get)
            out.source = _host(url)
        except ReadError as e:
            out.text, out.why = "unread", str(e)
    if new_text:
        out.text, out.chars = ("replaced" if had else "saved"), len(new_text)

    old = (job.url or "").strip()
    held = (rec.get("alert_url") or "").strip()
    stays = "" if held == url else held  # a second link equal to the new link has become the first
    if keep_old and old:
        out.also_on = old if not stays or stays == old else ""
        if not out.also_on:
            out.also_on_why = f"the second link was already {stays}, which stays; the old link is in the note"
    host = _host(url)
    out.note = (f"link set to {host}" + (f", {reason.strip()}" if reason.strip() else "")
                + (f" (the old link was {old})" if old else ""))
    if new_text:
        out.pay_state, out.pay = _pay_after(job, posting, new_text)
    if dry_run:
        return out

    if held == url:
        store.clear_alert_url(job.key)
    if out.also_on:
        store.set_alert_url(job.key, out.also_on)
    store.set_url(job.key, url)
    if new_text:
        store.set_description(job.key, new_text, posting)
        if had and new_text != had:
            out.stale = bool(scorestate.mark_text_changed(cfg, store, [job.key],
                                                          f"the posting's text changed: taken from {host}"))
    store.add_note(job.key, out.note)
    return out


def summary(r: Relinked) -> str:
    """What a relink did (or, for a dry run, would do), a line each."""
    would = "Dry run: nothing recorded. " if r.dry_run else ""
    out = [f"{would}{r.key}: {r.label}", f"  link: {r.old_url or '(none)'}\n     -> {r.url}"]
    if r.also_on:
        out.append(f"  also on: {r.also_on}")
    elif r.also_on_why:
        out.append(f"  also on: {r.also_on_why}")
    else:
        out.append("  also on: the old link is dropped" if r.old_url else "  also on: none (it had no link)")
    if r.text in ("saved", "replaced"):
        said = f"{r.chars:,} characters {'pasted' if r.source == 'pasted' else 'read from ' + r.source}"
        out.append(f"  text: {said}" + (f", in place of {r.old_chars:,} characters" if r.text == "replaced" else "")
                   + ("; its fit score is marked stale" if r.stale else ""))
        out.append({"set": f"  posted pay: {r.pay}, read from the text",
                    "kept": f"  posted pay: {r.pay} (already set, unchanged)",
                    "none": "  posted pay: none (the text states no pay)"}[r.pay_state])
    elif r.text == "kept":
        out.append(f"  text: kept ({r.chars:,} characters; pass --text FILE to replace it)")
    elif r.text == "unread":
        left = f"the {r.old_chars:,} characters there stay" if r.old_chars else "it still has no posting text"
        out.append(f"  text: not read from the link: {r.why}; {left} "
                   "(`jobwatch relink KEY URL --text FILE`, or `mark KEY --text FILE`, gives it)")
    out.append(f"  note line: {r.note}")
    out.append("  unchanged: key, status, applied day, earlier notes, rounds, package, follow-ups")
    return "\n".join(out)
