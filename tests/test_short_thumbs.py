"""The Shorts' thumbnails (scripts/videos/short_thumbs.py): every Short has one with a short title and a picture that
exists, the wording rules hold, and one is drawn to a 1080 x 1920 JPEG."""

import sys
from pathlib import Path

import pytest

VIDEOS = Path(__file__).resolve().parents[1] / "scripts" / "videos"


@pytest.fixture
def thumbs():
    pytest.importorskip("playwright")
    pytest.importorskip("slidecast")  # short_art needs the video extra: not in CI's environment
    sys.path.insert(0, str(VIDEOS))
    try:
        import short_thumb
        import short_thumb_heroes
        import short_thumbs

        yield short_thumbs, short_thumb, short_thumb_heroes
    finally:
        sys.path.remove(str(VIDEOS))


def test_every_short_has_a_short_title_and_a_picture_that_exists(thumbs):
    short_thumbs, _, heroes = thumbs
    assert len(short_thumbs.THUMBS) >= 10
    for slug, thumb in short_thumbs.THUMBS.items():
        assert len(" ".join(thumb.title).split()) <= 4, slug
        assert thumb.hero == "chat" or thumb.hero in heroes.HEROES, slug
        text = " ".join([*thumb.title, *thumb.under, thumb.question]).lower()
        assert "jw" not in text.split() and "never" not in text, slug


def test_a_named_thumbnail_is_drawn_as_a_portrait_jpeg(thumbs, tmp_path):
    short_thumbs, _, _ = thumbs
    short_thumbs.main(["referrals", "--out", str(tmp_path)])
    from PIL import Image

    with Image.open(tmp_path / "jobwatch-short-08-referrals_thumbnail.jpg") as image:
        assert image.size == (1080, 1920)
    assert [p.name for p in tmp_path.iterdir()] == ["jobwatch-short-08-referrals_thumbnail.jpg"]
