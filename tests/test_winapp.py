"""jobwatch.winapp: what the Windows app's Start menu icon and startup task do. A running page gets a tab (open) or
is left alone (background); otherwise this process serves it; a launch that loses the port to another opens that
one's page. The real server, probe and browser are stood in for; CI's windows-app workflow runs the real thing."""

from pathlib import Path

import pytest

from jobwatch import winapp


class Fakes:
    def __init__(self, running=False, bind_fails=False, comes_up=True):
        self.up, self.bind_fails, self.comes_up = running, bind_fails, comes_up
        self.tabs, self.served = [], []

    def running(self, port):
        return self.up

    def serve(self, args):
        self.served.append(args)
        if self.bind_fails:
            self.up = self.comes_up
            raise OSError("address in use")

    def browse(self, url):
        self.tabs.append(url)

    def run(self, mode, tmp_path):
        return winapp.run(mode, log=tmp_path / "app.log", running=self.running, serve=self.serve,
                          browse=self.browse)


def test_open_with_a_page_running_opens_a_tab_and_starts_nothing(tmp_path):
    f = Fakes(running=True)
    assert f.run("open", tmp_path) == "tab"
    assert f.tabs == ["http://jobwatch.localhost:8765/"] and not f.served


def test_background_with_a_page_running_does_nothing(tmp_path):
    f = Fakes(running=True)
    assert f.run("background", tmp_path) == "already running"
    assert not f.tabs and not f.served


@pytest.mark.parametrize("mode, browser", [("open", True), ("background", False)])
def test_with_no_page_this_process_serves_it_logging_to_the_app_log(tmp_path, mode, browser):
    f = Fakes()
    assert f.run(mode, tmp_path) == "served"
    (args,) = f.served
    assert (args.port, args.log, args.no_browser) == (8765, Path(tmp_path / "app.log"), not browser)


def test_a_launch_that_loses_the_port_opens_the_other_launchs_page(tmp_path):
    f = Fakes(bind_fails=True)
    assert f.run("open", tmp_path) == "tab"


def test_a_port_taken_by_something_else_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(winapp, "RACE_WAIT", 0.1)
    f = Fakes(bind_fails=True, comes_up=False)
    with pytest.raises(OSError):
        f.run("open", tmp_path)


def test_an_unknown_mode_is_refused(tmp_path):
    with pytest.raises(SystemExit):
        Fakes().run("tray", tmp_path)
