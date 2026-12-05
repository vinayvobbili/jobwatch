"""scripts/time_chat.py: sizes the chat's prompt on a made-up watchlist, without asking any model."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "time_chat.py"


def load():
    spec = importlib.util.spec_from_file_location("time_chat", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_it_sizes_the_prompt_by_section_and_sends_nothing(capsys):
    assert load().main(["--today", "3", "--queued", "2", "--applied", "2", "--backend", "local"]) == 0
    out = capsys.readouterr().out
    assert "applications" in out and "resume" in out and "tokens" in out and "server before" not in out
