import pytest
import yaml

from jobwatch import config
from jobwatch.web import App

WATCHLIST = """\
# my search
filters:
  locations: [remote, Boulder]
  max_age_days: 30   # alerts older than this stay out of Today
  min_fit: 60

companies:
  - greenhouse:initech
  - source: workday
    board: globex.wd5/Careers
    name: Globex
    search_words: [security, platform]
    words_only: true   # only the words' own results

state: state.db
cache: cache
"""


@pytest.fixture
def listed(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text(WATCHLIST, encoding="utf-8")
    return path, App(path)


def test_changing_the_age_limit_keeps_words_only_and_every_comment(listed):
    """Settings sends back the companies it read: a save must not drop a board's words_only, its search words, or
    the file's own comments (max_age_days is changed, nothing else)."""
    path, app = listed
    page = app.get_settings({})
    app.post_settings({"companies": page["companies"], "filters": {**page["filters"], "max_age_days": 45}})
    text = path.read_text(encoding="utf-8")
    raw = yaml.safe_load(text)
    assert raw["filters"] == {"locations": ["remote", "Boulder"], "max_age_days": 45, "min_fit": 60}
    globex = raw["companies"][1]
    assert globex["words_only"] is True and globex["search_words"] == ["security", "platform"]
    assert raw["state"] == "state.db"
    assert "# my search" in text and "# only the words' own results" in text
    assert config.load(path).filters.max_age_days == 45


def test_a_blank_age_limit_means_no_limit(listed):
    path, app = listed
    page = app.get_settings({})
    filters = {k: v for k, v in page["filters"].items() if k != "max_age_days"}
    app.post_settings({"companies": page["companies"], "filters": filters})
    assert "max_age_days" not in yaml.safe_load(path.read_text(encoding="utf-8"))["filters"]
    assert config.load(path).filters.max_age_days is None


@pytest.mark.parametrize("bad", [0, -5, 366, 2.5, "soon", True])
def test_an_age_limit_outside_1_to_365_is_refused_and_the_file_is_left_alone(listed, bad):
    path, app = listed
    before = path.read_text(encoding="utf-8")
    with pytest.raises(config.ConfigError, match="max_age_days"):
        app.post_settings({"filters": {"max_age_days": bad}})
    assert path.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("ok", [1, "30", 365])
def test_whole_days_from_1_to_365_are_accepted(listed, ok):
    path, app = listed
    app.post_settings({"filters": {"max_age_days": ok}})
    assert config.load(path).filters.max_age_days == int(ok)
