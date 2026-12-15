"""The update notice (updatecheck.py): PyPI's JSON page and GitHub's releases, as fakes; version order, the once-a-day
cache, silence on failure, the off switch, and the config setting."""

import json

import pytest

from jobwatch import config, updatecheck

DAY = updatecheck.EVERY
PYPI = {"info": {"version": "0.17.0", "summary": "Initech's job tracker"}, "releases": {}}
RELEASES = [
    {"tag_name": "v0.17.0", "body": "- Globex board support", "draft": False, "prerelease": False},
    {"tag_name": "v0.16.5", "body": "- Umbrella fix", "draft": False, "prerelease": False},
    {"tag_name": "v0.18.0rc1", "body": "- not out yet", "draft": False, "prerelease": True},
    {"tag_name": "v0.16.0", "body": "- what you already have", "draft": False, "prerelease": False},
]


class Web:
    """A fake of the two requests, counting them."""

    def __init__(self, pypi=PYPI, releases=RELEASES, fail=False):
        self.pypi, self.releases, self.fail, self.urls = pypi, releases, fail, []

    def __call__(self, url):
        self.urls.append(url)
        if self.fail:
            raise OSError("offline")
        return self.pypi if url == updatecheck.PYPI_URL else self.releases


@pytest.mark.parametrize("latest, installed, newer", [
    ("0.17.0", "0.16.0", True), ("0.16.10", "0.16.9", True), ("0.16.0", "0.16.0", False),
    ("0.15.9", "0.16.0", False), ("1.0", "0.99.9", True), ("v0.17.0", "0.16.0", True),
    ("0.17.0rc1", "0.16.0", True), ("", "0.16.0", False), ("junk", "0.16.0", False),
])
def test_version_order(latest, installed, newer):
    assert updatecheck.is_newer(latest, installed) is newer


def test_a_newer_release_comes_with_the_notes_since_the_installed_one(tmp_path):
    web = Web()
    got = updatecheck.status(tmp_path, installed="0.16.0", now=1000, fetch=web)
    assert got["newer"] and got["latest"] == "0.17.0"
    assert [n["version"] for n in got["notes"]] == ["0.17.0", "0.16.5"]  # not the one installed, not a pre-release
    assert web.urls == [updatecheck.PYPI_URL, updatecheck.RELEASES_URL]


def test_a_day_is_one_look_and_the_next_day_another(tmp_path):
    web = Web()
    updatecheck.status(tmp_path, installed="0.16.0", now=1000, fetch=web)
    again = updatecheck.status(tmp_path, installed="0.16.0", now=1000 + DAY - 1, fetch=web)
    assert len(web.urls) == 2 and again["newer"] and len(again["notes"]) == 2  # served from the file
    updatecheck.status(tmp_path, installed="0.16.0", now=1000 + DAY, fetch=web)
    assert web.urls.count(updatecheck.PYPI_URL) == 2
    assert web.urls.count(updatecheck.RELEASES_URL) == 2 - 1  # the notes for 0.17.0 are kept


def test_up_to_date_fetches_no_notes(tmp_path):
    web = Web()
    got = updatecheck.status(tmp_path, installed="0.17.0", now=1000, fetch=web)
    assert not got["newer"] and got["notes"] == [] and web.urls == [updatecheck.PYPI_URL]


def test_any_failure_is_silent_and_retried_within_the_hour(tmp_path):
    web = Web(fail=True)
    got = updatecheck.status(tmp_path, installed="0.16.0", now=1000, fetch=web)
    assert got["latest"] == "" and not got["newer"]
    updatecheck.status(tmp_path, installed="0.16.0", now=1000 + 60, fetch=web)
    assert len(web.urls) == 1  # not again at once
    updatecheck.status(tmp_path, installed="0.16.0", now=1000 + updatecheck.RETRY, fetch=web)
    assert len(web.urls) == 2


