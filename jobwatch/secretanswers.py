"""Application packages that still hold a password or a private number saved by an earlier version (see
secretfields.py): listed by job and field label, never by value, and deleted when asked."""

from __future__ import annotations

import re

from . import secretfields
from .package import MANIFEST, Package, _safe
from .store import Store


def stored(store: Store, key: str = "") -> list[dict]:
    """The packages that hold such a field: key, company, title, folder and labels, never a value. `key`: that job
    only. A folder whose job is no longer tracked is listed too, by its folder."""
    if not store.packages.is_dir():
        return []
    jobs = {_safe(job.key): job for job, _ in store.iter_jobs(include_closed=True)}
    only = _safe(store.find(key)[0].key) if key else ""
    found = []
    for folder in sorted(store.packages.iterdir()):
        if not (folder / MANIFEST).is_file() or (only and folder.name != only):
            continue
        labels = Package(store.packages, folder.name).secret_labels()
        if labels:
            job = jobs.get(folder.name)
            found.append({"key": job.key if job else None, "company": job.display_company if job else "",
                          "title": job.title if job else "", "folder": folder.name, "labels": labels})
    return found


def labels(store: Store, key: str) -> str:
    """Every field label of one job's package, never a value: to find one the rules in secretfields.py don't know.
    Says which entry's value, and whether the note, mentions a password."""
    job = store.find(key)[0]
    data = Package(store.packages, job.key).data()
    about = re.compile(r"pass ?(?:word|code)|\bpwd\b", re.I)
    out = [f"{job.display_company}, {job.title}  [{job.key}]: {len(data['answers'])} saved fields (labels only)"]
    for a in data["answers"]:
        marks = [] if a["answer"] != secretfields.MASK else ["hidden"]
        if about.search(a["answer"]) and not marks:
            marks.append("its value mentions a password")
        out.append(f"  {secretfields.label(a['question'])}" + (f"  ({marks[0]})" if marks else ""))
    if about.search(data["note"]):
        out.append("The note kept with it mentions a password.")
    return "\n".join(out)


def remove(store: Store, key: str = "") -> list[dict]:
    """Delete those entries from the packages (every other answer, file and note stays); returns what stored() said
    of them."""
    found = stored(store, key)
    for f in found:
        Package(store.packages, f["folder"]).remove_secrets()
    return found


def text(found: list[dict], removed: bool = False) -> str:
    """`jobwatch secret-answers`: jobs and labels, never a value."""
    if not found:
        return "No application package holds a password or private number."
    count = sum(len(f["labels"]) for f in found)
    out = [f"{'Deleted' if removed else 'Found'} {count} saved field{'s' * (count != 1)} in {len(found)} "
           f"application package{'s' * (len(found) != 1)} (labels only):", ""]
    for f in found:
        out.append(f"{f['company']}, {f['title']}  [{f['key']}]" if f["key"] else f"(untracked job) {f['folder']}")
        out += [f"  {name}" for name in f["labels"]]
    out += ["", "Backups made before now still hold them. Change any password listed." if removed else
            "`jobwatch secret-answers --remove` deletes them (add a job's key to delete only that job's)."]
    return "\n".join(out)
