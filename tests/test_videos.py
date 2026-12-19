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
        for name in ("common", "pictures", "cards", "stories", "tutorials"):
            spec = importlib.util.spec_from_file_location(name, VIDEOS / f"{name}.py")
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            loaded[name] = module
        yield loaded
    finally:
        sys.path.remove(str(VIDEOS))
        for name in ("common", "pictures", "cards", "stories", "tutorials", "extension", "install_card", "realpages",
                     "frame", "apply_demo", "ask_pip"):
            sys.modules.pop(name, None)


def all_videos(stories):
    return {**stories["stories"].VIDEOS, **stories["tutorials"].TUTORIALS}


def estimated_length(stories, video) -> float:
    """Title card, opening, the turn, each scene held for its voice, and the closing card."""
    say = stories["common"].seconds_to_say
    scenes = sum((s.seconds if s.html else max(s.min_seconds, say(s.say))) + 0.3 for s in video.scenes)
    finale = max(4.5, say(video.finale_say)) if video.finale else 0.0
    return (3.0 + stories["common"].problem_seconds(video.problem_say) + say(video.turn) + scenes
            + max(6.0, say(video.closing_say)) + finale)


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
        # the tour: 2:15 to 2:30 with Prepare and Ask Pip in it; 04, which walks through applying, has Prepare too
        limit = {"jobwatch-demo": 150, "jobwatch-04-applying": 135}.get(name, 120)
        assert estimated_length(stories, video) <= limit, name
        assert video.max_seconds <= limit


def test_the_tour_is_about_two_minutes(stories):
    """It grew from a minute and a half when each change of place got its bridge and the end its next step."""
    assert 90 <= estimated_length(stories, stories["stories"].VIDEOS["jobwatch-demo"]) <= 150


def test_installing_names_both_ways_and_shows_no_command(stories):
    for name, video in all_videos(stories).items():
        closing = [*video.closing[:2], *(word for way in video.closing[2:3] for pair in way for word in pair)]
        said = " ".join([video.problem_say, video.closing_say, *closing, *(s.say for s in video.scenes)])
        cards_shown = " ".join(s.html for s in video.scenes if isinstance(s.html, str))
        for command in ("uv tool", "curl -", "jobwatch ui", "I applied"):
            assert command not in said + cards_shown, (name, command)
    assert "jobwatch.mcpb" in stories["stories"].INSTALL and "terminal" in stories["stories"].INSTALL


def test_no_opening_names_the_product_before_it_is_introduced(stories):
    for name, video in all_videos(stories).items():
        assert "jobwatch" not in video.problem_say.lower(), name
        assert video.turn.startswith("Meet jobwatch."), name


def test_the_tours_last_card_links_the_repo(stories):
    tour = stories["stories"].VIDEOS["jobwatch-demo"]
    page = stories["cards"].finale_card(tour.finale)
    assert "More applying." in page and tour.finale in page and "github.com/vinayvobbili/jobwatch" in page


def test_the_scenes_with_the_side_panel_load_the_extension(stories):
    for name, video in all_videos(stories).items():
        if any(s.side or callable(s.html) for s in video.scenes):
            assert video.extension, name


def test_no_real_pay_figure_is_written_in_the_story_files(stories):
    forbidden = re.compile(r"\b(200|185|225|240|250)\s?K\b|\b(200|185|225|240|250),?000\b")
    for name in ("common", "cards", "stories", "tutorials", "extension", "build", "realpages"):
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


def test_the_tours_poster_is_its_title_card_not_a_frame_of_the_render(tmp_path, monkeypatch):
    """Publishing a tour that opens on the plain card once replaced the site's picture poster with it."""
    spec = importlib.util.spec_from_file_location("publish", VIDEOS / "publish.py")
    publish = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publish)
    framed = []
    monkeypatch.setattr(publish, "frame", lambda source, dest, at, width: framed.append((source.name, dest.name)))
    cards = type(sys)("swap_title_card")
    cards.card_picture = lambda name, out, length="", first_frame=False: out
    monkeypatch.setattr(publish, "seconds", lambda video: 110.2)
    monkeypatch.setitem(sys.modules, "swap_title_card", cards)
    publish.poster("jobwatch-demo", tmp_path / "jobwatch-demo.mp4", tmp_path)
    publish.poster("jobwatch-04-applying", tmp_path / "jobwatch-04-applying.mp4", tmp_path)
    assert framed == [("card.png", "jobwatch-demo.jpg"), ("card.png", "jobwatch-04-applying.jpg")]


