"""Digests as Markdown (to read) or JSON (for other tools)."""

from __future__ import annotations

import json
from datetime import date
from typing import TYPE_CHECKING

from . import failures, knockout, lca, levels, origin, storyfit
from .boardfirst import alert_link
from .filters import STAFFING_WHY, staffing_label
from .localday import local_day, local_when
from .models import Job
from .origin import LABELS
from .quiet import parked, snoozed_until, uncontacted
from .score import scorer_label
from .sources import candidate_home
from .store import ENDED, STAGES, TALKING, closed_state
from .watch import MANY_ROLES, Digest, Entry, FetchReport, scorable

if TYPE_CHECKING:
    from .applynext import Order, Pick


def fetch_summary(r: FetchReport) -> str:
    out = [f"Checked {r.boards} board(s): {r.jobs} open roles, {len(r.new)} new."]
    if r.emails is not None:
        out[0] = out[0][:-1] + f" (with {r.emails} job-alert email(s) from the mailbox)."
    if r.not_due:
        out[0] += f" {len(r.not_due)} slow board(s) wait for a later check (`jobwatch fetch --all` reads them now)."
    if r.watching:
        out.append(f"  now watching: {', '.join(r.watching)}")
    out += [f"  failed {board}: {failures.plain(r.kinds[board], err)} ({err})" if board in r.kinds
            else f"  failed {board}: {err}" for board, err in r.errors.items()]
    out += [f"  paused {board}: it stays on the watchlist and is asked again once a week" for board in r.paused]
    out += [f"  resumed {board}: it answers again" for board in r.resumed]
    out += [f"  warning {board}: {text}" for board, text in r.warnings.items()]
    out += [f"  cut {board}: {text}" for board, text in r.cut.items()]
    return "\n".join(out)


def person_text(p: dict) -> str:
    """ "Ana Li (Staff Engineer) [messaged 3×, last 2025-03-02]" """
    return p["name"] + (f" ({p['position']})" if p.get("position") else "") + (f" [{p['why']}]" if p.get("why") else "")


def people(contacts: list[dict], most: int = 3) -> str:
    """ "Ana Li (Staff Engineer) [messaged 3×, last 2025-03-02]; Bo Chen and 2 more" """
    return "; ".join(person_text(p) for p in contacts[:most]) + (
        f" and {len(contacts) - most} more" if len(contacts) > most else "")


def know_lines(contacts: list[dict], most: int = 3, bullet: str = "  - ") -> list[str]:
    """Whom you know, as lines to read: "You know: Ana Li (Staff Engineer)" for one person; for two or more "You know:"
    and each person on a line of their own under it, indented ("  - Ana Li (Staff Engineer) [messaged 3×]", then
    "  - and 2 more" past `most`). Nobody: no lines."""
    if len(contacts) < 2:
        return [f"You know: {person_text(contacts[0])}"] if contacts else []
    more = [f"{bullet}and {len(contacts) - most} more"] if len(contacts) > most else []
    return ["You know:", *(bullet + person_text(p) for p in contacts[:most]), *more]


VERDICTS = {"met": "met", "partial": "partly", "not_met": "missing"}


