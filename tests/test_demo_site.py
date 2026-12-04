"""The extension harness's stand-in boards (chrome-extension/tools/harness.py): the https one answers while another
connection to it sits silent, as the ones a browser opens ahead do."""

import socket
import ssl
import sys
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "chrome-extension" / "tools"))

from harness import BrowserUnavailable, demo_site


def test_a_silent_connection_does_not_hold_up_the_https_boards():
    trusting = ssl.create_default_context()
    trusting.check_hostname, trusting.verify_mode = False, ssl.CERT_NONE  # its certificate is self-signed
    try:
        with demo_site() as (_, secure), socket.create_connection(("127.0.0.1", secure), timeout=5):
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                                 urllib.request.HTTPSHandler(context=trusting))
            with opener.open(f"https://127.0.0.1:{secure}/initech/4f1c9a/application", timeout=5) as page:
                assert page.status == 200
    except BrowserUnavailable as e:
        pytest.skip(str(e))
