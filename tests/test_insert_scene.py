"""scripts/videos/insert_scene.py: the old render's segments make room for the new one, and the music still ducks
under each line."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

VIDEOS = Path(__file__).resolve().parents[1] / "scripts" / "videos"


@pytest.fixture
def insert_scene(monkeypatch):
    for extra in ("slidecast", "playwright", "time_machine"):
        pytest.importorskip(extra)
    monkeypatch.syspath_prepend(str(VIDEOS))
    before = set(sys.modules)
    import insert_scene

    yield insert_scene
    for name in set(sys.modules) - before:
        if (VIDEOS / f"{name}.py").is_file():
            del sys.modules[name]


def test_the_old_segments_are_copied_around_the_new_one(insert_scene, tmp_path):
    video = SimpleNamespace(name="tour", scenes=[SimpleNamespace(name=n) for n in ("today", "chat")])
    assert insert_scene.plan(video, "chat") == (1, 5)  # title, opening, turn, today, then the chat
    old, work = tmp_path / "old", tmp_path / "new"
    (old / "work").mkdir(parents=True)
    for n in range(1, 6):
        for suffix in (".mkv", ".wav"):
            (old / "work" / f"s{n:03d}{suffix}").write_text(f"old {n}")
    insert_scene.arrange(old, work, 5, 6)
    assert [p.read_text() for p in sorted(work.glob("*.mkv"))] == ["old 1", "old 2", "old 3", "old 4", "old 5"]
    assert sorted(p.name for p in work.glob("*.mkv"))[-1] == "s006.mkv"  # the closing card moved up
    assert not (work / "s005.wav").exists()
    with pytest.raises(SystemExit):  # a render of another story: never joined by guesswork
        insert_scene.arrange(old, tmp_path / "other", 5, 8)


def test_the_music_ducks_under_each_line_on_the_new_clock(insert_scene):
    assert insert_scene.spans(["", "one", "two"], [3.0, 10.0, 5.0], [0.0, 8.0, 4.0]) == [(3.0, 11.0), (13.0, 17.0)]