def _trim(text: str, most: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def fit_lines(fit: dict) -> list[str]:
    """A fit score and why: "Fit 85/100, must-haves 5/6", then each requirement with its verdict and the
    resume's words that back it. Scores saved before requirements were kept show only the first line."""
    out = [f"Fit {fit['score']:.0f}/100, must-haves {fit['must_haves_met']}/{fit['must_haves_total']}"
           + (f" (scored by {scorer_label(fit['scored_by'])})" if fit.get("scored_by") else "")]
    out += [f"Reconciled with your profile: {note}" for note in fit.get("reconciled") or []]
    if fit.get("soft_traits"):
        out.append("Not counted, personality traits a resume can't show (the score was made with them): "
                   + "; ".join(fit["soft_traits"]))
    out += storyfit.lines(fit)
    for r in fit.get("requirements") or []:
        kind = ("must" if r["kind"] == "must_have" else "nice") + (", core" if r.get("core") else "")
        quote = f'  "{_trim(r["evidence"][0], 90)}"' if r.get("evidence") else ""
        out.append(f"  {VERDICTS.get(r['verdict'], r['verdict']):7} [{kind}] {_trim(r['requirement'], 80)}{quote}")
    return out


REFUSED_LINE = "Expected pay: Levels.fyi is refusing jobwatch's requests for now; it's asked again tomorrow."


def pay_lines(pay, job: Job) -> list[str]:
    """Expected pay from Levels.fyi and how it was worked out, with its page and credit."""
    if pay == levels.PENDING:
        return ["Expected pay: not looked up yet (Levels.fyi is asked a few pages at a time); try again shortly."]
    if pay == levels.REFUSED:
        return [REFUSED_LINE]
    if not isinstance(pay, levels.Estimate):
        return []
    return [f"Expected pay: {pay.line(job.pay())}", *(f"  - {w}" for w in pay.why), f"  {pay.credit}: {pay.url}"]


def lca_lines(est: lca.Estimate | None) -> list[str]:
    """Base pay filed for H-1B hires and how it was worked out, with its credit."""
    if not est:
        return []
    label = est.label[0].lower() + est.label[1:]
    return [f"{est.line()} ({label})", *([f"  {lca.MARKET_NOTE}"] if est.market else []),
            *(f"  - {w}" for w in est.why), f"  {est.credit}" + lca_browse(est),
            *(f"  Download the DOL file ({f['label']}, Excel, 100 MB+; too large for a browser to open): {f['url']}"
              for f in est.downloads())]


def lca_browse(est: lca.Estimate) -> str:
    """Where the filings can be browsed: h1bdata.info's search, named as the third-party site it is (no DOL file)."""
    return (f"; browse the filings on {lca.THIRD_PARTY}, a third-party site that republishes it (not the DOL): "
            f"{est.search_url}" if est.search_url else "")


def posted_note(job: Job) -> str:
    """"posted as <the posting's title>" for a job shown under the person's own (Job.posted_title), else ""."""
    return f"posted as {job.posted_as}" if job.posted_as else ""


def _line(e: Entry) -> list[str]:
    j = e.job
    facts = [j.display_company, posted_note(j), "; ".join(j.places[:3]) + (" …" if len(j.places) > 3 else "")]
    if j.pay():
        facts.append(j.pay())
    if (age := j.age_days()) is not None:
        facts.append("posted today" if age == 0 else f"posted {'about ' if j.posted_approx else ''}{age}d ago")
    out = [f"### [{j.title}]({j.url})", " · ".join(f for f in facts if f)]
    if j.link_note:
        out.append(f"**Link:** {j.link_note}")
    if e.same_title:
        places = sorted({loc for other in e.same_title for loc in other.locations[:1]} - set(j.locations))
        out.append(f"Also posted {len(e.same_title)} more time(s)"
                   + (f": {'; '.join(places[:4])}" if places else ""))
    if e.fit:
        f = e.fit
        old = " (stale score)" if f.get("stale") else ""  # made again only once it's decided (jobwatch scores)
        by = f" (scored by {scorer_label(f['scored_by'])})" if f.get("scored_by") else ""
        story = f.get("story") or {}
        gaps = storyfit.open_gaps(f)
        mine = f" · {story['must_met']}/{story['must_total']} with your stories" if story else ""
        out.append(f"**Fit {f['score']:.0f}/100**{old}, must-haves {f['must_haves_met']}/{f['must_haves_total']}{mine}"
                   f"{by}. " + (f"Gaps: {'; '.join(gaps)}" if gaps else "No must-have gaps."))
        if story.get("covered"):
            out.append("Covered by your stories: " + "; ".join(f"{r['requirement']} ({r['title']})"
                                                                for r in story["covered"]))
        out += storyfit.years_lines(f)
    elif not scorable(j):
        out.append(f"{MANY_ROLES[1]}.")
    if isinstance(e.pay, levels.Estimate):  # set on queued jobs only, never in a digest
        out.append(f"Expected pay: {e.pay.line(j.pay())} ({e.pay.credit}: {e.pay.url})")
    if e.est:  # a guess, said as one, and only for a posting that lists no pay
        out.append(f"{e.est.label()} (an estimate: {e.est.detail})")
    if e.lca:
        out.append(f"{e.lca.line()} ({e.lca.label[0].lower() + e.lca.label[1:]}; {e.lca.credit}"
                   + lca_browse(e.lca) + ")" + (f" {lca.MARKET_NOTE}" if e.lca.market else ""))
    # a duplicate is said in plain words, first in the note as on the card, not in the Check line
    if warns := [w for w in e.warnings if not (e.duplicate and w == e.duplicate.line)]:
        out.append(f"**Check:** {'; '.join(warns)}")
    if e.staffing:  # the tag the page shows, and what it rests on
        out.append(f"**{staffing_label(e.staffing, j.agency)}:** {STAFFING_WHY[e.staffing]}")
    if e.keywords:
        out.append(f"Keywords: {', '.join(e.keywords)}")
    out += know_lines(e.contacts)
    if state := closed_state(e.record):
        on = local_day(e.record["closed"])
        out.append(f"**Closed** {on}: the posting is gone from the board." if state == "closed"
                   else f"**Checking** {on}: the posting looks gone; one more look confirms it.")
    if notes := ([e.duplicate.plain] if e.duplicate else []) + ([e.record["note"]] if e.record.get("note") else []):
        out.append("Note: " + "\n".join(notes))
    out.append(f"Source: {found_on(j, e.record.get('via'))}")
    out.append(seen_line(j, e.record))
    if alert := alert_link(e.record):  # the title above is the company's own posting; the alert's link is kept
        out.append(f"Also on: {alert}")
    out.append(f"`{j.key}`" + (f" (via {e.record['via']})" if e.record.get("via") else ""))
    return [*out, ""]


BOARDS = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "workable": "Workable", "workday": "Workday",
          "eightfold": "Eightfold", "jibe": "Jibe", "rippling": "Rippling", "oracle": "Oracle Recruiting Cloud",
          "smartrecruiters": "SmartRecruiters", "avature": "Avature", "icims": "iCIMS",
          "jobvite": "Jobvite", "taleo": "Taleo", "comeet": "Comeet", "gem": "Gem", "recruitee": "Recruitee"}


