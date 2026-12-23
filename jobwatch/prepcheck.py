"""Prepare's last step: read what it made the way a careful reader would before you apply, put right what can be, and
say plainly what still needs your eye. The Prepare dialog shows it beside each document.

- The resume: resume-kit's `resume verify --fix` (one model call, then checks that need none): a summary claim the
  facts don't back, one fact twice, a role that doesn't open with what the posting asks for, a phrase printed in three
  lines, a Key skills term its fact only says inside another word, a certification left off, the page count and how
  full the last page is. When it changed the version, the resume is built again and measured again: the keywords you
  confirmed that a fix took out go back on, and the keyword count and the ready bar judge the new build
  (prepgate.recheck). A resume already sent is only checked, never changed.
- The cover letter (the newest version): claim sentences its own check couldn't trace, written before the resume it
  should match, a claim the resume check found overstated said again in the letter, and the company never named.

The result is kept beside the letters (covers/<job>/check.json) with fingerprints of the resume and the letter it
read, so a later rebuild or a new letter marks it older. Nothing here invents a fact: what the facts don't support is
said, not written.
"""

from __future__ import annotations

import json
from datetime import datetime

from . import atsauto, callbook, callrec, cover, prepgate, prepset, tailor
from .config import Config
from .models import Job
from .prepare import file_digest, older_than
from .store import STAGES, Store

FILE = "check.json"
VERIFY_TIMEOUT = 240  # one model call (up to two minutes down the chain) and a PDF read
OLD_KIT = "This resume-kit has no final check (`resume verify`): update it to have the resume checked."


def _verify(argv: list[str], name: str, pdf, fix: bool, model: bool = True) -> dict | None:
    done = tailor._run([*argv, "verify", name, "--json", *(["--fix"] if fix else []),
                        *([] if model else ["--no-model"]), "--pdf", str(pdf)], VERIFY_TIMEOUT)
    if done.returncode:
        if "invalid choice" in (done.stderr or ""):
            return None
        raise tailor._fail("verify", done)
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise tailor.TailorError("resume-kit's check wasn't JSON: update it") from None


def _resume(cfg: Config, store: Store, job: Job, sent: bool) -> dict:
    pkg = store.package(job.key)
    if not (kept := pkg.resume()):
        return {"items": [], "note": "No resume yet: build it first."}
    if not tailor.ready(cfg.resume_kit):
        return {"items": [], "note": "resume-kit isn't set up, so the resume isn't checked."}
    argv = tailor.command(cfg.resume_kit)
    name = (pkg.file(kept.name).get("wording") or {}).get("version") or \
        tailor._version_for(job, kept, tailor._versions(argv))[0]
    # once: it fixes the version, so a batch replay (callbook.py) asking again would be a second, different, paid check
    got = callbook.once("verify", lambda: _verify(argv, name, kept, fix=not sent))
    if got is None:
        return {"items": [], "note": OLD_KIT}
    items = got["items"]
    if got.get("changed"):
        tailor.tailor(cfg, store, job.key, write=False)  # built again from the version as the check left it
        # a fix (a summary put right, a bullet swapped) can take a keyword out with it, and that rebuild doesn't add
        # any: the ones you confirmed go back on, as after the first build (tailor.tailor's atsauto.run)
        back = atsauto.run(cfg, store, job.key)
        again = _verify(argv, name, store.package(job.key).resume(), fix=False, model=False) or {"items": []}
        said = {i["say"] for i in items}
        items = [i for i in items if i["check"] != "pages"] + \
            [i for i in again["items"] if i["check"] == "pages" or (i["state"] == "open" and i["say"] not in said)]
        if back:
            items.append({"check": "keywords", "state": "fixed", "say": "Put back keywords you confirmed that the "
                          f"fixes took out: {', '.join(a['term'] for a in back)}."})
    return {"version": name, "by": got.get("by", ""), "rebuilt": bool(got.get("changed")), "items": items}


