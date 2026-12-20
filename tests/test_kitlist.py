"""resume-kit's version list is asked for once and kept until a version file changes (kitlist.py)."""

import json
import subprocess

import pytest

from jobwatch import kitlist, tailor


@pytest.fixture
def kit(tmp_path, monkeypatch):
    """A content folder with one version, and a stand-in `resume` that counts the programs started."""
    (tmp_path / "variants").mkdir()
    (tmp_path / "variants" / "initech-sre.yaml").write_text("extends: base\ntitle: Initech SRE\n")
    monkeypatch.setenv("RESUME_KIT_CONTENT", str(tmp_path))
    started = []

    def run(argv, **_kw):
        started.append(argv)
        rows = [{"name": p.stem, "title": "", "output": p.stem} for p in sorted((tmp_path / "variants").glob("*.yaml"))]
        return subprocess.CompletedProcess(argv, 0, json.dumps(rows), "")
    monkeypatch.setattr(tailor.subprocess, "run", run)
    kitlist.forget()
    yield tmp_path, started
    kitlist.forget()


def test_a_second_ask_with_no_file_changed_starts_no_program_and_a_change_asks_again(kit):
    content, started = kit
    argv = ["resume"]
    assert [v["name"] for v in tailor._versions(argv)] == ["initech-sre"]
    tailor._versions(argv)[0]["name"] = "changed by a caller"  # each caller gets its own copy
    assert [v["name"] for v in tailor._versions(argv)] == ["initech-sre"] and len(started) == 1
    (content / "variants" / "globex-sre.yaml").write_text("extends: base\n")  # a new version (a draft)
    assert [v["name"] for v in tailor._versions(argv)] == ["globex-sre", "initech-sre"] and len(started) == 2
    path = content / "variants" / "initech-sre.yaml"
    path.write_text(path.read_text() + "pages: 2\n")  # a version rewritten
    tailor._versions(argv)
    assert len(started) == 3
