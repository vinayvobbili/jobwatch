"""open_page (pagelaunch.py): the page a chat opens is the one over its own watchlist, never another program's, and
it ends with the server that started it."""

import http.server
import socket
import threading

import pytest

from jobwatch import pagelaunch
from jobwatch.web import serve


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def page(tmp_path):
    """A jobwatch page over the watchlist a.yaml (not written yet: a first run), on a port of its own."""
    server = serve(tmp_path / "a.yaml", port=0, open_browser=False, background=False)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_a_page_over_this_watchlist_is_used_and_anything_else_is_left_alone(page, tmp_path):
    port = page.server_address[1]
    assert pagelaunch.look(port, tmp_path / "a.yaml") == "same"
    assert pagelaunch.look(port, tmp_path / "b.yaml") == "other_jobwatch"
    other = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        assert pagelaunch.look(other.server_address[1], tmp_path / "a.yaml") == "busy"
    finally:
        other.shutdown()
        other.server_close()
    assert pagelaunch.look(free_port(), tmp_path / "a.yaml") == "free"


def test_open_page_starts_one_beside_another_watchlists_reuses_it_and_it_ends_with_its_starter(page, tmp_path,
                                                                                               monkeypatch):
    """A developer's page holds the first port: the chat's starts on the next, is opened again on the second call,
    and stops on its own when its lifeline (the server's pipe) closes."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("JOBWATCH_PAGE_PORT", str(page.server_address[1]))  # the page over b.yaml's watchlist
    opened = []
    launcher = pagelaunch.Launcher(opener=lambda url: opened.append(url) or True)
    mine = tmp_path / "b.yaml"
    try:
        first = launcher.open(mine)
        assert "error" not in first, first
        assert first["started"] and first["port"] != page.server_address[1]
        assert first["skipped"][0]["why"].startswith("another jobwatch page")
        again = launcher.open(mine)
        assert (again["port"], again["started"]) == (first["port"], False)
        assert opened == [first["url"]] * 2 and first["url"].startswith("http://jobwatch.localhost:")
        proc = launcher.proc
    finally:
        launcher.stop()
    assert proc.returncode == 0  # it stopped itself when stdin closed: not killed
    assert pagelaunch.look(first["port"], mine) == "free"
