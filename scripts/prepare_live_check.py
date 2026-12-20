"""Run "Prepare several" for real on two made-up jobs, against the Claude API: one job now (the normal price), a redo
of its resume with a note, then the other job overnight (the Message Batches API, half price). Prints each packet's
cost, from the ledger, and how long it took. It spends real API credit, so it stops before a step whose quote
would take the ledger past --limit.

    python scripts/prepare_live_check.py --folder /tmp/pm-live          # set up, then run both
    python scripts/prepare_live_check.py --folder /tmp/pm-live --serve 8894   # also serve the page to look at it

Everything is made up: a watchlist, a fictional candidate (resume-kit's examples/content, copied), two postings at
Initech and Globex. The folder is kept: run it again and the jobs already ready aren't prepared again, and a batch
still out is picked up where it was (the same path as a restart). Model calls go to Claude only (llm.order: claude),
the key read from the keychain item --keychain by jobwatch and resume-kit themselves.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import threading
import time
from pathlib import Path

from jobwatch import config, credit, prepmany, prepmanyweb, resumeredo
from jobwatch.store import Store
from jobwatch.web import App, serve

CONTENT = Path.home() / "PycharmProjects" / "resume-kit" / "examples" / "content"
RESUME = (Path.home() / "PycharmProjects" / "resume-kit" / ".venv" / "bin" / "resume")
WATCHLIST = """companies: []
state: {folder}/state.db
cache: {folder}/cache
fetch_every: off
resume: {folder}/cv.md
resume_kit: {resume_kit}
llm:
  order: [claude]
scoring:
  backend: agy
  model: claude-sonnet-5-5-high
  fallback: ["claude:claude-sonnet-5-5 monthly 19"]
  keychain: {keychain}
  credit: {{daily_usd: {limit}, monthly_usd: {limit}}}
