"""The page's part of officeboards.py: when a company is counted as having an office near you in Settings or the
Filters dialog, its board is looked for behind the page, and each result is sent to the open pages as it comes
(an "office-boards" event)."""

from __future__ import annotations

import threading
from dataclasses import asdict

from . import officeboards, uilog
from .dupes import company_key


def newly_counted(before: list[str], after: list[str]) -> list[str]:
    had = {company_key(str(n)) for n in before}
    return [str(n) for n in after if company_key(str(n)) not in had]


class OfficeBoards:
    """One lookup thread; companies counted while it runs are taken up when it ends its batch."""

    def __init__(self, app, run=None):
        self.app, self._run_fn = app, run  # None: officeboards.run
        self._lock = threading.Lock()
        self._waiting: list[str] = []
        self._thread: threading.Thread | None = None

    def look(self, names: list[str]) -> list[str]:
        """Start looking for these companies' boards; returns the ones that need looking for."""
        todo = officeboards.unwatched(self.app._cfg(), names)
        if not todo:
            return []
        with self._lock:
            self._waiting += [n for n in todo if n not in self._waiting]
            if not self._thread:
                self._thread = threading.Thread(target=self._run, name="jobwatch-office-boards", daemon=True)
                self._thread.start()
        return todo

    def wait(self, timeout: float | None = None):
        if t := self._thread:
            t.join(timeout)

    def _say(self, phase: str, **data):
        self.app.events.publish("office-boards", {"phase": phase, **data})

    def _found(self, r: officeboards.Result):
        uilog.say(f"jobwatch: {officeboards.line(r)}")
        self._say("result", **asdict(r), line=officeboards.line(r))

    def _look_for(self, names: list[str]):
        run = self._run_fn or officeboards.run
        self.app._with_store(lambda cfg, store: run(cfg, store, names, again=True, progress=self._found))

    def _run(self):
        while True:
            with self._lock:
                names, self._waiting = self._waiting, []
                if not names:
                    self._thread = None
                    return
            self._say("start", names=names)
            error = ""
            try:
                self._look_for(names)
            except Exception as e:  # never take the page down
                error = f"Looking for their boards stopped: {type(e).__name__}: {e}"
                uilog.say(f"jobwatch: {error}")
            self._say("end", names=names, error=error)