def test_publishing_cannot_put_back_an_old_shorter_render_or_drop_its_captions(tmp_path, monkeypatch):
    """A title-card swap over stale renders once published a 72 s video over the 118 s one, and lost the captions."""
    spec = importlib.util.spec_from_file_location("publish", VIDEOS / "publish.py")
    publish = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publish)
    name = "jobwatch-02-daily-routine"
    where = tmp_path / "out" / name
    where.mkdir(parents=True)
    (where / f"{name}.mp4").write_text("72.5")
    dest = publish.target(name, tmp_path)
    dest.parent.mkdir(parents=True)
    dest.write_text("118.6")
    monkeypatch.setattr(publish, "seconds", lambda video: float(video.read_text()))
    assert publish.much_shorter(tmp_path / "out", [name], tmp_path) == [f"{name}: 72.5 s would replace 118.6 s"]

    monkeypatch.syspath_prepend(str(VIDEOS))
    import swap_title_card

    (where / f"{name}.vtt").write_text("captions")
    (where / f"{name}.new.mp4").write_text("118.6")
    swap_title_card.promote(tmp_path / "out", name)
    assert (where / f"{name}.vtt").read_text() == "captions"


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


def test_a_tagged_keep_leaves_the_batchs_first_copy_alone(tmp_path):
    spec = importlib.util.spec_from_file_location("build", VIDEOS / "build.py")
    build = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(VIDEOS))
    try:
        spec.loader.exec_module(build)
    finally:
        sys.path.remove(str(VIDEOS))
    (tmp_path / "v.mp4").write_text("first")
    assert [p.name for p in build.keep_old(tmp_path, "v", "1209d")] == ["v.old-1209d.mp4"]
    (tmp_path / "v.mp4").write_text("second")
    assert build.keep_old(tmp_path, "v", "1209d") == []
    assert (tmp_path / "v.old-1209d.mp4").read_text() == "first"


def test_the_cards_hold_the_title_and_the_opening(stories):
    cards = stories["cards"]
    title = cards.title_card("Getting started", "<svg id=picture></svg>")
    assert "Getting started" in title and "job" in title and "background-clip: text" in title
    assert "<svg id=picture></svg>" in title
    opening = cards.opener_scene([("form", "Same form"), ("boards", "Boards")], [4.0, 6.0], "gears")
    assert opening.count('class="pic"') == 2 and "animation-delay:4.00s" in opening and "Same form" in opening
    assert 'class="gears"' in opening and 'class="corner"' in opening


def test_every_video_declares_its_thumbnail_picture_and_its_title_card_wears_it(stories):
    sys.path.insert(0, str(VIDEOS))
    try:
        import thumb_art
        videos = all_videos(stories)
        assert set(thumb_art.THUMBS) == set(videos)
        arts = [thumb_art.art(name) for name in videos]
        assert len(set(arts)) == len(videos) and all(a.startswith("<svg") for a in arts)
        for name, video in videos.items():
            assert thumb_art.art(name) in stories["cards"].title_card(video.subtitle, thumb_art.art(name))
    finally:
        sys.path.remove(str(VIDEOS))
        sys.modules.pop("thumb_art", None)


def test_a_title_breaks_at_a_sentence_or_a_comma_and_only_when_it_must(stories):
    fit = stories["cards"].fit_lines
    assert fit("Your job hunt shouldn't be a full-time job.", 46) == ["Your job hunt shouldn't be a full-time job."]
    assert fit("No evidence? I won't guess.", 20) == ["No evidence?", "I won't guess."]
    assert fit("Customer security questionnaires, answered from your own evidence.", 40) == [
        "Customer security questionnaires,", "answered from your own evidence."]
    assert fit("Your job hunt shouldn't be a full-time job", 25) == ["Your job hunt shouldn't", "be a full-time job"]


