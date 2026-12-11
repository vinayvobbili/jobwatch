"""scripts/time_today.py: times Today's three calls on a made-up state file while it is being written."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "time_today.py"


def load():
    spec = importlib.util.spec_from_file_location("time_today", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_it_times_todays_calls_while_writes_land(capsys):
    # two runs: the warm one reads jobs the cold one marked shown (a zone-less first_seen failed it, and the cold
    # one too when its calls raced, which made this flaky under load)
    assert load().main(["--jobs", "60", "--every", "0.01", "--runs", "2"]) == 0
    out = capsys.readouterr().out
    assert "digest?part=list" in out and "hidden" in out and "failed" not in out and "filter passes" in out
