"""One call to the model that writes a draft for the person to read: what `jobwatch followup` and `jobwatch cover`
share with the extension's Draft reply (reply.py).

It runs on the shared local model server (chat.py's `local` backend), so what the model reads (your tracker, your
resume, your stories) stays on this computer. `reply.backend: chat` in the watchlist is the opt-in to the chat's
backend and model instead, the same setting Draft reply has. `llm.order` takes the place of both: its steps write,
and the cloud ones get that text with the secrets taken out (see llmorder). Nothing here sends or saves anything.
"""

from __future__ import annotations

from . import callrec, chat
from .config import Config
from .reply import _THINK


def complete(cfg: Config, prompt: str, ask: str, max_tokens: int, local: bool = False,
             whole: str = "") -> tuple[str, dict]:
    """(the model's text with its reasoning taken out, where it ran: chat.where's dict, and with llm.order what
    llmorder.complete adds). chat.ChatUnavailable when the backend can't run; any other error is the model's or its
    server's. `local`: the shared local model, whatever reply.backend says (llm.order still decides when set).
    `whole`: what llm.order's cloud steps read when `prompt` was cut to fit the local model."""
    # No system role for the local model: with the instructions there, Gemma writes empty thought blocks until it
    # runs out of tokens (see reply.draft). As one user message it writes the draft.
    alone = [{"role": "user", "content": f"{prompt}\n\n{ask}"}]
    if cfg.llm.order:
        from . import llmorder  # it imports followup, which imports this module
        return llmorder.complete(cfg, llmorder.Prompt(whole or prompt, [{"role": "user", "content": ask}], max_tokens),
                                 lambda: llmorder.Prompt("", alone, max_tokens))
    c = cfg.chat
    backend, model = (c.backend, c.model) if cfg.reply.backend == "chat" and not local else ("local", "")
    where = chat.where(backend, model)
    if backend == "claude":
        chat.check(backend, c.keychain, c.key_command)
    else:
        chat.check(backend)
    system, messages = ("", alone) if backend == "local" else (prompt, [{"role": "user", "content": ask}])
    text = "".join(p for p in chat.reply(backend, system, messages, model=model, max_tokens=max_tokens)
                   if isinstance(p, str))
    callrec.note(backend, model)  # a Claude call's tokens aren't told on this path: the dialog says so
    return _THINK.sub("", text).strip(), where
