"""Settings' pencil (POST /api/watchlist/open): the opener each platform uses, and who may ask. No editor opens."""

from pathlib import Path

import pytest

from jobwatch import editor
from jobwatch.web import ApiError, App

FILE = Path("/tmp/demo/jobwatch.yaml")


def test_each_platform_opens_the_file_with_its_own_opener():
    ran = []
    editor.open_file(FILE, platform="darwin", runner=ran.append)
    editor.open_file(FILE, platform="linux", runner=ran.append)
    assert ran == [["open", "-t", str(FILE)], ["xdg-open", str(FILE)]]


def test_a_test_stand_in_replaces_the_editor(monkeypatch):
    ran = []
    monkeypatch.setenv("JOBWATCH_EDITOR_CMD", "echo opened")
    editor.open_file(FILE, platform="darwin", runner=ran.append)
    assert ran == [["echo", "opened", str(FILE)]]


def test_windows_tries_the_association_then_notepad():
    ran, started = [], []
    editor.open_file(FILE, platform="win32", runner=ran.append, startfile=started.append)
    assert started == [str(FILE)] and ran == []

    def none(path):
        raise OSError("no association")
    editor.open_file(FILE, platform="win32", runner=ran.append, startfile=none)
    assert ran == [["notepad.exe", str(FILE)]]
    with pytest.raises(editor.EditorError):
        editor.open_file(FILE, platform="plan9", runner=ran.append)


def test_only_the_pages_own_origin_may_ask(tmp_path, monkeypatch):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: []\n")
    opened = []
    monkeypatch.setattr(editor, "open_file", lambda p, **kw: opened.append(p))
    app = App(path)
    for origin in ("", "http://evil.example", "http://jobwatch.localhost:9", "null"):
        with pytest.raises(ApiError):
            app.open_watchlist(origin, "jobwatch.localhost:8765")
    assert opened == []
    assert app.open_watchlist("http://jobwatch.localhost:8765", "jobwatch.localhost:8765")["opened"]
    assert opened == [path]
