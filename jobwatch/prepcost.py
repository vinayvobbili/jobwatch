"""What each overnight (Message Batches) Prepare spent, round by round: the model, the tokens and the dollars of
every request, read from the call books (callbook.py) and the batches kept beside the store (prepmany.py).

Counts only, so a report can be pasted anywhere: no prompt, answer, company or title leaves this module. A request is
named by the step "How this was made" gave the answer with those very token counts (callrec.py), else "other", and
`prompt` numbers the distinct instructions, so the same instructions asked in several rounds show.
"""

from __future__ import annotations

import hashlib
import json

from . import callbook, callrec, cover, prepbatch, prepmany
from .store import Store

TOKENS = ("input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens")


def _read(path) -> dict:
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _labels(store: Store, key: str) -> dict[tuple, str]:
    """{token counts: what the call was} from the job's "How this was made"."""
    out = {}
    for step in callrec.load(cover.folder_of(store, key)).values():
        for row in (step.get("rows") or []) if isinstance(step, dict) else []:
            if isinstance(row, dict) and isinstance(row.get("usage"), dict):
                out[tuple(int(row["usage"].get(k) or 0) for k in TOKENS)] = str(row.get("what") or "other")
    return out


def _chars(value) -> int:
    return len(value) if isinstance(value, str) else len(json.dumps(value, ensure_ascii=False))


def _again(asked: str, earlier: list) -> dict:
    """How a request relates to the last one of the job with the same instructions: `like`, its round (0: none), and
    `same`, how much of the two is alike: "order" (the same characters in another order: something unstable built the
    request), else the share of characters they start with in common."""
    if not earlier:
        return {"like": 0, "same": ""}
    n, before = earlier[-1]
    if sorted(asked) == sorted(before):
        return {"like": n, "same": "order"}
    start = next((i for i, (a, b) in enumerate(zip(asked, before, strict=False)) if a != b),
                 min(len(asked), len(before)))
    return {"like": n, "same": f"{start / max(len(asked), 1):.0%}"}


def jobs(store: Store) -> list[dict]:
    """[{job: 1.., state, rounds, minutes, calls: [{round, step, prompt, model, effort, max_tokens, cached,
    system_chars, message_chars, input_tokens, output_tokens, cache_write_tokens, cache_read_tokens, usd}]}] for every
    job that went through the batch. `cached`: the request asked for a prompt-cache write."""
    data = prepmany.load(store)
    out = []
    texts: dict[tuple, list] = {}  # (job, instructions) -> [(round, the request's messages)]
    for key, item in data["items"].items():
        sent = [b for b in data["batches"] if any(o[0] == key for o in b.get("owners", {}).values())]
        if not sent:
            continue
        book, labels, prompts, calls = prepmany.book(store, key), _labels(store, key), {}, []
        for n, batch in enumerate(sent, 1):
            for owner, fp in batch["owners"].values():
                if owner != key:
                    continue
                params = _read(book / callbook.ASKS / f"{fp}.json").get("params") or {}
                got = _read(book / callbook.ANSWERS / f"{fp}.json")
                used = {k: int((got.get("usage") or {}).get(k) or 0) for k in TOKENS}
                system = params.get("system") or ""
                seen = hashlib.sha256(json.dumps(system, sort_keys=True).encode()).hexdigest()
                model = got.get("model") or params.get("model") or ""
                asked = "".join(str(m.get("content") or "") for m in params.get("messages") or [])
                earlier = texts.setdefault((key, seen), [])
                again = _again(asked, earlier)
                earlier.append((n, asked))
                calls.append({**again,
                              "cut": used["output_tokens"] >= int(params.get("max_tokens") or 0) > 0,
                              "round": n, "step": labels.get(tuple(used.values()), "other"),
                              "prompt": prompts.setdefault(seen, len(prompts) + 1), "model": model,
                              "effort": (params.get("output_config") or {}).get("effort") or "default",
                              "max_tokens": int(params.get("max_tokens") or 0),
                              "cached": "cache_control" in params, "system_chars": _chars(system),
                              "message_chars": _chars(params.get("messages") or []), **used,
                              "usd": prepbatch.price(model, used)})
        out.append({"job": len(out) + 1, "state": item.get("state", ""), "rounds": len(sent),
                    "minutes": _minutes(item), "calls": calls})
    return out


def _minutes(item: dict) -> int | None:
    from datetime import datetime
    try:
        span = datetime.fromisoformat(item["finished"]) - datetime.fromisoformat(item["added"])
    except (KeyError, ValueError):
        return None
    return round(span.total_seconds() / 60)


HEAD = ("round", "step", "prompt", "model", "effort", "max_tok", "cache", "sys_chr", "msg_chr", "input", "output",
        "c_write", "c_read", "usd", "cut", "like", "same")


def _row(c: dict) -> list:
    return [c["round"], c["step"], c["prompt"], c["model"], c["effort"], c["max_tokens"],
            "yes" if c["cached"] else "no", c["system_chars"], c["message_chars"], *(c[k] for k in TOKENS),
            f"{c['usd']:.4f}", "CUT" if c["cut"] else "", c["like"] or "", c["same"]]


def report(found: list[dict]) -> str:
    if not found:
        return "No job has been through the batch service."
    out = []
    for job in found:
        calls = job["calls"]
        took = f", {job['minutes']} min" if job["minutes"] is not None else ""
        out.append(f"Job {job['job']} ({job['state']}): {job['rounds']} rounds, {len(calls)} requests{took}, "
                   f"${sum(c['usd'] for c in calls):.3f}")
        rows = [list(HEAD), *(_row(c) for c in calls),
                ["all", "", "", "", "", "", "", "", "", *(sum(c[k] for c in calls) for k in TOKENS),
                 f"{sum(c['usd'] for c in calls):.4f}", "", "", ""]]
        wide = [max(len(str(r[i])) for r in rows) for i in range(len(HEAD))]
        out += ["  ".join(str(v).ljust(w) for v, w in zip(r, wide, strict=True)).rstrip() for r in rows] + [""]
    return "\n".join(out).rstrip()
