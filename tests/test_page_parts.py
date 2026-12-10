"""The page's stylesheet and script parts (static/page): served from that folder alone, with their content types and
the page's own refusals, and kept by the browser only at the version the page that links them was built with."""

from __future__ import annotations

import re
from importlib import resources

from jobwatch import REHEARSE_HOST
from jobwatch.pagesource import page_source

from .conftest import request

PARTS = resources.files("jobwatch").joinpath("static", "page")


def links(port) -> dict[str, str]:
    """name: version, for each part the served page links, in its order."""
    status, body = request(port, "GET", "/")
    assert status == 200
    return dict(re.findall(r'"/page/([a-z0-9-]+\.(?:js|css))\?v=(\w+)"', body.decode()))


def test_every_part_is_linked_with_its_version_and_kept_only_at_it(server):
    linked = links(server)
    assert set(linked) == {p.name for p in PARTS.iterdir() if p.name.endswith((".js", ".css"))}
    for name, version in linked.items():
        status, body, headers = request(server, "GET", f"/page/{name}?v={version}", with_headers=True)
        assert status == 200 and body == PARTS.joinpath(name).read_bytes(), name
        kind = "text/css" if name.endswith(".css") else "text/javascript"
        assert headers["Content-Type"] == f"{kind}; charset=utf-8"
        assert headers["Cache-Control"] == "private, max-age=31536000, immutable"
        assert headers["X-Content-Type-Options"] == "nosniff" and headers["X-Frame-Options"] == "DENY"
    # An address from a page of another version (or none) gets today's file, never kept: the next page's links differ.
    for asked in ("/page/core.js", "/page/core.js?v=0123456789abcdef"):
        status, _, headers = request(server, "GET", asked, with_headers=True)
        assert status == 200 and headers["Cache-Control"] == "no-store", asked


def test_nothing_else_is_served_from_there(server):
    for path in ("/page/", "/page/index.html", "/page/../web.py", "/page/..%2Fweb.py", "/page/%2e%2e/web.py",
                 "/page/missing.js", "/page/sub/core.js", "/page/CORE.JS", "/page/core.js/", "/page/.core.js"):
        assert request(server, "GET", path)[0] == 404, path
    assert request(server, "POST", "/page/core.js", {})[0] != 200
    assert request(server, "GET", "/page/core.js", host="evil.example")[0] == 403
    assert request(server, "GET", "/page/core.js", host=f"{REHEARSE_HOST}:{server}")[0] == 404


def test_the_whole_source_puts_each_part_where_its_link_was():
    source = page_source()
    assert not re.search(r'="/page/', source)  # every link was replaced by its file
    assert source.index("function h(tag, attrs") < source.index("function renderToday(") < source.index("</body>")