"""
CV = """Alex Rivera, Senior Security Engineer, Denver, CO (Remote)
8 years in security operations and cloud security. Detection as code with Sigma and Splunk, AWS IAM and
GuardDuty, threat modeling, Python and Go, Terraform. Led incident response for a cloud breach drill.
"""
JOBS = (
    ("Initech", "Senior Detection Engineer",
     "Initech is hiring a Senior Detection Engineer to build and tune detections across our AWS estate.\n"
     "You will: write detection as code (Sigma, Splunk SPL) with tests in CI; hunt for threats in CloudTrail and "
     "GuardDuty findings; lead incident response; mentor two engineers.\n"
     "Must have: 5+ years in detection engineering or security operations; Python; Splunk; AWS security services.\n"
     "Nice to have: Go, Terraform, threat modeling.\nPay: $165,000 to $195,000. Remote in the US."),
    ("Globex", "Cloud Security Engineer",
     "Globex needs a Cloud Security Engineer to harden our AWS accounts.\n"
     "You will: design IAM policies and SCPs; run Security Hub and KMS; review Terraform for misconfigurations; "
     "build secret scanning into GitHub Actions; take part in the on-call rotation for incidents.\n"
     "Must have: 4+ years in cloud security; AWS IAM; Terraform; Python.\n"
     "Nice to have: SAST and DAST in CI, threat modeling.\nPay: $160,000 to $190,000. Remote in the US."),
)
NOTE = "lead with the detection-as-code work"


def seed(folder: Path, keychain: str, limit: float) -> Path:
    """The watchlist, resume, resume-kit content and the two queued jobs, once."""
    path = folder / "jobwatch.yaml"
    if path.is_file():
        return path
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copytree(CONTENT, folder / "content", dirs_exist_ok=True)
    text = WATCHLIST.format(folder=folder, resume_kit=RESUME, keychain=keychain, limit=limit)
    path.write_text(text, encoding="utf-8")
    # resume-kit reads its chain from its content folder's jobwatch.yaml and asks jobwatch there about the credit
    # (score.configured_chain, _through_jobwatch), as a real setup does: the same watchlist, the same ledger
    (folder / "content" / "jobwatch.yaml").write_text(text, encoding="utf-8")
    (folder / "cv.md").write_text(CV, encoding="utf-8")
    app = App(path, background=False)
    for company, title, text in JOBS:
        app.post_add({"company": company, "title": title, "text": text, "status": "queued"})
    return path


def spent(app: App) -> float:
    return app._with_store(lambda cfg, store: store.credit_spent(credit.today_eastern())[1])


def keys(app: App) -> list[str]:
    def run(cfg, store):
        return [j.key for j, _ in store.jobs(("queued",))]
    got = app._with_store(run)
    return sorted(got, key=lambda k: 0 if "initech" in k.lower() else 1)


def item(app: App, key: str) -> dict:
    return app._with_store(lambda cfg, store: prepmany.load(store)["items"].get(key, {}))


def wait(app: App, key: str, minutes: float, every: float) -> dict:
    """Until the job is ready or failed, or `minutes` pass: its item, with a line each time its state changes."""
    end, last = time.monotonic() + minutes * 60, None
    while time.monotonic() < end:
        it = item(app, key)
        now = (it.get("state"), it.get("step"), it.get("rounds"))
        if now != last:
            print(f"  {time.strftime('%H:%M:%S')} {key}: {it.get('state')} {it.get('step') or ''} "
                  f"round {it.get('rounds', 0)} done {it.get('done')}", flush=True)
            last = now
        if it.get("state") in ("ready", "failed"):
            return it
        app.prep_runner.wake()
        time.sleep(every)
    return item(app, key)


def check_room(app: App, key: str, mode: str, limit: float) -> bool:
    q = prepmanyweb.post_quote(app, {"keys": [key], "mode": mode})
    have = spent(app)
    print(f"quote for {key} ({mode}): about ${q['usd']} (each ${q['each']} from {q['from_n']} earlier), "
          f"spent so far ${have:.4f}, caps leave ${q['left']}")
    if have + q["usd"] > limit:
        print(f"stopping: that would pass the ${limit} limit")
        return False
    return True


def run_one(app: App, key: str, mode: str, limit: float, minutes: float) -> None:
    if item(app, key).get("state") == "ready":
        print(f"{key} is ready already: {item(app, key).get('usd')}")
        return
    if not item(app, key) and not check_room(app, key, mode, limit):
        return
    before, start = spent(app), time.monotonic()
    if not item(app, key):
        prepmanyweb.post_start(app, {"keys": [key], "mode": mode})
    it = wait(app, key, minutes, 5 if mode == "live" else 20)
    print(f"{key} ({mode}): {it.get('state')} in {time.monotonic() - start:.0f} s, ledger +${spent(app) - before:.4f} "
          f"(item says ${it.get('usd', 0)}), done {it.get('done')}, later {it.get('later')}, why {it.get('why', '')}")


def redo(app: App, key: str) -> None:
    before, start = spent(app), time.monotonic()
    try:
        app.post_tailor({"key": key, "note": NOTE})
        got = app._with_store(lambda cfg, store: resumeredo.state(store, key)) or {}
        changed = {k: got.get(k) for k in ("added", "removed", "not_shown")}
        print(f"redo with a note: {time.monotonic() - start:.0f} s, ledger +${spent(app) - before:.4f}, {changed}")
    except Exception as e:  # what failed is the finding
        print(f"redo with a note failed after {time.monotonic() - start:.0f} s: {e}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--folder", type=Path, required=True)
    p.add_argument("--keychain", default="anthropic", help="the keychain item with the Anthropic API key")
    p.add_argument("--limit", type=float, default=0.5, help="dollars the ledger may reach (also the credit caps)")
    p.add_argument("--minutes", type=float, default=40, help="the longest wait for the overnight job")
    p.add_argument("--serve", type=int, metavar="PORT", help="serve the page too, to look at it")
    p.add_argument("--only", choices=("live", "redo", "batch"), action="append")
    args = p.parse_args()
    folder = args.folder.resolve()
    path = seed(folder, args.keychain, args.limit)
    os.environ["RESUME_KIT_CONTENT"] = str(folder / "content")
    os.environ.pop("RESUME_KIT_BACKEND", None)  # the chain is the watchlist's, as resume-kit reads it there
    os.environ["RESUME_KIT_JOBWATCH"] = str(Path(sys.executable).parent / "jobwatch")  # this checkout's jobwatch
    if args.serve:
        server = serve(path, port=args.serve, open_browser=False, background=False)
        app = server.app
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"page: http://127.0.0.1:{args.serve}/#queue")
    else:
        app = App(path, background=False)
    app.prep_runner.start()
    cfg = config.load(path)
    print(f"folder {folder}, ledger {Store(cfg.state).credit_spent(credit.today_eastern())[1]:.4f} so far")
    live, night = keys(app)
    steps = args.only or ["live", "redo", "batch"]
    if "live" in steps:
        run_one(app, live, "live", args.limit, 20)
    if "redo" in steps:
        redo(app, live)
    if "batch" in steps:
        run_one(app, night, "batch", args.limit, args.minutes)
    print(f"ledger total ${spent(app):.4f}")
    app.prep_runner.stop()


if __name__ == "__main__":
    main()
