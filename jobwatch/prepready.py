"""Which queued jobs are "ready to review and apply": the packet Batch Prepare, the overnight run or a Prepare made is
finished, so the Queue puts them first, each with a "Ready to apply" badge (static/page/queue-ready.js).

A job is ready when all of these hold (`blocked` says which one does not, in plain words; "" is ready):
- its own TAILORED resume is kept (Package.resume): a general resume never counts;
- (no cover letter is needed: few forms ask for one, and the extension drafts it when one does, see coverlive.py; a
  letter that exists is still read by the final check and shown);
- the ATS check ran on that resume (not older than it) and the ready bar (prepgate.py) passes;
- Apply next ranks it (applynext.py): a job under Not now (an application limit or one in flight at the company in the
  past 30 days, closed, on hold, a duplicate, a must-have you'd answer No to) never enters, and no job that was
  applied to or skipped is ever in the Queue.

`at` is when the packet was finished: the Prepare run's own finish time where one kept it (prepmany.py), else the
newest of the resume's and the letter's times. Within the group the page shows best fit first, then the newest `at`.
Nothing here changes a job: it only reads what is kept.
"""

from __future__ import annotations

from . import prepare, prepgate, prepmany
from .config import Config
from .package import Package
from .store import STAGES, Store


def blocked(*, tailored: bool, ats_done: bool, gate_ok: bool, rank: int | None, closed: bool, status: str) -> str:
    """Why a job is not ready; "" when it is. The one place the rule lives."""
    if status in (*STAGES, "skipped"):
        return "already acted on"
    if closed:
        return "the posting is closed"
    if rank is None:
        return "not now"
    if not tailored:
        return "no tailored resume"
    if not ats_done:
        return "no ATS check of this resume"
    if not gate_ok:
        return "under the ready bar"
    return ""


def _ats_done(ats: dict | None) -> bool:
    return bool(ats) and not ats.get("older") and ats.get("tailored") is not False


def _at(state: dict, item: dict | None) -> str:
    if item and item.get("state") == "ready" and item.get("finished"):
        return item["finished"]
    return max(filter(None, [(state.get("resume") or {}).get("made"), (state.get("cover") or {}).get("made")]),
               default="")


def packets(cfg: Config, store: Store, order) -> dict[str, dict]:
    """{job key: {at, by, reviewed, resume, ats (percent or None), letter (version, None with no letter), auto_draft}}
    of the ready jobs.
    `order`: applynext.Order of the queue."""
    items = prepmany.load(store)["items"]
    out = {}
    for p in order.picks:
        job, rec = p.entry.job, p.entry.record
        kept = Package(store.packages, job.key).resume()
        if not kept:
            continue  # no tailored resume (`blocked` says so too): skip the file reads below for most of the queue
        state = prepare.state(cfg, store, job, kept.name)
        why = blocked(tailored=True, ats_done=_ats_done(state.get("ats")), gate_ok="gate" not in state, rank=p.rank,
                      closed=bool(rec.get("closed")), status=rec.get("status") or "")
        if why:
            continue
        item = items.get(job.key)
        item = item or {}
        out[job.key] = {"at": _at(state, item), "by": item.get("by") or "", "reviewed": bool(item.get("reviewed")),
                        "resume": state["resume"]["name"], "ats": prepgate.percent(state["ats"]),
                        "letter": (state.get("cover") or {}).get("version"),
                        "auto_draft": state["resume"]["auto_draft"]}
    return out
