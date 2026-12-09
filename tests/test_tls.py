"""HTTPS is verified against the operating system's trust store (jobwatch/tls.py), with verification still on; and
scripts/tls_audit.py, which says which hosts that settles."""

import importlib.util
import json
import shutil
import socket
import sqlite3
import ssl
import subprocess
import threading
import urllib.request
from collections import Counter
from pathlib import Path

import pytest
import truststore

from jobwatch import cli, mcp_server, sources, tls

SCRIPT = Path(__file__).parent.parent / "scripts" / "tls_audit.py"
spec = importlib.util.spec_from_file_location("tls_audit", SCRIPT)
tls_audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tls_audit)


@pytest.fixture
def plain_ssl():
    """ssl as Python ships it, before and after."""
    truststore.extract_from_ssl()
    yield
    truststore.extract_from_ssl()


def test_the_command_line_and_the_mcp_server_use_the_system_store(plain_ssl, monkeypatch, capsys):
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert ssl.SSLContext is truststore.SSLContext
    context = ssl.create_default_context()  # what urllib, http.client and imaplib make
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    truststore.extract_from_ssl()
    monkeypatch.setattr(mcp_server.server, "run", lambda: None)
    mcp_server.main()
    assert ssl.SSLContext is truststore.SSLContext


def test_the_boards_are_read_with_the_system_store_too(plain_ssl):
    """The opener keeps the context it was made with: made at import, it was Python's own."""
    sources._opener.cache_clear()
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    https = next(h for h in sources._opener().handlers if isinstance(h, urllib.request.HTTPSHandler))
    # Python 3.11's handler keeps none and makes one at each connection (after the injection, so the system's)
    assert https._context is None or isinstance(https._context, truststore.SSLContext)
    sources._opener.cache_clear()


def _openssl(folder: Path, *args: str):
    subprocess.run(["openssl", *args], cwd=folder, check=True, capture_output=True)


@pytest.fixture
def own_ca(tmp_path):
    """A made-up certificate authority and a server on this computer with a certificate it signed."""
    if not shutil.which("openssl"):
        pytest.skip("needs the openssl program")
    (tmp_path / "ca.cnf").write_text(
        "[req]\ndistinguished_name=dn\n[dn]\n[ca]\nbasicConstraints=critical,CA:TRUE\n"
        "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n[leaf]\nbasicConstraints=CA:FALSE\n"
        "keyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n"
        "subjectAltName=DNS:localhost\nauthorityKeyIdentifier=keyid\n", encoding="utf-8")
    _openssl(tmp_path, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem",
             "-days", "30", "-subj", "/CN=Initech Test Root", "-config", "ca.cnf", "-extensions", "ca")
    _openssl(tmp_path, "req", "-newkey", "rsa:2048", "-nodes", "-keyout", "leaf.key", "-out", "leaf.csr",
             "-subj", "/CN=localhost", "-config", "ca.cnf")
    _openssl(tmp_path, "x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial",
             "-out", "leaf.pem", "-days", "30", "-extfile", "ca.cnf", "-extensions", "leaf")
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(tmp_path / "leaf.pem", tmp_path / "leaf.key")
    listener = socket.create_server(("127.0.0.1", 0))

    def serve():
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            try:
                with server.wrap_socket(conn, server_side=True) as s:
                    s.recv(1)
            except OSError:
                pass
    threading.Thread(target=serve, daemon=True).start()
    yield tmp_path / "ca.pem", listener.getsockname()[1]
    listener.close()


def _connect(port: int):
    context = ssl.create_default_context()
    with socket.create_connection(("127.0.0.1", port), timeout=10) as raw, \
            context.wrap_socket(raw, server_hostname="localhost") as s:
        return s.version()


def test_an_unknown_authority_is_refused_and_ssl_cert_file_still_adds_one(plain_ssl, own_ca, monkeypatch):
    ca, port = own_ca
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    tls.use_system_trust()
    with pytest.raises(ssl.SSLCertVerificationError):
        _connect(port)
    monkeypatch.setenv("SSL_CERT_FILE", str(ca))
    assert _connect(port).startswith("TLS")


def test_the_audit_reads_a_state_files_link_hosts(tmp_path):
    state = tmp_path / "state.db"
    db = sqlite3.connect(state)
    db.execute("CREATE TABLE jobs (data TEXT, alert_url TEXT, status TEXT)")
    rows = [("https://careers.initech.com/job/1", None, "new"),
            ("https://careers.initech.com/job/2", "https://www.linkedin.com/jobs/view/3", "queued"),
            ("http://plain.example.com/", "https://jobs.globex.com/x", "new"), ("", None, "new")]
    db.executemany("INSERT INTO jobs VALUES (?,?,?)", [(json.dumps({"url": u}), a, s) for u, a, s in rows])
    db.commit()
    db.close()
    assert tls_audit.tracked_hosts(state) == {"careers.initech.com": Counter(new=1, queued=1),
                                              "jobs.globex.com": Counter(new=1)}
    assert tls_audit.host_of("https://uk.indeed.com/viewjob") == ""


def test_the_audit_lists_only_hosts_a_store_refuses():
    says = {("a.example.com", "own"): "unable to get local issuer certificate",
            ("c.example.com", "own"): "certificate has expired",
            ("c.example.com", "system"): "certificate has expired", ("d.example.com", "own"): "unreachable",
            ("d.example.com", "system"): "unreachable"}
    found = tls_audit.audit([f"{x}.example.com" for x in "abcd"], lambda h, w: says.get((h, w), "ok"))
    assert [r[0] for r in found] == ["a.example.com", "c.example.com"]
    out = tls_audit.report(found, {"a.example.com": Counter(new=2)}, 4)
    assert out[0].startswith("4 hosts checked: 1 refused by Python's own") and "1 refused by the system's" in out[0]
    assert "  a.example.com  (unable to get local issuer certificate)  tracked jobs: 2 new" in out
    assert "  c.example.com  (certificate has expired)" in out
