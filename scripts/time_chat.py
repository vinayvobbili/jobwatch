#!/usr/bin/env python3
"""Where a chat answer's time goes: how big the prompt is, section by section, and with --send how long the local
model server takes to get to the question (its line, and loading the model), to read the prompt and to write.

    scripts/time_chat.py                    # the prompt's size on a made-up watchlist as full as the chat reads
    scripts/time_chat.py --copy [-c WATCHLIST]   # sizes for your own watchlist, over a copy of its store
    scripts/time_chat.py --send             # and time one answer from the local model server (LOCAL_LLM_URL)
    scripts/time_chat.py --send --question "Which jobs should I queue?" --queued 5

By default it builds a throwaway watchlist of made-up companies, jobs and a made-up resume. --copy only counts: no
text of yours is printed or sent anywhere. With --send a one-word request goes first, so what the real one waits for
(other programs' requests, loading the model) is counted apart
from reading its prompt. The reply is counted, not printed. The server is shared: its state is printed before.
"""

from __future__ import annotations

import argparse
import json
import re
import tempfile
import time
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from jobwatch import chat, config, timing
from jobwatch.models import Job
from jobwatch.score import resume_id
from jobwatch.store import Store

CHARS_PER_TOKEN = 4  # a rough size before the server counts
WATCHLIST = """\
companies:
  - {source: greenhouse, board: acme, name: Acme}
filters:
  titles: ["engineer"]
resume: resume.txt
scoring:
  backend: local
  auto: false
"""
GAPS = ["No production Kubernetes experience shown on the resume", "Nothing about on-call for a paged service",
        "Fine-tuning of language models is not mentioned", "Asks for people management; none is listed"]
BULLET = "- Built and ran a made-up service in Python that cut a made-up team's weekly toil by a third.\n"
SECTIONS = (("## Today's", "today's jobs"), ("## The user's queue", "queue"), ("## The user's applications",
            "applications"), ("## The company", "the company's jobs"), ("## Skills", "skill gaps"))
# What the page suggests asking, one of each kind: a prompt's size depends on the question for the local model.
ASKED = ("Which 3 jobs should I apply to first, and why?", "What follow-ups are due this week?",
         "Where do my applications stand?", "Which gaps come up most across these jobs?")


def seed(folder: Path, today: int = 60, queued: int = 20, applied: int = 80) -> Path:
    """A made-up watchlist in `folder` with that many new, queued and applied jobs, each scored."""
    (folder / "resume.txt").write_text("Alex Example\nSoftware engineer\n\n" + BULLET * 60)
    path = folder / "jobwatch.yaml"
    path.write_text(WATCHLIST + f"state: {folder / 'state.db'}\n")
    cfg = config.load(path)
    jobs = [Job(source="greenhouse", company="acme", id=str(i), title=f"Senior Software Engineer, Platform {i}",
                url=f"https://jobs.example.com/acme/{i}", company_name="Acme", locations=["Remote - United States"],
                salary_min=180000, salary_max=220000, currency="USD", description="Build made-up things in Python.")
            for i in range(today + queued + applied)]
    store = Store(cfg.state)
    store.sync("greenhouse", "acme", jobs)
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    for i, job in enumerate(jobs):
        store.save_score(job.key, rid, {"score": 90 - i % 40, "must_haves_met": 3, "must_haves_total": 6,
                                        "gaps": GAPS, "summary": "A made-up fit.", "flags": []})
    on = (date.today() - timedelta(days=10)).isoformat()
    if queued:
        store.set_status([j.key for j in jobs[today:today + queued]], "queued", "a made-up note on this one")
    if applied:
        store.set_status([j.key for j in jobs[today + queued:]], "applied", "a made-up note on this one", on=on)
    store.close()
    return path


def sections(system: str) -> list[tuple[str, int]]:
    """The prompt's parts with their sizes in characters, under fixed names (never a heading's own words: with
    --copy the text is yours). The resume is last, whatever headings it has."""
    data, mark, resume = system.partition("\n## The user's resume")
    parts = re.split(r"(?m)^(?=## )", data)
    named = [("instructions", len(parts[0]))]
    for part in parts[1:]:
        name = next((label for start, label in SECTIONS if part.startswith(start)), "another section")
        named.append((name, len(part)))
    return named + ([("resume", len(mark) + len(resume))] if mark else [])