def seen_line(job: Job, rec: dict) -> str:
    """"Seen from: LinkedIn alert, also Workday board · ingested 2026-12-02 09:13"."""
    when = local_when(rec.get("first_seen"))
    return f"Seen from: {origin.line(job, rec)}" + (f" · ingested {when}" if when else "")


def found_on(job: Job, via: str | None = None) -> str:
    """Where a job came from, in words: "Acme's Greenhouse board", "a LinkedIn job-alert email, matched to Acme's
    Lever board", "an Indeed job-alert email (not found on the company's board)", or "added by hand"."""
    if job.source == "hn":
        board = "Hacker News' \"Who is hiring?\" thread"
    elif job.source == "vc":
        board = f"the {job.company.split('/')[0]} VC portfolio board"
    elif job.source == "google":
        board = "Google Careers"
    elif job.source == "amazon":
        board = "amazon.jobs"
    elif job.source == "sitemap":
        board = f"{job.display_company}'s careers site"
    elif job.source != "manual":
        board = f"{job.display_company}'s {BOARDS.get(job.source, job.source)} board"
    else:
        board = ""
    if not via:
        return board or "added by hand (a link or `jobwatch add`)"
    sender = LABELS.get(via, via.removesuffix("-alert").replace("-", " ").title())
    email = f"{'an' if sender[0] in 'AEIOU' else 'a'} {sender}" + ("" if via.endswith("-list") else
                                                                    " job-alert email")
    return f"{email}, matched to {board}" if board else f"{email} (not found on the company's board)"


def to_markdown(d: Digest, title: str = "jobwatch digest", more: str = "", pace: dict | None = None) -> str:
    """The digest to read. When the limit cut some (d.total), it says so, and ends with `more`: how to see
    them. `pace`: today's applications against the pace (see watch.pace)."""
    more_n = d.total - len(d.entries)
    out = [f"# {title}", "", (f"Top {len(d.entries)} of {d.total}" if more_n > 0 else str(len(d.entries)))
           + " matching job(s)."]
    if d.rejected:
        out[-1] += " Filtered out: " + ", ".join(f"{n} by {k}" for k, n in sorted(d.rejected.items())) + "."
    if d.flagged:
        out.append(knockout.left_out_line(len(d.flagged)) + ".")
    if pace:
        out.append(pace["line"] + ("" if pace["line"].endswith((".", "!")) else "."))
    if d.scored:
        out.append(f"Scored {d.scored} with shortlist-ai.")
    if d.note:
        out.append(d.note)
    out += [f"- scoring failed for {k}: {v}" for k, v in d.score_errors.items()]
    out.append("")
    for e in d.entries:
        out += _line(e)
    if more_n > 0:
        out.append(f"{more_n} more match" + (f": {more}" if more else "."))
    return "\n".join(out).rstrip() + "\n"


