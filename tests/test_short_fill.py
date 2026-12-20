"""The Fill Short's timing (scripts/videos/short_fill.py): beats follow one another on the Short's clock, each as long
as its narration needs, and the .vtt cues cover the spoken line. Nothing here opens a browser or speaks."""

import sys
from pathlib import Path

import pytest

VIDEOS = Path(__file__).resolve().parents[1] / "scripts" / "videos"


@pytest.fixture
def short():
    pytest.importorskip("playwright")
    pytest.importorskip("slidecast")  # the video extra: not in CI's environment
    sys.path.insert(0, str(VIDEOS))
    try:
        import short_fill
        import short_layout
        yield short_fill, short_layout
    finally:
        sys.path.remove(str(VIDEOS))


def test_every_short_ends_on_its_tagline_and_the_captions_say_it(short):
    import dataclasses

    fill, _ = short
    build, captions = fill.build, fill.build.captions
    line = build.end_line(fill.SPEC)
    assert line.endswith(fill.SPEC.tagline) and fill.SPEC.tagline.endswith("!")
    vtt = captions.vtt([(0.0 + a, b, text) for a, b, text in build.cues_for(line, 2.0)])
    assert all(word in vtt for word in fill.SPEC.tagline.split())
    assert build.end_seconds(2.0) >= 2.0 + build.CHIME_GAP + build.OUTRO_SECONDS  # the chime rings out on the card
    for start in (11.0, 27.03):  # with the card's start, the closing chord strikes on a bar line of the bed
        ending = build.end_seconds(2.0, start, bed=fill.SPEC.bed)
        chord = start + ending - (build.OUTRO_SECONDS - build.chimes.chord_at())
        bar = build.music.bar(fill.SPEC.bed)
        assert ending >= build.end_seconds(2.0) - 0.05 and abs(chord / bar - round(chord / bar)) * bar < 0.02
    with pytest.raises(SystemExit):
        build.end_line(dataclasses.replace(fill.SPEC, tagline=" "))
    # the card carries the tagline AND the headline, chips and link (12/20: the tagline once took the headline's place)
    spec = dataclasses.replace(fill.SPEC, end_link="example.com/get")
    assert build.card_missing(build.end_card(spec, []), spec) == []
    without = build.art.end_card(spec.tagline, spec.end_chips[:1], [], "", "")
    assert len(build.card_missing(without, spec)) >= 4


def test_beats_run_back_to_back_and_their_cues_cover_the_spoken_line(short):
    fill, layout = short
    marks = {"beats": [{"key": "hook", "focus": "form", "start": 0.5, "end": 3.5},
                       {"key": "press", "focus": "panel", "start": 3.6, "end": 7.0},
                       {"key": "fill", "focus": "form", "start": 7.5, "end": 12.0},
                       {"key": "why", "focus": "form", "start": 12.2, "end": 14.0},
                       {"key": "edit", "focus": "form", "start": 15.0, "end": 23.0},
                       {"key": "next", "focus": "form", "start": 27.0, "end": 32.0}],
             "boxes": [{"name": "press", "at": 1.5, "box": {"x": 30, "y": 160, "width": 470, "height": 50}},
                       {"name": "tag", "at": 9.5, "box": {"x": 400, "y": 40, "width": 70, "height": 20}}]}
    spoken = {"hook": 2.2, "press": 3.2, "fill": 4.5, "why": 3.8, "edit": 5.0, "next": 2.0, "end": 4.0}
    beats, total = fill.plan(marks, spoken)

    assert [b.start for b in beats[1:]] == pytest.approx([sum(b.seconds for b in beats[:i]) for i in range(1, 6)])
    assert total == pytest.approx(sum(b.seconds for b in beats))
    assert all(b.seconds * layout.FPS == pytest.approx(round(b.seconds * layout.FPS)) for b in beats)
    assert all(b.seconds >= spoken[b.key] for b in beats)  # a beat never ends before its voice does
    for i, beat in enumerate(beats):
        lead = 0.0 if i else fill.build.INTRO_SECONDS  # the first line waits for the opening chime
        assert beat.cues[0][0] == lead and beat.cues[-1][1] == pytest.approx(lead + spoken[beat.key])
        assert all(len(text) <= fill.CUE_CHARS for _, _, text in beat.cues)
    ring = beats[1].rings[0].box  # the panel's button, in the frame's pixels
    assert ring["x"] == pytest.approx(layout.PAGE_AT[0] + 30 * layout.SCALE)
    assert 20 <= total <= 40 - fill.END_FLOOR
