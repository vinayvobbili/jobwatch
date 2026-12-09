"""The videos' stories (scripts/videos): every video fits its length, shows the UI rather than a terminal, and keeps
to invented figures. Nothing here opens a browser."""

import html
import importlib.util
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("playwright")
pytest.importorskip("slidecast")

VIDEOS = Path(__file__).resolve().parents[1] / "scripts" / "videos"


@pytest.fixture(scope="module")
def stories():
    sys.path.insert(0, str(VIDEOS))
    try:
        loaded = {}
        for name in ("common", "cards", "stories", "tutorials"):
            spec = importlib.util.spec_from_file_location(name, VIDEOS / f"{name}.py")
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            loaded[name] = module
        yield loaded
    finally:
        sys.path.remove(str(VIDEOS))
        for name in ("common", "cards", "stories", "tutorials", "extension"):
            sys.modules.pop(name, None)


def all_videos(stories):
    return {**stories["stories"].VIDEOS, **stories["tutorials"].TUTORIALS}


def estimated_length(stories, video) -> float:
    """Title card, problem, tagline, each scene held for its voice, and the closing card."""
    say = stories["common"].seconds_to_say
    scenes = sum((s.seconds if s.html else max(s.min_seconds, say(s.say))) + 0.3 for s in video.scenes)
    return 3.0 + stories["common"].problem_seconds(video.problem_say) + say(stories["common"].TAGLINE) + scenes + 4.0


def test_the_capture_has_the_frames_aspect_ratio_and_is_recorded_at_the_viewport_size(stories):
    """Playwright never scales a recording up: recording at the frame's size left the page in a grey frame."""
    common = stories["common"]
    view, frame, record = common.VIEW["viewport"], common.VIDEO_SIZE, common.RECORD_SIZE
    assert record == view
    assert view["width"] * frame["height"] == view["height"] * frame["width"]


def test_the_tour_and_the_seven_tutorials_are_here(stories):
    assert list(all_videos(stories)) == [
        "jobwatch-demo", "jobwatch-01-getting-started", "jobwatch-02-daily-routine", "jobwatch-03-where-the-ai-runs",
        "jobwatch-04-applying", "jobwatch-05-tracking", "jobwatch-06-interview-prep", "jobwatch-07-comps-and-contacts"]


def test_every_video_fits_its_length(stories):
    for name, video in all_videos(stories).items():
        limit = 100 if name == "jobwatch-demo" else 120
        assert estimated_length(stories, video) <= limit, name
        assert video.max_seconds <= limit


def test_the_tour_is_about_a_minute_and_a_half(stories):
    assert 75 <= estimated_length(stories, stories["stories"].VIDEOS["jobwatch-demo"]) <= 100


def test_the_install_card_types_uv_first_and_each_whole_command(stories):
    card = stories["stories"].INSTALL
    typed = re.findall(r'<span class="cmd c(\d)">([^<]+)</span>', card)
    assert [text for _, text in typed] == ["curl -LsSf astral.sh/uv/install.sh | sh", "uv tool install jobwatch",
                                           "jobwatch ui"]
    for n, text in typed:  # the reveal's width, in characters, must be the whole command (not "jobwatc")
        assert f"@keyframes t{n} {{ to {{ width: {len(text)}ch }} }}" in card
        assert re.search(rf"\.c{n} \{{ animation: t{n} [\d.]+s steps\({len(text)}\)", card)
    assert "pipx" not in card


def test_the_scenes_with_the_side_panel_load_the_extension(stories):
    for name, video in all_videos(stories).items():
        if any(s.side or callable(s.html) for s in video.scenes):
            assert video.extension, name


def test_no_real_pay_figure_is_written_in_the_story_files(stories):
    forbidden = re.compile(r"\b(200|185|225|240|250)\s?K\b|\b(200|185|225|240|250),?000\b")
    for name in ("common", "cards", "stories", "tutorials", "extension", "build"):
        text = (VIDEOS / f"{name}.py").read_text(encoding="utf-8")
        assert not forbidden.search(text), name
    assert not forbidden.search((VIDEOS.parent / "demo" / "seed.py").read_text(encoding="utf-8").split("BOARDS")[0])