def queue_markdown(entries: list[Entry], order: Order | None = None) -> str:
    """The queue. With `order` (applynext.order): the top jobs to apply to first, then every job in that order, each
    with its place and why, then the ones that are not now, with the reason; without it, in the order queued."""
    if not entries:
        return "The queue is empty. Add jobs with `jobwatch queue <key>`.\n"
    out = [f"# Apply queue ({len(entries)})", ""]
    if not order:
        for e in entries:
            out += _line(e)
        return "\n".join(out).rstrip() + "\n"
    if top := order.top():
        out += ["## Apply next", "", "An order, not a go: which to apply to first, and why. Nothing is changed.", ""]
        out += [f"{p.rank}. {p.entry.job.title}, {p.entry.job.display_company}: {p.line}" for p in top]
        out.append("")
    if n := sum(knockout.flagged(p.entry) for p in order.not_now):
        out += [knockout.left_out_line(n) + ", under Not now.", ""]
    if order.ranked:
        out += ["## In that order", ""]
    for p in order.ranked:
        out += _picked(p, f"**Apply next, no. {p.rank}:** {p.line}")
    if order.not_now:
        out += [f"## Not now ({len(order.not_now)})", "", "Left out of the order, with the reason.", ""]
        for p in order.not_now:
            out += _picked(p, f"**Not now:** {p.line}")
    return "\n".join(out).rstrip() + "\n"


def _picked(p: Pick, said: str) -> list[str]:
    """A queued job as the report lists it, with where it stands in the order (`said`) under its heading."""
    block = _line(p.entry)
    return [block[0], said, *block[1:]]


PLAIN, AFTER_ROUND, HIDDEN = "plain", "after_round", "hidden"  # what follow_kind says


def follow_kind(rec: dict, round_day: str | None = None) -> str:
    """How an application's follow-up day relates to its next scheduled round: "" for none (or an ended
    application), HIDDEN when it falls before the round (chasing someone you are about to meet is pointless, so it is
    shown, counted and reminded nowhere), AFTER_ROUND when it is after it (the check-in once the round is done) and
    PLAIN otherwise. `round_day` is the round's day (ISO); without it the record's own `next_round` is used
    (Store.applications sets it). A follow-up on the round's own day is PLAIN: for a meeting with no time it is
    that day's marker."""
    follow = rec.get("follow_up")
    if not follow or rec["status"] in ENDED:
        return ""
    nxt = round_day or rec.get("next_round")
    return PLAIN if not nxt or follow == nxt else HIDDEN if follow < nxt else AFTER_ROUND


def follow_phrase(rec: dict, round_day: str | None = None) -> str:
    """The follow-up day as the text lists say it: "follow up 2026-12-14 (after the round)", "follow up 2026-12-03",
    "" for none or one before the round (not shown anywhere)."""
    kind = follow_kind(rec, round_day)
    if not kind or kind == HIDDEN:
        return ""
    return f"follow up {rec['follow_up']}" + (" (after the round)" if kind == AFTER_ROUND else "")


def due(rec: dict, today: str | None = None, round_day: str | None = None) -> bool:
    """An open application (or a queued job) whose follow-up day has come, and isn't before its next round. A
    skipped job's leftover follow-up isn't due: skipping it ended it."""
    return (bool(rec.get("follow_up")) and rec["status"] in ("queued", *STAGES) and rec["status"] not in ENDED
            and rec["follow_up"] <= (today or date.today().isoformat())
            and follow_kind(rec, round_day) != HIDDEN)


def follow_up_due(rec: dict, q: dict | None = None, today: str | None = None, round_day: str | None = None) -> bool:
    """A follow-up to act on now: due(), unless the application is parked (`q` is its quiet.assess: cold, or quiet
    for so long that chasing it is pointless). Every list, count, tile, reminder and tool that says "follow up now"
    asks this one, so they all agree; due() alone only says the day has come. An application with no recruiter
    contact on record (quiet.uncontacted) is never one: it waits, and goes quiet in time. One whose follow-up day
    is before its next scheduled round never is either (follow_kind)."""
    return due(rec, today, round_day) and not parked(q) and not uncontacted(rec)


