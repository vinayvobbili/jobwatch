"""The Prepare dialog's "How this was made": each model step of the job's Prepare (callrec.py's rows), with the model
that answered, the route, the effort sent, the tokens and the cost by the ledger's prices (scorestats), a total, and
how much of the Claude credit's cap is left (credit.status). Files and arithmetic only: no model is asked.
"""

from __future__ import annotations

from . import callrec, credit, resumescore
from .config import Config
from .scorestats import COVERED, PRICES, cost_usd
from .store import Store

ROUTES = {"claude": "Claude API", "agy": "agy", "local": "this computer"}
EFFORTS = ("low", "medium", "high", "max")
API_DEFAULT = callrec.API_DEFAULT


def _effort(row: dict) -> str:
    said = str(row.get("effort") or "")
    if row["route"] == "claude":
        return API_DEFAULT if said in ("", "default") else said
    if row["route"] == "agy":
        tail = row.get("model", "").rsplit("-", 1)[-1]
        return said or (f"{tail} (in the model id)" if tail in EFFORTS else "the model's own")
    return "none"


def _call(row: dict) -> dict:
    out = {"what": row["what"], "route": ROUTES.get(row["route"], row["route"]), "model": row.get("model") or
           ("the local model" if row["route"] == "local" else ""), "effort": _effort(row), "usd": 0.0}
    if row.get("failed"):
        return {**out, "failed": row["failed"], "cost": "nothing (no answer)"}
    if row.get("cached"):
        return {**out, "cached": True, "cost": "no new cost: kept from an earlier run"}
    if row["route"] != "claude":
        return {**out, "cost": COVERED.get(row["route"], "")}
    used = row.get("usage") or {}
    tokens = {k: int(used.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_write_tokens",
                                                 "cache_read_tokens")}
    out["tokens"] = {"in": tokens["input_tokens"] + tokens["cache_write_tokens"] + tokens["cache_read_tokens"],
                     "out": tokens["output_tokens"]}
    batch = bool(row.get("batch"))  # answered by the Message Batches API overnight: half price (callbook.py)
    usd = cost_usd({"model": out["model"], **tokens, "batch": batch}) if used else None
    if usd is None:
        return {**out, "cost": "not known (no token count)" if not used else f"not known (no list price for "
                f"{out['model']})"}
    return {**out, "usd": usd, "batch": batch,
            "cost": f"${usd:.3f}" + (" (half price, overnight batch)" if batch else "")}


def _score(pkg) -> dict | None:
    st = resumescore.state(pkg)
    got = st.get("score") or st.get("older_score")
    if st.get("running"):
        return {"what": "Resume score", "route": "shortlist-ai", "model": "", "effort": "", "usd": 0.0,
                "cost": "running in the background; its Claude cost goes in the spend ledger"}
    if not got:
        return None
    return {"what": "Resume score", "route": "shortlist-ai", "model": resumescore.who(got["by"]) if got.get("by")
            else "", "effort": "", "usd": 0.0, "cost": "in the spend ledger with the fit scores (Settings > Spend)"}


def summary(cfg: Config, store: Store, key: str) -> dict:
    """{steps: [{step, label, at, calls: [{what, route, model, effort, tokens, cost, usd, cached, failed}], usd}],
    usd (the Prepare's Claude cost), credit: [{entry, model, left, cap, until}] (each credit step of
    scoring.fallback)}. Steps with nothing kept are left out."""
    job, _ = store.find(key)
    from .cover import folder_of
    kept = callrec.load(folder_of(store, job.key))
    steps = []
    for step, label in callrec.STEPS.items():
        if not isinstance(got := kept.get(step), dict):
            continue
        calls = [_call(r) for r in got.get("rows") or [] if isinstance(r, dict) and r.get("route")]
        steps.append({"step": step, "label": label, "at": got.get("at", ""), "calls": calls,
                      "usd": round(sum(c["usd"] for c in calls), 4)})
    if score := _score(store.package(job.key)):
        steps.append({"step": "score", "label": "Resume score", "at": "", "calls": [score], "usd": 0.0})
    left = [{"entry": c["entry"], "model": c["model"], "until": c["until"], "cap": c["total_cap"],
             "left": round(max(0.0, c["total_cap"] - c["spent_total"]), 2), "skipped": c["skipped"]}
            for c in credit.status(cfg, store) if c.get("total_cap")]
    return {"steps": steps, "usd": round(sum(s["usd"] for s in steps), 4), "credit": left}


def price_note(backend: str, model: str) -> str:
    """A choice's price in plain words, from the ledger's table."""
    if backend in COVERED:
        return COVERED[backend]
    if (price := PRICES.get(model)) is None:
        return "no list price: its spend can't be capped"
    return f"${price[0]:g} in / ${price[1]:g} out per million tokens"
