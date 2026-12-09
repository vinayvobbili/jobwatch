"""The on-form suggestions video's tools (chrome-extension/tools/suggest_video.py, real_chrome.py): no browser here."""

import re
import sys
from pathlib import Path

import pytest

EXT = Path(__file__).resolve().parent.parent / "chrome-extension"
sys.path.insert(0, str(EXT / "tools"))
real_chrome = pytest.importorskip("real_chrome")
suggest_video = pytest.importorskip("suggest_video")


def test_slides_write_figures_and_the_voice_says_them():
    for key, text in suggest_video.NARRATION.items():
        assert not re.search(r"[$\d]", text), key  # spoken forms only: "one hundred fifty thousand dollars"
    assert "$150K to $190K" in suggest_video.PAY_WHY
    page = suggest_video.make_pip.PAGE.read_text(encoding="utf-8")
    for slide in suggest_video.SLIDES.values():
        assert f"\n  {slide.pose}: {{" in page, slide.pose  # a pose Pip has
        assert "thousand" not in slide.headline + slide.line


@pytest.mark.smoke
def test_without_screen_rec_nothing_is_filmed(monkeypatch, tmp_path):
    monkeypatch.setattr(suggest_video.shutil, "which", lambda name: None)
    with pytest.raises(suggest_video.NoScreenRecording):
        with suggest_video.screen_recording({"left": 0, "top": 0, "width": 10, "height": 10}, tmp_path / "raw.mp4"):
            pass


def test_the_window_zoom_is_stored_as_chromes_zoom_level():
    assert real_chrome.zoom_level(1.2) == pytest.approx(1.0)
    assert real_chrome.preferences(500, 1.0)["side_panel"]["side_panel_width"] == 500


def test_the_last_video_is_kept_aside_before_a_new_one(tmp_path):
    video = tmp_path / "v.mp4"
    for text in ("first", "second"):
        video.write_text(text)
        suggest_video.keep_old(video, tmp_path / "missing.jpg")
    assert not video.exists()
    assert (tmp_path / "v.old.mp4").read_text() == "first" and (tmp_path / "v.old-2.mp4").read_text() == "second"


def test_the_name_is_job_plain_and_only_watch_in_the_gradient():
    # 12/8: the title slide drew the whole name in the gradient; the site and the panel colour only "watch"
    sa = suggest_video.store_assets
    icon = EXT / "icons" / "icon128.png"
    pages = [suggest_video.slide_html(s) for s in suggest_video.SLIDES.values()]
    pages += [sa.promo_small_html(icon), sa.promo_marquee_html(icon, icon)]
    for page in pages:
        assert "<b>jobwatch</b>" not in page and ">jobwatch<" not in page
    assert sum(sa.wordmark() in page for page in pages) >= 4  # title, turn, end, both promo tiles


def test_without_websockets_the_real_window_is_unavailable_not_broken(monkeypatch):
    # CI installs no video extra: the store-assets size test must skip there, not fail (12/8)
    monkeypatch.setattr(real_chrome.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(real_chrome.harness.BrowserUnavailable):
        with real_chrome.open_window(None, headless=True):
            pass


def test_linux_starts_chrome_without_the_sandbox_ci_blocks(monkeypatch, tmp_path):
    # CI went red on 12/8: Chrome aborted at start (code -6) on the Ubuntu runner without --no-sandbox
    monkeypatch.setattr(real_chrome.sys, "platform", "linux")
    assert "--no-sandbox" in real_chrome.chrome_args(tmp_path, tmp_path, headless=True)
    monkeypatch.setattr(real_chrome.sys, "platform", "darwin")
    assert "--no-sandbox" not in real_chrome.chrome_args(tmp_path, tmp_path, headless=True)


def test_the_film_trusts_its_own_certificate_on_the_usual_port(tmp_path):
    # 12/8: the take showed "Not Secure", a struck-through https and a port in the address bar
    pem, _key, pin = real_chrome.trusted_cert(tmp_path)
    assert pem.read_text().startswith("-----BEGIN CERTIFICATE-----") and len(pin) == 44
    args = real_chrome.chrome_args(tmp_path, tmp_path, headless=True, hosts=real_chrome.host_args(4443, pin))
    assert "--ignore-certificate-errors" not in args and f"--ignore-certificate-errors-spki-list={pin}" in args
    assert "MAP jobs.ashbyhq.com:443 127.0.0.1:4443" in next(a for a in args if a.startswith("--host-resolver"))