# The older four-way split of the applications: needs (a follow-up to act on now, or someone replied: screening,
# interviewing, offer), waiting (applied, within the quiet days: nothing to do), quiet (no news for weeks, cold ones
# and snoozed ones) and closed (rejected, withdrawn, closed by company). The Applications tab now says Open and Closed
# with Your move across them (appstatus.py); this stays as the assistant's tool's `group` and for old links.
GROUPS = ("needs", "waiting", "quiet", "closed")


def group_of(rec: dict, q: dict | None = None, today: str | None = None) -> str:
    """The older group (see GROUPS) of an application; `q` is its quiet.assess."""
    day = date.fromisoformat(today) if today else date.today()
    if rec["status"] in ENDED:
        return "closed"
    if snoozed_until(rec, day):
        return "quiet"
    if follow_up_due(rec, q, day.isoformat()) or rec["status"] in TALKING:
        return "needs"
    return "quiet" if q else "waiting"


def quiet_line(q: dict) -> str:
    """ "Gone quiet: 25 days (since 2026-09-19), posting open. A short check-in..." and, under it, whom you know (see
    know_lines: one line for one person, one per line for more)"""
    out = (f"**Gone quiet:** {q['days']} days (since {q['since']}), posting "
           f"{'open' if q['posting_open'] else 'closed'}. {q['advice']}")
    return "\n".join([out, *know_lines(q.get("contacts") or [])])


def applications_markdown(rows: list[tuple[Job, dict]], today: str | None = None,
                          homes: dict[str, str | None] | None = None, quiet: dict[str, dict] | None = None,
                          more: str = "", resume_scores: dict[str, dict | None] | None = None,
                          places: dict[str, dict] | None = None) -> str:
    """resume_scores: {job key: resumescore.compact(...)}: a job with one shows "resume 87" among its facts.
    places: {job key: appstatus place} (appstatus.for_store), for the counts under the heading; without it they are
    worked out from the records alone, which can't see a scheduled round or how far a rejection got."""
    if not rows:
        return "No applications yet. Mark a job applied, or add one with `jobwatch add \"Company\" \"Title\"`.\n"
    counts: dict[str, int] = {}
    for _, rec in rows:
        counts[rec["status"]] = counts.get(rec["status"], 0) + 1
    late = sum(follow_up_due(rec, (quiet or {}).get(job.key), today) for job, rec in rows)
    out = [f"# Applications ({len(rows)})", "", ", ".join(f"{n} {s}" for s, n in counts.items())
           + (f". **{late} to follow up on now.**" if late else "."), ""]
    from . import appstatus  # appstatus asks this module for follow_up_due

    placed = places or appstatus.places(rows, quiet, today)
    day = date.fromisoformat(today) if today else None
    asleep = sum(bool(snoozed_until(rec, day)) and placed[job.key]["sub"] == "quiet" for job, rec in rows)
    out[-2] += " " + appstatus.summary(appstatus.tally(placed), asleep)
    for job, rec in rows:
        title = f"[{job.title}]({job.url})" if job.url else job.title
        facts = [f"**{rec['status']}**", posted_note(job),
                 f"applied {rec['applied_at']}" if rec.get("applied_at") else "",
                 job.pay(),f"resume score {s['score']}" + (" (older)" if s.get("older") else "")
                 if (s := (resume_scores or {}).get(job.key)) else "",
                 {"closed": "posting closed", "checking": "posting may have closed"}.get(closed_state(rec), "")]
        out += [f"### {job.display_company}: {title}", " · ".join(f for f in facts if f)]
        if line := " · ".join(x for x in (rec.get("next_step"), follow_phrase(rec)) if x):  # none before a round
            out.append(("**Due:** " if follow_up_due(rec, (quiet or {}).get(job.key), today) else "Next: ") + line)
        if q := (quiet or {}).get(job.key):
            out.append(quiet_line(q))
        if until := snoozed_until(rec):
            out.append(f"**Snoozed** until {until}: not counted as quiet before then.")
        if rec.get("note"):
            out.append(f"Note: {rec['note']}")
        if home := (homes or {}).get(job.key) or candidate_home(job.url):
            out.append(f"Status page (sign in): {home}")
        out += [f"`{job.key}`", ""]
    if more:
        out.append(more)
    return "\n".join(out).rstrip() + "\n"


