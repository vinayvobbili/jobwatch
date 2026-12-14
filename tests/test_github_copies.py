"""scripts/videos/github_copies.py: the copies attached on GitHub fit its limit and never replace an original."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "videos" / "github_copies.py"


@pytest.fixture
def copies():
    spec = importlib.util.spec_from_file_location("github_copies", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_bit_rate_fits_the_limit(copies):
    seconds = 150
    total = (copies.video_kbps(seconds) + copies.AUDIO_KBPS) * 1000 * seconds / 8
    assert total < copies.LIMIT < 10_000_000


def test_a_small_video_is_copied_and_an_original_is_never_written_over(copies, tmp_path):
    source = tmp_path / "a.mp4"
    source.write_bytes(b"x" * 100)
    assert copies.copy_for_github(source, tmp_path / "out").read_bytes() == source.read_bytes()
    with pytest.raises(SystemExit):
        copies.copy_for_github(source, tmp_path)
    assert source.read_bytes() == b"x" * 100