def test_every_video_opens_warm_with_context_then_pictures_not_pills(stories):
    """The narration's first words are context, never a question or a grind; the card has Pip small in a corner and
    one drawn picture per part of the problem with a label of at most two words; the voice carries the rest."""
    cards, common = stories["cards"], stories["common"]
    for name, video in all_videos(stories).items():
        assert video.problem_cues and len(video.problem_cues) == len(video.problem_art) <= 3, name
        assert video.problem_intro and not video.problem_intro.endswith("?"), name
        assert "grind" not in video.problem_say.lower(), name
        for key, label in video.problem_art:
            assert key in stories["pictures"].PICTURES and len(label.split()) <= 2, (name, label)
        times = common.cue_times(video.problem_say, video.problem_cues)
        assert times == sorted(times) and len(set(times)) == len(times) and times[0] > 0, name
        assert times[-1] < common.problem_seconds(video.problem_say) - 1.0, name
        page = cards.opener_scene(video.problem_art, times, video.problem_hero)
        assert html.escape(video.problem_intro) not in page, name
        shown = cards.opening_delays(times, video.problem_hero)
        assert [float(d) for d in re.findall(r"animation-delay:([\d.]+)s", page)] == [round(t, 2) for t in shown]
        for text, most in ((video.subtitle, cards.SUBTITLE_MOST), (video.tagline, cards.TAGLINE_MOST),
                           (video.closing[0], cards.CLOSING_MOST)):
            assert all(len(line) <= most for line in cards.fit_lines(text, most)), (name, text)
        assert len(cards.fit_lines(video.tagline, cards.TAGLINE_MOST)) == 1 or video.turn_say, name


def test_every_video_ends_on_what_to_do_now_and_which_video_is_next(stories):
    for name, video in all_videos(stories).items():
        now, upnext, *_ = video.closing
        assert now and upnext and video.closing_say, name


def test_the_application_form_is_bridged_from_the_queue_in_every_video_that_shows_it(stories):
    """Queue, then Apply held while it is read, the company's job board opening, then the toolbar icon and the panel
    sliding in, and only then the extension's own scene."""
    for name, video in all_videos(stories).items():
        scenes = [s.name for s in video.scenes]
        if "apply" in scenes:
            at = scenes.index("apply")
            assert scenes[at - 3:at] == ["apply-bridge", "jobboard", "toolbar"], name


def test_a_companys_job_page_is_recorded_from_a_real_browser_never_drawn(stories):
    for name, video in all_videos(stories).items():
        for scene in video.scenes:
            if scene.name == "jobboard":
                assert scene.run and not scene.html, name
                assert video.extension, name  # the demo's pages are served with the extension's stack
                assert scene.address.startswith("careers.initech.example/"), name


def test_the_card_the_videos_apply_from_is_the_job_whose_page_opens(tmp_path):
    """The staged demo ranks that job first on the Queue, with no application in progress at its company to hold it
    off, and says the same title and pay as the posting the video opens."""
    sys.path.insert(0, str(VIDEOS.parent))
    sys.path.insert(0, str(VIDEOS))
    try:
        import apply_demo
        from demo import seed

        from jobwatch import advice, applynext, config, watch
        from jobwatch.store import Store

        cfg = config.load(seed.seed(tmp_path / "demo", more=True))
        apply_demo.stage(tmp_path / "demo")
        store = Store(tmp_path / "demo" / "state" / "state.db")
        try:
            first = applynext.order(cfg, store, watch.queue(cfg, store)).ranked[0].entry
            history = advice.History(store, quiet=cfg.quiet)
            assert (first.job.company, first.job.title) == (apply_demo.COMPANY.lower(), apply_demo.TITLE)
            assert not history.talking(first) and history.in_play(first) < advice.BUSY
        finally:
            store.close()
    finally:
        sys.path.remove(str(VIDEOS))
        sys.path.remove(str(VIDEOS.parent))
        sys.modules.pop("apply_demo", None)
    page = (VIDEOS.parents[1] / "chrome-extension" / "demo" / "job-posting.html").read_text(encoding="utf-8")
    assert apply_demo.TITLE in page and "${}K to ${}K".format(*(n // 1000 for n in apply_demo.PAY)) in page
