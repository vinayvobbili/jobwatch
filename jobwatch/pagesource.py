"""The page's whole source in one text: static/index.html with the stylesheet and script parts it links (static/page)
put back where their links are, as <style> and <script> blocks. It is what the page was before it was split, for code
that looks something up in the page's source (the tests, scripts/, chrome-extension/tools/make_pip.py) or shows it
in a browser without the server. Standard library only, and no import from jobwatch: make_pip.py loads this file by
its path."""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

PART = re.compile(r'<script src="/page/([a-z0-9-]+\.js)"></script>'
                  r'|<link rel="stylesheet" href="/page/([a-z0-9-]+\.css)">')


def inline(html: str, folder: Path) -> str:
    """html with each /page/ part it links read from folder (static/page) and put in its place."""
    def part(m: re.Match) -> str:
        js, css = m.groups()
        text = (folder / (js or css)).read_text(encoding="utf-8")
        return f"<script>\n{text}</script>" if js else f"<style>\n{text}</style>"
    return PART.sub(part, html)


def page_source() -> str:
    """The installed page's whole source."""
    static = resources.files("jobwatch").joinpath("static")
    return inline(static.joinpath("index.html").read_text(encoding="utf-8"), Path(str(static.joinpath("page"))))


def page_file(page: Path) -> str:
    """The whole source of the page at this path (an index.html with its page/ folder beside it)."""
    return inline(page.read_text(encoding="utf-8"), page.parent / "page")


if __name__ == "__main__":  # python -m jobwatch.pagesource > page.html: the whole page, to read or diff
    print(page_source(), end="")
