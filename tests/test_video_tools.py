"""The video tools around the stories (scripts/videos): the README GIF's caption timing, the page probe's steps and the
contact sheet. Nothing here opens a browser."""

import importlib.util
import sys
from pathlib import Path

import pytest

VIDEOS = Path(__file__).resolve().parents[1] / "scripts" / "videos"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"video_{name}", VIDEOS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_gifs_captions_cover_its_clip_in_turn():
    pytest.importorskip("playwright")
    sys.path.insert(0, str(VIDEOS))
    try:
        gif = load("gif")
    finally:
        sys.path.remove(str(VIDEOS))
        for name in ("common", "extension", "beside"):
            sys.modules.pop(name, None)
    marks = [[0.03, "open"], [2.5, "fill"]]
    assert gif.spans(marks) == [("open", 0.0, 2.5), ("fill", 2.5, 10_000.0)]
    assert gif.overlay_filter(marks).endswith("[v1][2:v]overlay=0:0:enable='gte(t,2.5)*lt(t,10000.0)'[v2]")


def test_the_page_probe_reads_its_steps():
    pytest.importorskip("playwright")
    sys.path.insert(0, str(VIDEOS))
    try:
        probe = load("probe")
    finally:
        sys.path.remove(str(VIDEOS))
        sys.modules.pop("common", None)
    assert probe.parse("click:.card >> text=Details") == ("click", ".card >> text=Details")
    assert probe.parse("list") == ("list", "")
    with pytest.raises(SystemExit):
        probe.parse("hover:#x")


def test_a_side_by_side_clip_knows_a_foot_that_was_not_drawn():
    beside = load("beside")
    assert beside.padded(bytes([128, 129, 127]) * 40)
    assert not beside.padded(bytes([244, 245, 250]) * 40)


def test_the_contact_sheet_holds_every_picture(tmp_path):
    image = pytest.importorskip("PIL.Image")
    sheet = load("sheet")
    assert sheet.times(10.0, 4.0) == [2.0, 6.0]
    folder = tmp_path / "shots"
    folder.mkdir()
    for name in ("a.png", "b.png", "c.png"):
        image.new("RGB", (200, 100), "white").save(folder / name)
    out = sheet.sheet(sheet.stills([folder]), tmp_path / "sheet.png", width=100, columns=2)
    with image.open(out) as page:
        assert page.size == (212, 2 * (50 + 26 + 6))