def test_publish_puts_each_video_in_site_only(tmp_path):
    """One copy of each video, in site/: a second one in docs/ doubled every rebuild's weight in git."""
    spec = importlib.util.spec_from_file_location("publish", VIDEOS / "publish.py")
    publish = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publish)
    assert publish.target("jobwatch-demo", tmp_path) == tmp_path / "site" / "jobwatch-demo.mp4"
    assert publish.target("jobwatch-04-applying", tmp_path) == (
        tmp_path / "site" / "tutorials" / "jobwatch-04-applying.mp4")
    root = Path(__file__).resolve().parents[1]
    assert not [p for p in (root / "docs").rglob("*") if p.suffix in {".mp4", ".vtt", ".gif", ".jpg"}]
    assert publish.caption_target("jobwatch-demo", tmp_path) == tmp_path / "site" / "jobwatch-demo.vtt"
    assert publish.caption_target("jobwatch-04-applying", tmp_path) == (
        tmp_path / "site" / "tutorials" / "jobwatch-04-applying.vtt")
    for name in ("jobwatch-02-x", "jobwatch-01-x", "jobwatch-demo"):
        (tmp_path / name).mkdir()
        (tmp_path / name / f"{name}.mp4").write_bytes(b"")
    assert publish.tutorial_names(tmp_path) == ["jobwatch-01-x", "jobwatch-02-x"]


def test_a_new_render_keeps_the_last_one_aside(tmp_path):
    spec = importlib.util.spec_from_file_location("build", VIDEOS / "build.py")
    build = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(VIDEOS))
    try:
        spec.loader.exec_module(build)
    finally:
        sys.path.remove(str(VIDEOS))
    for tail in (".mp4", "_poster.jpg", "-youtube.mp4", ".vtt"):
        (tmp_path / f"jobwatch-demo{tail}").write_text("first")
    assert len(build.keep_old(tmp_path, "jobwatch-demo")) == 4
    assert (tmp_path / "jobwatch-demo.old.mp4").read_text() == "first"
    assert (tmp_path / "jobwatch-demo-youtube.old.mp4").is_file() and not (tmp_path / "jobwatch-demo.mp4").exists()
    (tmp_path / "jobwatch-demo.mp4").write_text("second")
    build.keep_old(tmp_path, "jobwatch-demo")
    assert (tmp_path / "jobwatch-demo.old.mp4").read_text() == "first"
    assert (tmp_path / "jobwatch-demo.old-2.mp4").read_text() == "second"


def test_the_cards_hold_the_title_and_the_problem(stories):
    cards = stories["cards"]
    title = cards.title_card("Getting started")
    assert "Getting started" in title and "job" in title and "background-clip: text" in title
    problem = cards.problem_scene(["One", "Two", "Three"], 9.0)
    assert problem.count('class="line"') == 3 and "animation-delay" in problem


def test_every_video_opens_on_a_framing_line_before_its_first_problem_line(stories):
    """The narration's first words are context, not a bare question; the card shows their feeling as an emoji, not
    the sentence again, and each video has its own."""
    cards = stories["cards"]
    moods = []
    for name, video in all_videos(stories).items():
        assert video.problem_cues, name
        assert video.problem_intro and not video.problem_intro.endswith("?"), name
        assert video.problem_mood, name
        moods.append(video.problem_mood)
        times = stories["common"].cue_times(video.problem_say, video.problem_cues)
        page = cards.problem_scene(video.problem, 9.0, times, video.problem_mood)
        assert html.escape(video.problem_mood) in page and 'class="mood"' in page, name
        assert html.escape(video.problem_intro) not in page, name
    assert len(set(moods)) == len(moods)


def test_the_problem_lines_drop_in_as_the_narration_reaches_them(stories):
    """Each line drops in at its cue phrase, in order, and the scene outlasts the whole narration."""
    cards, common = stories["cards"], stories["common"]
    video = all_videos(stories)["jobwatch-demo"]
    assert len(video.problem_cues) == len(video.problem)
    times = common.cue_times(video.problem_say, video.problem_cues)
    assert times == sorted(times) and len(set(times)) == len(times)
    assert times[0] > 0 and times[-1] < common.problem_seconds(video.problem_say) - 3
    problem = cards.problem_scene(video.problem, common.problem_seconds(video.problem_say), times)
    assert [float(d) for d in re.findall(r"animation-delay:([\d.]+)s", problem)] == [round(t, 2) for t in times]
