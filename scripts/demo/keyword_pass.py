"""Seed a made-up queued job whose keyword pass has missing keywords your facts show in other words (atsjudge.py),
to look at the Keyword pass dialog on a page of its own. No model is asked: the posting's keywords and the facts'
judgement are written into their caches as if "Demo model" had answered, and the kept check is one from before facts
were judged, so opening the dialog judges them (from the cache) as it would after an upgrade.

    python scripts/demo/keyword_pass.py -o /tmp/keyword-pass
    jobwatch -c /tmp/keyword-pass/jobwatch.yaml ui --port 8931 --no-browser

Made-up company, person and facts only.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from jobwatch import ats, atsai, atsjudge, atsterms, config, prepare
from jobwatch.store import Store

WATCHLIST = "companies:\n  - greenhouse:initech\nstate: state.db\ncache: cache\nfetch_every: off\nresume: resume.txt\n"
POSTING = """Build the assistant our support team works in.

Requirements:
- Retrieval systems over our help center and tickets
- Tool use: the assistant calls our billing and order APIs
- AI evaluation before every release
- Agent memory across long conversations
- Python and Terraform
"""
RESUME = """Jordan Rivera
jordan@example.com  3035550142

Experience
Platform Engineer, Globex (2019-2024)
- Wrote Python tooling for the on-call rotation

Education
BS Computer Science, Boulder, CO

Skills
Python
"""
PROFILE = """roles:
  - title: Platform Engineer
    org: Globex, Boulder, CO
    bullets:
      b_search: Built a vector-search pipeline over 2M support tickets so agents find past fixes in seconds
      b_router: Wrote a tool router that lets the assistant call the billing and order APIs with typed arguments
      b_evals: Ran a nightly eval suite of 400 graded conversations that gates every release
      b_cache: Added a Redis cache in front of the pricing API
"""
TERMS = [{"term": t, "kind": "must"} for t in
         ("Retrieval systems", "Tool use", "AI evaluation", "Agent memory", "Python", "Terraform")]
SHOWN = {"retrieval systems": {"id": "b_search", "quote": "vector-search pipeline over 2M support tickets"},
         "tool use": {"id": "b_router", "quote": "tool router that lets the assistant call the billing and order APIs"},
         "ai evaluation": {"id": "b_evals", "quote": "nightly eval suite of 400 graded conversations"}}


def build(out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    watchlist, mark = out / "jobwatch.yaml", out / ".keyword-pass-demo"
    if (out / "state.db").exists() and not mark.exists():
        raise SystemExit(f"{out} holds a state.db and isn't this script's folder: nothing changed")
    mark.touch()
    watchlist.write_text(WATCHLIST, encoding="utf-8")
    (out / "resume.txt").write_text(RESUME, encoding="utf-8")
    (out / "profile.yaml").write_text(PROFILE, encoding="utf-8")
    for old in out.glob("state.db*"):
        old.unlink()
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    try:
        job = store.add("Initech", "Support Tools Engineer", status="queued", description=POSTING,
                        location="Boulder, CO", url="https://jobs.example.com/initech")
        folder = atsai._path(store, job).parent
        folder.mkdir(parents=True, exist_ok=True)
        atsai._path(store, job).write_text(json.dumps(
            {"posting": prepare.posting_digest(job), "by": "Demo model", "terms": TERMS}), encoding="utf-8")
        facts = atsterms.library(atsterms.profile_of(cfg))
        judged = {t["term"].lower(): SHOWN.get(t["term"].lower()) for t in TERMS}
        atsjudge._keep(store, job, {"facts": atsjudge.facts_digest(facts), "by": "Demo model", "judged": judged})
        r = ats.check(cfg, store, job.key, plans=False, ai=False)  # a check from before facts were judged
        r.pop("facts_by", None)
        r.pop("covered_n", None)
        prepare.save_ats(store, job, job, r, out / "resume.txt")
    finally:
        store.close()
    return watchlist


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, required=True, help="the demo's folder")
    print(f"Demo watchlist: {build(ap.parse_args().out)}")


if __name__ == "__main__":
    main()
