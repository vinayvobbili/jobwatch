"""What keeps demo mode on its own folder: the model is a fixed answer, nothing leaves the page, nothing real is opened.

`apply(folder, port)` is called once, in the demo process only (session.serve), before the page starts. It

- answers every chat and every request of the call order (llmorder) with the fixed text in chat-reply.md, streamed a
  word at a time as a model would, so no model is called (the local one included);
- refuses every connection except to the page's own port, and every program but this Python (devmode.offline), so a
  path that has no fixed answer fails with a plain message instead of reaching a model, a board or an account;
- sets store.PROD_STATE_ENV to the folder of the real store (the page that started the demo says which), so no Store
  in this process opens a file there whatever a watchlist says (it also makes copymark.reason() say nothing may be
  shown: no notification, no Reminders write);
- points JOBWATCH_CONFIG and JOBWATCH_CACHE at the demo folder, so a lookup of "the" watchlist or cache finds it.

It returns a function that undoes the first two (a test), and leaves the environment to the process.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from importlib import resources
from pathlib import Path

from .. import chat, config, devmode, llmorder
from ..store import PROD_STATE_ENV


def reply_text() -> str:
    return resources.files("jobwatch.demo").joinpath("chat-reply.md").read_text(encoding="utf-8")


def fixed_reply(text: str | None = None):
    """A `chat.reply` that streams `text` (the fixed answer), then made-up usage; undo with the function returned."""
    text = reply_text() if text is None else text

    def reply(backend, system, messages, **settings) -> Iterator[str | dict]:
        for word in text.split(" "):
            time.sleep(0.015)
            yield word + " "
        yield {"backend": backend, "model": "demo", "input_tokens": 0, "output_tokens": 0}

    def no_cloud(cfg, model, prompt, pauses=True):
        return reply("claude", "", [])

    real = chat.check, chat.reply, llmorder._ask_claude, llmorder._ask_agy
    chat.check = lambda backend, keychain="", key_command="": None
    chat.reply = reply
    llmorder._ask_claude = no_cloud
    llmorder._ask_agy = no_cloud

    def undo():
        chat.check, chat.reply, llmorder._ask_claude, llmorder._ask_agy = real
    return undo


def apply(folder: Path, port: int):
    """Everything above, for the demo in `folder` served on `port`; returns the function that undoes the patches."""
    folder = Path(folder).resolve()
    # the real store's folder: the one the page that started this demo told it (launch.py), else the default one
    os.environ[PROD_STATE_ENV] = os.environ.get(PROD_STATE_ENV) or str(config.DEFAULT_STATE.parent)
    os.environ["JOBWATCH_CONFIG"] = str(folder / "jobwatch.yaml")
    os.environ["JOBWATCH_CACHE"] = str(folder / "cache")
    undo_reply = fixed_reply()
    undo_offline = devmode.offline(frozenset(), only_port=port)

    def undo():
        undo_offline()
        undo_reply()
    return undo
