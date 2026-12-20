"""The videos' scripts say "You review and you submit!", never the old "never applies for you"
(scripts/videos/wording.py, run by every build)."""

import sys
from pathlib import Path

VIDEOS = Path(__file__).resolve().parents[1] / "scripts" / "videos"


def load():
    sys.path.insert(0, str(VIDEOS))
    try:
        import wording
        return wording
    finally:
        sys.path.remove(str(VIDEOS))


def test_the_scripts_have_no_old_wording():
    assert load().problems() == []


def test_the_old_wording_is_found_and_the_new_is_not(tmp_path):
    wording = load()
    script = tmp_path / "story.py"
    script.write_text("a = 'It never applies for you.'\nb = 'jobwatch never does.'\nc = 'You review and you submit!'\n",
                      encoding="utf-8")
    wording.ROOT = tmp_path
    assert [h.split(":")[1] for h in wording.problems([script])] == ["1", "2"]