def test_a_failed_look_keeps_what_was_known(tmp_path):
    updatecheck.status(tmp_path, installed="0.16.0", now=1000, fetch=Web())
    got = updatecheck.status(tmp_path, installed="0.16.0", now=1000 + DAY, fetch=Web(fail=True))
    assert got["newer"] and got["latest"] == "0.17.0"


def test_notes_failing_still_shows_the_notice(tmp_path):
    def web(url):
        if url == updatecheck.PYPI_URL:
            return PYPI
        raise OSError("rate limited")
    got = updatecheck.status(tmp_path, installed="0.16.0", now=1000, fetch=web)
    assert got["newer"] and got["notes"] == []


@pytest.mark.parametrize("payload", [None, [], {"info": None}, {"info": {"version": 5}}, {"info": {"version": "x"}}])
def test_a_page_not_shaped_like_pypis_says_nothing(tmp_path, payload):
    got = updatecheck.status(tmp_path, installed="0.16.0", now=1000, fetch=Web(pypi=payload))
    assert got["latest"] == "" and not got["newer"]


def test_off_fetches_nothing(tmp_path):
    web = Web()
    got = updatecheck.status(tmp_path, enabled=False, installed="0.16.0", now=1000, fetch=web)
    assert not got["enabled"] and not got["newer"] and web.urls == []
    assert not (tmp_path / updatecheck.CACHE_FILE).exists()


def test_the_requests_carry_nothing_about_the_person(monkeypatch):
    seen = []

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=-1): return b"{}"

    monkeypatch.setattr(updatecheck.sources, "_urlopen", lambda req, timeout: seen.append((req, timeout)) or Reply())
    updatecheck._get_json(updatecheck.PYPI_URL)
    req, timeout = seen[0]
    assert req.data is None and timeout <= 5
    assert {k.lower() for k in req.headers} <= {"user-agent", "accept"}
    assert "jobwatch-update-check" == req.get_header("User-agent")


def test_the_hook_file_stands_in_for_the_web_even_when_off(tmp_path):
    (tmp_path / updatecheck.FAKE_FILE).write_text(json.dumps(
        {"latest": "9.9.9", "notes": [{"version": "9.9.9", "body": "- Soylent"}]}), encoding="utf-8")
    web = Web()
    got = updatecheck.status(tmp_path, enabled=False, installed="0.16.0", fetch=web)
    assert got["newer"] and got["notes"][0]["body"] == "- Soylent" and web.urls == []


def test_doctor_line(tmp_path):
    line = updatecheck.doctor_line(updatecheck.status(tmp_path, installed="0.16.0", now=1, fetch=Web()))
    assert "installed 0.16.0, latest 0.17.0, an update exists" in line
    assert "up to date" in updatecheck.doctor_line(updatecheck.status(tmp_path, installed="0.17.0", now=1, fetch=Web()))
    assert "latest unknown" in updatecheck.doctor_line(
        updatecheck.status(tmp_path / "x", installed="0.16.0", now=1, fetch=Web(fail=True)))
    assert "check is off" in updatecheck.doctor_line(updatecheck.status(tmp_path, enabled=False))


@pytest.mark.parametrize("role, enabled", [("", True), ("prod", False), ("dev", False)])
def test_the_git_deployed_pages_never_check(watchlist, monkeypatch, role, enabled):
    from jobwatch import web
    asked = []
    monkeypatch.setattr(updatecheck, "_get_json", lambda url, timeout=0: asked.append(url) or PYPI)
    got = web.App(watchlist, role=role).get_update({})
    assert got["enabled"] is enabled and bool(asked) is enabled


def test_the_setting_is_on_by_default_and_checked(watchlist, tmp_path):
    assert config.load(watchlist).updates.check is True
    cases = (("updates: {check: false}", False), ("updates: {check: maybe}", None), ("updates: {often: 1}", None))
    for text, ok in cases:
        path = tmp_path / "off.yaml"
        path.write_text(watchlist.read_text() + "\n" + text + "\n")
        if ok is None:
            with pytest.raises(config.ConfigError):
                config.load(path)
        else:
            assert config.load(path).updates.check is ok
