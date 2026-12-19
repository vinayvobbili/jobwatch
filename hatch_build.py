"""PyPI's project page can't show the players GitHub shows in README.md, so the package's description swaps them for
docs/pypi-videos.html, thumbnails that link to YouTube. Hatchling calls this through pyproject.toml's metadata hook.
"""

from pathlib import Path

from hatchling.metadata.plugin.interface import MetadataHookInterface

START, END = "<!-- videos -->", "<!-- /videos -->"


class ReadmeHook(MetadataHookInterface):
    def update(self, metadata: dict) -> None:
        root = Path(self.root)
        readme = (root / "README.md").read_text(encoding="utf-8")
        head, start, rest = readme.partition(START)
        _, end, tail = rest.partition(END)
        if not (start and end):
            raise ValueError(f"README.md: no {START} ... {END} block")
        videos = (root / "docs" / "pypi-videos.html").read_text(encoding="utf-8").strip()
        metadata["readme"] = {"content-type": "text/markdown", "text": head + videos + tail}
