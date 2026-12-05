"""scripts/remote_abroad.py counts the stored open jobs whose bare "Remote" is remote in another country."""

import importlib.util
from pathlib import Path

from jobwatch.models import Job
from jobwatch.store import Store

SCRIPT = Path(__file__).parents[1] / "scripts" / "remote_abroad.py"


def test_only_the_jobs_read_differently_are_counted(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("remote_abroad", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    watchlist = tmp_path / "jobwatch.yaml"
    watchlist.write_text("companies: [greenhouse:globex]\nfilters:\n  locations: [remote]\nstate: state.db\n")
    places = {"1": ["Remote", "Remote Canada"], "2": ["Remote - US", "Remote Canada"], "3": ["Remote"],
              "4": ["India", "Remote"]}
    Store(tmp_path / "state.db").sync("greenhouse", "globex", [
        Job(source="greenhouse", company="globex", id=i, title="Engineer", url=f"https://example.com/{i}",
            locations=where) for i, where in places.items()])
    assert script.main(["--config", str(watchlist), "--list"]) == 0
    out = capsys.readouterr().out
    assert "not now: 1\n" in out and "greenhouse:globex:1 " in out
    assert "greenhouse:globex:4" not in out