def _letter(store: Store, job: Job, resume: dict, built: str) -> dict:
    letter = cover.latest(store, job.key)
    if not letter:
        return {"items": [], "note": "No cover letter yet."}
    text = (cover.folder_of(store, job.key) / f"v{letter['version']}.md").read_text(encoding="utf-8")
    flat = " ".join(text.split()).lower()
    items = []
    if letter["flags"]:
        items.append({"check": "claims", "state": "open", "say": f"{letter['flags']} sentence(s) say more than your "
                      "resume and stories show: open the letter and read the marked ones."})
    else:
        items.append({"check": "claims", "state": "ok", "say": "Every claim traces to your resume or stories."})
    if older_than(letter["made"], built):
        items.append({"check": "matches", "state": "open", "say": "Written before this resume was built: draft it "
                      "again so the two tell one story."})
    for i in resume.get("items", []):
        if i.get("quote") and i["quote"].lower() in flat:
            items.append({"check": "claims", "state": "open", "say": f"Says “{i['quote']}”, which the resume check "
                          "found your facts don't back: edit that sentence."})
    if job.display_company.lower() not in flat:
        items.append({"check": "company", "state": "open", "say": f"Never names {job.display_company}."})
    return {"version": letter["version"], "items": items}


def letter_check(store: Store, job: Job) -> list[str]:
    """The letter half of the check, alone, for a letter made on the go (coverlive.py): what still needs your eye in
    the newest letter, in words. No model and nothing kept: the resume half is the last one kept, when there is one."""
    try:
        resume = json.loads((cover.folder_of(store, job.key) / FILE).read_text(encoding="utf-8")).get("resume")
    except (OSError, ValueError, AttributeError):
        resume = None
    kept = store.package(job.key).resume()
    built = store.package(job.key).file(kept.name).get("added", "") if kept else ""
    got = _letter(store, job, resume if isinstance(resume, dict) else {}, built)
    return [i["say"] for i in got["items"] if i["state"] == "open"]


def run(cfg: Config, store: Store, key: str) -> dict:
    """Check the job's resume and newest letter (fixing the resume where it can) and keep the result; see state()."""
    job, rec = store.find(key)
    folder = cover.folder_of(store, job.key)
    first, effort = prepset.choice(cfg, "check")
    with callrec.recording(folder, "check", first, effort):
        resume = _resume(cfg, store, job, rec.get("status") in STAGES)
        kept = store.package(job.key).resume()
        built = store.package(job.key).file(kept.name).get("added", "") if kept else ""
        letter = _letter(store, job, resume, built)
    keep = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "resume": resume, "cover": letter,
            "resume_file": file_digest(kept), "letter": letter.get("version")}
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / (FILE + ".new")
    tmp.write_text(json.dumps(keep, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(folder / FILE)
    out = state(store, job) or {}
    if resume.get("rebuilt"):  # the keyword count and the ready bar judged the resume the fixes replaced
        try:
            out["keywords"] = prepgate.recheck(cfg, store, job.key)
        except ValueError:
            pass  # no posting text or no reader: the check's own result stands
    return out


def state(store: Store, job: Job) -> dict | None:
    """The last check: {at, resume: {version, by, rebuilt, items, note}, cover: {version, items, note}, counts:
    {fixed, open}, older (the resume or the letter changed since)}; None when none ran."""
    try:
        kept = json.loads((cover.folder_of(store, job.key) / FILE).read_text(encoding="utf-8"))
        kept["resume"], kept["cover"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    letter = cover.latest(store, job.key)
    older = kept.get("resume_file") != file_digest(store.package(job.key).resume()) or \
        kept.get("letter") != (letter["version"] if letter else None)
    items = kept["resume"].get("items", []) + kept["cover"].get("items", [])
    counts = {s: sum(i["state"] == s for i in items) for s in ("fixed", "open")}
    return {**{k: v for k, v in kept.items() if k not in ("resume_file", "letter")}, "counts": counts, "older": older}
