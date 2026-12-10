"""The extension's list imports, run on a thread of their own (see joblist.py). A long list takes many minutes (each
new job is looked for on its company's board), more than a browser waits for one answer, so POST /ext/import-list
starts a run and GET /ext/import-status says how far it is, and at the end what it did.

One run takes in records at a time: two at once could each add the job they share. A list whose jobs are all in a run
that hasn't finished (the button pressed again) joins that run instead of starting another. Runs live as long as the
server does."""

from __future__ import annotations

import secrets
import threading
from collections.abc import Callable

KEPT = 20  # finished runs whose answer is still there to ask for
LOST = ("jobwatch restarted while reading the list, so it may not have finished. Read the list again: jobs it already "
        "has are skipped.")


def _keys(recs) -> frozenset:
    return frozenset((r.source, r.kind, r.id or f"{r.company}|{r.title}".lower()) for r in recs)


class Run:
    def __init__(self, keys: frozenset):
        self.id = secrets.token_urlsafe(9)
        self.keys = keys
        self.state = "running"  # running, done, error
        self.stage, self.done, self.total = "waiting", 0, 0  # stage: waiting, boards (companies), jobs
        self.result: dict | None = None
        self.error = ""
        self.exception: Exception | None = None
        self.finished = threading.Event()

    def progress(self, stage: str, done: int, total: int):
        self.stage, self.done, self.total = stage, done, total

    def to_dict(self) -> dict:
        out = {"run": self.id, "state": self.state, "stage": self.stage, "done": self.done, "total": self.total}
        if self.state == "done":
            out["result"] = self.result
        if self.state == "error":
            out["error"] = self.error
        return out


class Runs:
    def __init__(self):
        self._lock = threading.Lock()
        self._one = threading.Lock()  # held by the run that is taking its records in
        self._runs: dict[str, Run] = {}

    def start(self, recs, work: Callable[[Run], dict], failed: Callable[[Exception], str]) \
            -> tuple[Run, threading.Thread | None]:
        """The run for these records, and its thread when this call started it. `work` gives the run's result;
        `failed` turns what it raised into the words to show."""
        keys = _keys(recs)
        with self._lock:
            for run in self._runs.values():
                if run.state == "running" and keys and keys <= run.keys:
                    return run, None
            run = Run(keys)
            self._runs[run.id] = run
            for old in [i for i, r in self._runs.items() if r.state != "running"][:-KEPT]:
                del self._runs[old]

        def go():
            try:
                with self._one:
                    run.result = work(run)
                run.state = "done"
            except Exception as e:  # said to whoever asks: a thread's own traceback would reach nobody
                run.exception, run.error = e, failed(e)
                run.state = "error"
            finally:
                run.finished.set()
        thread = threading.Thread(target=go, name="jobwatch-list-import", daemon=True)
        thread.start()
        return run, thread

    def status(self, run_id: str) -> dict:
        with self._lock:
            run = self._runs.get(run_id)
        return run.to_dict() if run else {"run": run_id, "state": "error", "error": LOST}
