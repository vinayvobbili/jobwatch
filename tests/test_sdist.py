"""The sdist stays small: demo and tutorial videos are on GitHub and the home page, not in the PyPI download. Its
description, what PyPI's page shows, has thumbnails where the README on GitHub has players."""

import email
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 6 * 1024 * 1024  # the sdist was 74 MB with the site's videos in it; code, tests and docs alone are about 5 MB


def test_sdist_has_no_media_and_stays_small(tmp_path):
    pytest.importorskip("hatchling")
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    subprocess.run([sys.executable, "-m", "hatchling", "build", "-t", "sdist", "-d", str(tmp_path)],
                   cwd=ROOT, check=True, capture_output=True)
    (sdist,) = tmp_path.glob("jobwatch-*.tar.gz")
    with tarfile.open(sdist) as tar:
        names = tar.getnames()
        info = tar.extractfile(next(n for n in names if n.endswith("/PKG-INFO"))).read()
    described = email.message_from_bytes(info).get_payload(decode=True).decode("utf-8")
    assert described.count("https://youtu.be/") == 8 and "<img src=" in described
    assert "user-attachments" not in described and "<video" not in described
    assert "mcp-name: " in described and "## Get started" in described
    above = described[:described.index("<table>")]  # the videos come right after the badges and the intro
    assert "demo.gif" not in described and "## " not in above and above.count("<img") == 0
    assert described.index("/playlist?list=") < described.index("## Get started")
    shown = pytest.importorskip("readme_renderer.markdown").render(described)  # what PyPI's page is made with
    assert shown.count("<details>") == shown.count("<summary>") == 7
    assert "<table>" in shown.split("What it does</b>")[1].split("</details>")[0]  # the markdown inside one renders
    assert "**" not in shown.split("What it does</b>")[1]
    media = [n for n in names if n.endswith((".mp4", ".gif"))]
    assert not media, f"videos in the sdist: {media}"
    assert sdist.stat().st_size < LIMIT, f"sdist is {sdist.stat().st_size / 1e6:.1f} MB"
    # what a source install, the plugin and the extension builds read
    for needed in ("pyproject.toml", "README.md", "hatch_build.py", "docs/pypi-videos.html",
                   "jobwatch/static/index.html", "jobwatch/static/page/page.css", "jobwatch/static/page/core.js",
                   "chrome-extension/manifest.json",
                   "plugin/.claude-plugin/plugin.json"):
        assert any(n.endswith("/" + needed) for n in names), needed
