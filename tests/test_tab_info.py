"""The "About this tab" dialog's data: every tab of the page has an entry in TAB_INFO with the parts the dialog
shows, the videos a tab names are in data/videos.json, that list and the README's video links are the same set, and
the guide pages a tab links to are there. Plain tests (no browser); tests/test_tab_info_browser.py opens the dialog
itself."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
from importlib import resources

import pytest

from jobwatch import videos
from jobwatch.web import serve

from .conftest import TOKEN, request
from .test_docs import ROOT, anchors
from .test_page_js import page_function

PAGE = resources.files("jobwatch").joinpath("static/index.html").read_text(encoding="utf-8")
BLOCK = re.search(r"// TAB-INFO-START\n(.*?)// TAB-INFO-END", PAGE, re.S).group(1)
INFO = BLOCK[BLOCK.index("const TAB_INFO = {"):]
ASSET = re.compile(r"https://github\.com/user-attachments/assets/[0-9a-f-]{36}")
TABS = re.findall(r'<button data-tab="(\w+)"', PAGE)


def entries() -> dict[str, str]:
    """Each tab's source in TAB_INFO, by key (an entry starts at two spaces and ends at the next one)."""
    parts = re.split(r"^  (\w+): \{$", INFO, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def listed(src: str, field: str) -> list[str]:
    """The strings of a field's list in an entry: `can: [ "a", "b" ]`, one a line."""
    m = re.search(rf"^    {field}: \[\n(.*?)^    \],?$", src, re.S | re.M)
    return re.findall(r'^      "(.*)",?$', m.group(1), re.M) if m else []


def test_every_tab_of_the_page_has_an_entry_and_every_entry_is_a_tab():
    assert len(TABS) == 10
    assert set(entries()) == set(TABS)


@pytest.mark.parametrize("tab", TABS)
def test_an_entry_has_what_the_dialog_shows(tab):
    src = entries()[tab]
    assert re.search(r'^    title: "[^"]+",$', src, re.M)
    assert re.search(r'^    about: "', src, re.M)
    assert 3 <= len(listed(src, "can")) <= 6
    assert 1 <= len(listed(src, "tips")) <= 3
    assert re.search(r'^    learn: \["[^"]+", "[^"]+"\],$', src, re.M)
    assert re.search(r"^    videos: \[.*\],$", src, re.M)


@pytest.mark.parametrize("tab", TABS)
def test_a_tab_links_to_a_guide_page_and_heading_that_exist(tab):
    path, _, anchor = re.search(r'^    learn: \["([^"]+)"', entries()[tab], re.M).group(1).partition("#")
    doc = ROOT / "docs" / "guide" / path
    assert doc.is_file(), f"{tab}: no docs/guide/{path}"
    assert not anchor or anchor in anchors(doc), f"{tab}: no heading #{anchor} in {path}"


def test_the_guide_links_use_the_readmes_published_form():
    assert 'const TAB_INFO_DOCS = "https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/"' in BLOCK


def test_every_video_a_tab_names_is_in_the_videos_file():
    keys = {v["key"] for v in videos.load()}
    named = {tab: re.findall(r'"(\w+)"', re.search(r"^    videos: \[(.*)\],$", src, re.M).group(1))
             for tab, src in entries().items()}
    missing = {tab: [k for k in ks if k not in keys] for tab, ks in named.items()}
    assert {t: ks for t, ks in missing.items() if ks} == {}
    assert named["company"] == named["skills"] == named["activity"] == []  # these have no tutorial
    assert all(named[t] for t in ("today", "interviews", "queue", "applied", "comps", "referrals", "settings"))


def test_the_videos_file_is_well_formed():
    vs = videos.load()
    assert len({v["key"] for v in vs}) == len(vs)
    for v in vs:
        assert v["title"] and v["blurb"] and v["minutes"] > 0, v
        assert ASSET.fullmatch(v["github"]), v
        assert v["youtube"] == "" or re.fullmatch(r"[\w-]{11}", v["youtube"]), v
        if v["file"]:
            assert v["youtube"], f"{v['key']} is a tutorial: it has a YouTube id"
            assert (ROOT / "site" / "tutorials" / f"{v['file']}.mp4").is_file(), v
            assert (ROOT / "site" / "tutorials" / f"{v['file']}.vtt").is_file(), v


def test_the_videos_file_and_the_readme_list_the_same_videos():
    """The README keeps its GitHub-hosted videos (they play inline there): the file holds the same addresses, so the two
    never drift when one is changed."""
    readme = set(ASSET.findall((ROOT / "README.md").read_text(encoding="utf-8")))
    ours = {v["github"] for v in videos.load()}
    assert len(readme) == 8, "the demo and the seven tutorials"
    assert ours == readme, {"only in the file": ours - readme, "only in the README": readme - ours}


def test_a_typo_in_a_youtube_id_is_no_id(monkeypatch):
    class Fake:
        def joinpath(self, *_):
            return self

        def read_text(self, **_):
            return json.dumps([{"key": "a", "youtube": "short"}, {"key": "b", "youtube": "abcdefghijk"}, {"key": "c"}])

    monkeypatch.setattr(videos.resources, "files", lambda _: Fake())
    assert [v.get("youtube") for v in videos.load()] == ["", "abcdefghijk", None]


def test_the_app_serves_the_videos_list(tmp_path):
    watchlist = tmp_path / "jobwatch.yaml"
    watchlist.write_text("companies:\n  - greenhouse:initech\nfetch_every: off\nstate: state.db\ncache: cache\n")
    srv = serve(watchlist, port=0, open_browser=False, token=TOKEN, background=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, body = request(srv.server_address[1], "GET", "/api/videos", headers={"X-Jobwatch-Token": TOKEN})
        assert status == 200
        assert json.loads(body)["videos"] == videos.load()
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_minutes_and_youtube_ids_read_as_the_dialog_says(tmp_path):
    js = tmp_path / "words.js"
    js.write_text(page_function("minutesWords") + page_function("youtubeId") + """
console.log(JSON.stringify([minutesWords(1.5), minutesWords(2), minutesWords(1.75), minutesWords(0.5),
  youtubeId({ youtube: "abcdefghijk" }), youtubeId({ youtube: "" }), youtubeId({}),
  youtubeId({ youtube: "bad id!!!!!!" })]));
""", encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["1½ min", "2 min", "1¾ min", "½ min", "abcdefghijk", "", "", ""]
