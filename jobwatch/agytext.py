"""One text answer from agy (Google's Antigravity CLI) with nothing of yours in reach: what a draft's second writer
uses (followup.py, outreach.py, behind `reply.followup_agy`).

It is called the way the fit scorer calls it (`agy -p ... --sandbox`, in an empty temporary directory, nothing on
its input), and locked down further for this one session, because agy's own settings may allow commands without
asking and its plugins may reach accounts: every tool is denied (commands, files, links, MCP servers; a deny rule
wins over any allow), and `--settings` changes nothing that is saved. So the model can read the text it is given and
answer, and that is all. scripts/agy_isolation.py checks that against the agy installed here.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

from pydantic import BaseModel

from . import modeljson
from .ai import find_agy
from .modeljson import Text

TIMEOUT = 90  # seconds for the whole call; agy itself is told a little less
# Every kind of tool agy's permission rules name, each denied whatever the target.
ACTIONS = ("command", "unsandboxed", "read_file", "write_file", "read_url", "execute_url", "mcp")
SETTINGS = {"permissions": {"allow": [], "deny": [f"{a}(*)" for a in ACTIONS]}, "enableTerminalSandbox": True}
# Never handed on: a key jobwatch loaded for Claude's turn is no business of agy's.
KEEP_BACK = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
_QUOTA = re.compile(r"quota|rate.?limit|resource_exhausted|usage limit", re.I)


class _Envelope(BaseModel):
    """What `agy` prints: its status, and the model's response (or its error)."""
    status: Text = ""
    response: Text = ""
    error: Text = ""


class AgyFailed(RuntimeError):
    """agy gave no answer: not installed, a timeout, an error, its quota. The next writer takes over."""


def command(exe: str, prompt: str, model: str, timeout: float, settings: dict | None = SETTINGS) -> list[str]:
    """agy's command line for one answer. `settings`: this session's lock-down (None only for the isolation
    check's comparison run)."""
    lock = ["--settings", json.dumps(settings)] if settings else []
    return [exe, "-p", prompt, "--output-format", "json", "--model", model, "--sandbox", "--disable-slash-commands",
            *lock, "--print-timeout", f"{max(int(timeout) - 10, 10)}s"]


def complete(prompt: str, model: str, timeout: float = TIMEOUT, settings: dict | None = SETTINGS) -> str:
    """agy's answer to `prompt`, which is all it is given. AgyFailed for anything but an answer."""
    if not (exe := find_agy()):
        raise AgyFailed("agy (Antigravity CLI) isn't installed")
    env = {k: v for k, v in os.environ.items() if k not in KEEP_BACK}
    with tempfile.TemporaryDirectory(prefix="agy-draft-") as empty:
        try:
            done = subprocess.run(command(exe, prompt, model, timeout, settings), cwd=empty, env=env,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise AgyFailed(f"agy didn't answer within {timeout:g}s") from None
        except OSError as e:
            raise AgyFailed(f"agy couldn't start ({type(e).__name__})") from None
    out = (done.stdout or "").strip()
    reply = modeljson.read(out, _Envelope, whole=True)
    if done.returncode != 0 or reply is None or reply.status != "SUCCESS":
        said = (reply.response or reply.error) if reply else ""
        detail = " ".join(str(said or done.stderr or out or "no output").replace(prompt, "(the prompt)").split())[:200]
        kind = "agy's quota or rate limit" if _QUOTA.search(detail) else "agy failed"
        raise AgyFailed(f"{kind} (exit {done.returncode}): {detail}")
    if not (text := reply.response.strip()):
        raise AgyFailed("agy answered with nothing")
    return text
