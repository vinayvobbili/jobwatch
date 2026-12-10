"""The page loads: the smoke test `jobwatch deploy` runs as its safety gate (deploy.SMOKE) on the commit it is about to
deploy, so it stays quick (a second or two) and needs nothing but the code: a made-up watchlist, no network."""

from __future__ import annotations

import json
import re
import threading

from jobwatch.web import serve

from .conftest import TOKEN, request


def test_the_page_and_its_first_calls_answer(tmp_path):
    watchlist = tmp_path / "jobwatch.yaml"
    watchlist.write_text("companies:\n  - greenhouse:initech\nfetch_every: off\nstate: state.db\ncache: cache\n")
    srv = serve(watchlist, port=0, open_browser=False, token=TOKEN, background=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]
        status, body = request(port, "GET", "/")
        assert status == 200 and f'const TOKEN = "{TOKEN}"' in body.decode()
        parts = re.findall(r'"(/page/[a-z0-9-]+\.(?:js|css)\?v=\w+)"', body.decode())
        assert len(parts) > 2  # the stylesheet and the script's parts: one missing from the package is a blank page
        for part in parts:
            assert request(port, "GET", part)[0] == 200, part
        status, body = request(port, "GET", "/api/settings", headers={"X-Jobwatch-Token": TOKEN})
        assert status == 200 and json.loads(body)["companies"]
        status, body = request(port, "GET", "/api/digest?part=list", headers={"X-Jobwatch-Token": TOKEN})
        assert status == 200
    finally:
        srv.shutdown()
        srv.server_close()
