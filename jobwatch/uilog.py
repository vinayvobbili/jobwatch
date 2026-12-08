"""What `jobwatch ui` writes to its log (stderr: ~/Library/Logs/jobwatch-ui.log under launchd), and `jobwatch doctor`
reads back: every line starts with a local time, and each draft the extension asks for (POST /ext/draft, /ext/reply,
/ext/cover) leaves one line:

    2026-12-02T09:15:03 jobwatch ui: ext /ext/draft backend=local ms=27500 outcome=ok
    2026-12-02T09:15:40 jobwatch ui: ext /ext/reply backend=local ms=120004 outcome=client-gone
    2026-12-02T09:16:02 jobwatch ui: ext /ext/cover backend=claude:m ms=800 outcome=error error=ConnectionError msg=...

The log is plain text and stays that way: a line says the endpoint, the backend, the time it took, and for a failure
the class of the error and a message only when it is the model's or its server's (never one that names a company or
a job), and never a question, an answer, a thread, a letter or a posting.
"""

from __future__ import annotations

import re
import sys
import time
from datetime import datetime

ENDPOINTS = ("/ext/draft", "/ext/reply", "/ext/cover")  # the calls that wait on a model
CLIENT_GONE = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)  # the caller gave up before the answer
OUTCOMES = ("ok", "error", "client-gone")
MAX_MESSAGE = 160

_EXT = re.compile(r"jobwatch ui: ext (?P<endpoint>/ext/\w+) backend=(?P<backend>\S*) ms=(?P<ms>\d+) "
                  r"outcome=(?P<outcome>[\w-]+)(?: error=(?P<error>\w+))?(?: msg=(?P<msg>.*))?$")
# error messages that name nobody: what the model's server or its setup says, and a failed call's own words
_PLAIN = re.compile(r"(no local model server|No model server is running|the local model server said|"
                    r"chat with Claude needs|set ANTHROPIC_API_KEY)")
_WRAPPED = re.compile(r"The model couldn't answer: (\w+): (.*?)\.?$", re.DOTALL)
_NO_DRAFT = re.compile(r"No draft: (\w*(?:Error|Exception|Timeout)\w*): (.*)$", re.DOTALL)


def stamp(now: datetime | None = None) -> str:
    """A local time to the second, as 2026-12-02T09:15:03."""
    return (now or datetime.now()).strftime("%Y-%m-%dT%H:%M:%S")


def say(text: str, now: datetime | None = None):
    """One line of the UI log, starting with the time."""
    print(f"{stamp(now)} {text}", file=sys.stderr, flush=True)


def _one_line(text: str) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= MAX_MESSAGE else text[:MAX_MESSAGE - 1] + "…"


def failure(e: BaseException) -> tuple[str, str]:
    """(class, message) of what a draft call raised, for the log. The draft wraps the model's failures as a
    ValueError("The model couldn't answer: ConnectionError: ..."): the inner class and message. An error of jobwatch's
    own (ValueError, KeyError, ApiError: its messages can name a company or a job) is its class alone, unless its
    words are the model server's."""
    text = str(e.args[0]) if isinstance(e, KeyError) and e.args else str(e)
    if m := _WRAPPED.match(text):
        return m.group(1), _one_line(m.group(2))
    if _PLAIN.search(text):
        return ("ChatUnavailable" if isinstance(e, ValueError) else type(e).__name__), _one_line(text.rstrip("."))
    if type(e).__name__ in ("ValueError", "KeyError", "ApiError", "ConfigError", "SourceError"):
        return type(e).__name__, ""
    return type(e).__name__, _one_line(text)


def ext_line(endpoint: str, backend: str, ms: int, outcome: str, error: str = "", msg: str = "") -> str:
    """The text of one draft request's line (without its time)."""
    return (f"jobwatch ui: ext {endpoint} backend={backend} ms={ms} outcome={outcome}"
            + (f" error={error}" if error else "") + (f" msg={_one_line(msg)}" if msg else ""))


def parse_ext(text: str) -> dict | None:
    """{endpoint, backend, ms, outcome, error, msg} from a line's text (its time already taken off), or None when
    it isn't a draft request's line."""
    m = _EXT.search(text.strip())
    if not m:
        return None
    return {"endpoint": m["endpoint"], "backend": m["backend"], "ms": int(m["ms"]), "outcome": m["outcome"],
            "error": m["error"] or "", "msg": m["msg"] or ""}


def backend_for(endpoint: str, cfg) -> str:
    """Who writes the call's draft: `local`, `claude:MODEL`, or `order` (llm.order decides). The answer to a form
    question is the chat's; a reply and a cover letter are the shared local model's unless reply.backend is chat
    (see writer.complete)."""
    if cfg.llm.order:
        return "order"
    c = cfg.chat
    chat_writes = endpoint == "/ext/draft" or cfg.reply.backend == "chat"
    return f"claude:{c.model}" if chat_writes and c.backend == "claude" else "local"


class Call:
    """One draft request, timed from its start: how it ended, and the line it leaves."""

    def __init__(self, endpoint: str):
        self.endpoint, self.started = endpoint, time.monotonic()
        self.outcome, self.error, self.msg = "ok", "", ""

    def seconds(self) -> float:
        return time.monotonic() - self.started

    def failed(self, e: BaseException):
        self.outcome = "error"
        self.error, self.msg = failure(e)

    def answered(self, data: dict):
        """A reply or a cover letter that couldn't be drafted is still a 200 with the why in `warnings`: an error
        here. Only the "No draft: ..." warnings are quoted (they come from the model or its server)."""
        if self.endpoint == "/ext/draft" or data.get("drafted") or data.get("waiting"):
            return
        self.outcome, self.error, self.msg = "error", "NoDraft", ""
        why = next((w for w in data.get("warnings") or [] if isinstance(w, str) and w.startswith("No draft: ")), "")
        if m := _NO_DRAFT.match(why):  # "No draft: ConnectionError: boom.": the model's own failure
            self.error, self.msg = m.group(1), _one_line(m.group(2).rstrip("."))
        elif _PLAIN.search(why):  # "No draft: no local model server at ..."
            self.error, self.msg = "ChatUnavailable", _one_line(why.removeprefix("No draft: ").rstrip("."))

    def finish(self, backend: str, gone: bool):
        if gone and self.outcome == "ok":
            self.outcome = "client-gone"
        say(ext_line(self.endpoint, backend, round(self.seconds() * 1000), self.outcome, self.error, self.msg))
