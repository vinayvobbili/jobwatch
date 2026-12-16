"""Answers the person typed or chose by hand into a field the extension left to them (or overwrote), kept as they are
made: what POST /ext/learn does. The extension sends only those fields, so unlike the whole form at Submit
(autofill.keep_answers) they are merged into the job's package, one question at a time, and the next application's
lookup finds them like any past answer. A password, private number or date of birth is never kept (secretfields.py)."""

from __future__ import annotations

from . import secretfields
from .autofill import _asked, job_for
from .store import Store


def keep_typed(store: Store, body: dict) -> dict:
    """Merge the typed answers ([{question, answer}]) into the package of the job the page is for. An empty answer
    (a field the person cleared) takes that question out again. It never changes the job's status. A page jobwatch
    doesn't know is not saved (`saved` false): the whole form is kept at Submit, and it holds these too."""
    url = str(body.get("url") or "").strip()
    if not url:
        raise ValueError("send the page's address (url)")
    sent = body.get("answers")
    if not isinstance(sent, list) or not sent or not all(isinstance(a, dict) for a in sent):
        raise ValueError("send the typed answers, as a list of {question, answer}")
    found = job_for(store, url)
    if not found:
        return {"saved": False, "why": "jobwatch doesn't know this job: save the posting first"}
    job = found[0]
    if not (kept := secretfields.split(sent)[0]):
        return {"saved": False, "why": "only a password, private number or date of birth, which jobwatch never keeps"}
    pkg = store.package(job.key)
    now = {_asked(a) for a in kept}
    pkg.write(answers=[a for a in pkg.data()["answers"] if _asked(a) not in now]
              + [a for a in kept if str(a.get("answer") or "").strip()])
    return {"saved": True, "key": job.key, "count": len(kept)}