def cold_markdown(rows: list[tuple[Job, dict]], quiet: dict[str, dict] | None = None, today: str | None = None) -> str:
    """The cold applications (quiet.uncontacted: applied, no round on record), each with where it sits and whether it
    would be under Your move if the rule didn't keep it out. Changes nothing."""
    from . import appstatus  # appstatus asks this module for follow_up_due

    day = date.fromisoformat(today) if today else date.today()
    cold = [(job, rec) for job, rec in rows if uncontacted(rec)]
    if not cold:
        return "No cold applications.\n"
    was = {job.key: not snoozed_until(rec, day) and due(rec, day.isoformat()) and not parked((quiet or {}).get(job.key))
           for job, rec in cold}
    out = [f"{len(cold)} cold application{'s' * (len(cold) != 1)} (applied, no recruiter call or round on record). "
           f"{sum(was.values())} would be under Your move without the rule.", ""]
    for job, rec in cold:
        facts = [posted_note(job), appstatus.label(appstatus.place(rec, (quiet or {}).get(job.key), day.isoformat())),
                 f"applied {rec['applied_at']}" if rec.get("applied_at") else "",
                 f"follow-up {rec['follow_up']}" if rec.get("follow_up") else "",
                 "was under Your move" if was[job.key] else ""]
        out.append(f"- {job.display_company}: {job.title} ({', '.join(f for f in facts if f)}) `{job.key}`")
    return "\n".join(out) + "\n"


def quiet_markdown(rows: list[tuple[Job, dict]], found: dict[str, dict]) -> str:
    """The applications that have gone quiet, the longest quiet first, each with what to do next."""
    if not found:
        return "Nothing has gone quiet. An application is quiet after a few weeks with no news; see `quiet:` " \
               "in the watchlist.\n"
    out = [f"# Gone quiet ({len(found)})", ""]
    for job, rec in sorted((r for r in rows if r[0].key in found), key=lambda r: -found[r[0].key]["days"]):
        title = f"[{job.title}]({job.url})" if job.url else job.title
        facts = [f"**{rec['status']}**", posted_note(job), quiet_line(found[job.key])]
        out += [f"### {job.display_company}: {title}", " · ".join(f for f in facts if f), f"`{job.key}`", ""]
    out.append("To push one out: `jobwatch snooze KEY [--days 7]`. To end one: `jobwatch mark rejected KEY` (or "
               "withdrawn). A cold one (no reply in a couple of weeks) is no follow-up due: a note (`jobwatch mark "
               "KEY --add-note TEXT`) or a follow-up day ahead brings it back. `jobwatch check` refreshes whether the "
               "postings are still up. Nothing changes by itself.")
    return "\n".join(out) + "\n"


def to_json(d: Digest) -> str:
    return json.dumps({
        "jobs": [{**{k: v for k, v in e.job.to_dict().items() if k != "description"},
                  "status": e.record["status"], "first_seen": e.record["first_seen"], "via": e.record.get("via"),
                  "alert_url": alert_link(e.record) or None, **origin.fields(e.job, e.record),
                  "relevance": e.relevance, "keywords": e.keywords, "focus": e.focus, "fit": e.fit,
                  "not_scored": None if scorable(e.job) else MANY_ROLES[1], "contacts": e.contacts,
                  "same_title": [{"key": o.key, "url": o.url, "locations": o.locations} for o in e.same_title],
                  "duplicate_of": e.duplicate.to_dict() if e.duplicate else None}
                 for e in d.entries],
        "rejected": d.rejected, "scored": d.scored, "score_errors": d.score_errors, "note": d.note,
        "total": max(d.total, len(d.entries)),
        # left out for a must-have you'd answer No to (knockout.py)
        "knockouts": [{"key": e.job.key, "title": e.job.title, "company": e.job.display_company,
                       "hits": [h.to_dict() for h in e.knockouts]} for e in d.flagged],
    }, indent=2, ensure_ascii=False)