def prompt(cfg: config.Config, question: str) -> tuple[str, list[dict], int]:
    """What the page's chat would send the model for this question: the system prompt, the conversation and the
    longest reply. Nothing is sent: the model is stood in for."""
    sent = {}

    def keep(backend, system, messages, model="", max_tokens=0, say=""):
        sent.update(system=system, messages=messages, max_tokens=max_tokens)
        return iter(())
    store = Store(cfg.state)
    real = chat.check, chat.reply
    chat.check, chat.reply = lambda *a: None, keep
    try:
        chat.start(cfg, store, [{"role": "user", "content": question}])
    finally:
        chat.check, chat.reply = real
        store.close()
    return sent["system"], sent["messages"], sent["max_tokens"]


def server_state() -> dict:
    """local-llm's /status, or {} for a server without one."""
    parts = chat.urllib.parse.urlsplit(chat.local_url())
    conn = chat.http.client.HTTPConnection(parts.hostname, parts.port, timeout=3)
    try:
        conn.request("GET", "/status")
        resp = conn.getresponse()
        return json.loads(resp.read()) if resp.status == 200 else {}
    except (OSError, ValueError, chat.http.client.HTTPException):
        return {}
    finally:
        conn.close()


def timed(pieces, clock=time.monotonic) -> dict:
    """A reply's seconds to its first words and to its end, its length and what the model reports."""
    began, first, chars, stats = clock(), None, 0, {}
    for piece in pieces:
        if isinstance(piece, dict):
            stats.update({k: v for k, v in piece.items() if k != "status"})
            continue
        first = clock() - began if first is None else first
        chars += len(piece)
    return {"first_seconds": round(first or 0, 1), "seconds": round(clock() - began, 1), "chars": chars, **stats}


def rates(r: dict) -> str:
    writing = r["seconds"] - r["first_seconds"]
    read = f", reading {r['input_tokens'] / r['first_seconds']:.0f} tokens/s" \
        if r.get("input_tokens") and r["first_seconds"] else ""
    speed = r.get("tokens_per_sec") or (r["output_tokens"] / writing if r.get("output_tokens") and writing > 0 else 0)
    wrote = f", writing {speed:.1f} tokens/s" if speed else ""  # the model's own figure counts its thinking time
    return (f"first words after {r['first_seconds']} s, done after {r['seconds']} s; {r.get('input_tokens', 0):,} "
            f"tokens in, {r.get('output_tokens', 0):,} out{read}{wrote}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", type=int, default=60, help="new matching jobs (default 60)")
    ap.add_argument("--queued", type=int, default=20, help="queued jobs (default 20)")
    ap.add_argument("--applied", type=int, default=80, help="applications (default 80)")
    ap.add_argument("--question", help="one question (default: one of each kind the page suggests)")
    ap.add_argument("--copy", action="store_true", help="your watchlist, over a copy of its store: sizes only")
    ap.add_argument("-c", "--config", help="the watchlist for --copy (default: the usual one)")
    ap.add_argument("--backend", choices=config.CHAT_BACKENDS, help="size the prompt as that chat backend gets it")
    ap.add_argument("--send", action="store_true", help="time an answer from the local model server (the made-up "
                    "watchlist only). The server answers one request at a time: not while someone is waiting on it")
    args = ap.parse_args(argv)
    if args.send and args.copy:
        ap.error("--send is for the made-up watchlist")
    with tempfile.TemporaryDirectory() as tmp:
        if args.copy:
            cfg = config.load(config.locate(args.config))
            cfg = replace(cfg, state=timing.copy_store(cfg.state, Path(tmp) / "state.db"))
        else:
            cfg = config.load(seed(Path(tmp), args.today, args.queued, args.applied))
        if args.backend:
            cfg = replace(cfg, chat=replace(cfg.chat, backend=args.backend))
        for question in [args.question] if args.question else ASKED:
            system, messages, most = prompt(cfg, question)
            print(f"\n{question}  ({cfg.chat.backend}, reply at most {most:,} tokens)")
            for name, size in sections(system):
                print(f"{size:>7,} chars  {name}")
            print(f"{len(system):>7,} chars  in all, about {len(system) // CHARS_PER_TOKEN:,} tokens")
    if not args.send:
        return 0
    state = server_state()
    print("server before: " + (", ".join(f"{k} {state[k]}" for k in ("loaded", "busy", "waiting", "pressure")
                                         if k in state) or "no /status"))
    chat.check("local")
    wait = timed(chat.reply("local", "", [{"role": "user", "content": "Say OK."}], max_tokens=2))
    print(f"a one-word request (the line, and loading the model if needed): {wait['seconds']} s")
    answer = timed(chat.reply("local", system, messages, max_tokens=most))
    print("the question: " + rates(answer))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
