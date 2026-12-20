"""Send one tiny request through the Message Batches API the way Prepare's overnight rounds do (prepbatch.py:
chat.claude_params' request, submitted, waited on, collected), and say what came back and what it cost. A check of
the live contract after a change to prepbatch.py or chat.claude_params; it costs a fraction of a cent.

    python scripts/batch_probe.py [-c WATCHLIST] [--model claude-haiku-5-5] [--wait 30]

The key is the one jobwatch uses (Settings > AI). The answer's cost goes in the credit ledger at half price, as a
night's batch does. The prompt is made up; nothing of the person's is sent.
"""

from __future__ import annotations

import argparse
import time

from jobwatch import chat, config, prepbatch
from jobwatch.store import Store

POLL = 10  # seconds between looks at the batch


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-c", "--config")
    p.add_argument("--model", default="claude-haiku-5-5")
    p.add_argument("--wait", type=int, default=30, help="minutes to wait for the batch to end")
    args = p.parse_args()
    cfg = config.load(config.locate(args.config))
    params = chat.claude_params("Answer with one word.", [{"role": "user", "content": "Say ready."}], args.model, 20)
    print(f"about ${prepbatch.estimate(params):.4f} at most (the reply's room counted in full)")
    batch = prepbatch.submit(cfg, {"probe-1": params})
    print(f"sent {batch}")
    start = time.monotonic()
    while not prepbatch.ended(cfg, batch):
        if time.monotonic() - start > args.wait * 60:
            print(f"not ended after {args.wait} minutes; it is still on the batch service: {batch}")
            return
        time.sleep(POLL)
    print(f"ended after {int(time.monotonic() - start)} s")
    store = Store(cfg.state)
    try:
        got = prepbatch.collect(cfg, store, batch)
    finally:
        store.close()
    for cid, r in got.items():
        if r["ok"]:
            usd = prepbatch.spent(r["usage"], r["model"])
            print(f"{cid}: {r['text']!r} from {r['model']}, {r['usage']}, ${usd:.5f}")
        else:
            print(f"{cid}: failed: {r['why']}")


if __name__ == "__main__":
    main()
