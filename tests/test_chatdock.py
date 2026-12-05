"""The chat window is chatdock's, copied in by `chatdock vendor jobwatch/static/chatdock`: a change to it is made in
chatdock and copied again, never by hand here (the next copy would drop it)."""

import hashlib
import json
from importlib import resources

import pytest

DOCK = resources.files("jobwatch").joinpath("static", "chatdock")


@pytest.mark.smoke
def test_the_chat_window_files_are_chatdocks_as_copied():
    manifest = json.loads(DOCK.joinpath("chatdock.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "chatdock" and set(manifest["files"]) == {"chatdock.js", "chatdock.css"}
    for name, sha in manifest["files"].items():
        assert hashlib.sha256(DOCK.joinpath(name).read_bytes()).hexdigest() == sha, (
            f"{name} was edited by hand: change chatdock, then run chatdock vendor jobwatch/static/chatdock")
    page = resources.files("jobwatch").joinpath("static", "index.html").read_text(encoding="utf-8")
    assert '<script src="/chatdock/chatdock.js"></script>' in page
    assert '<link rel="stylesheet" href="/chatdock/chatdock.css">' in page
