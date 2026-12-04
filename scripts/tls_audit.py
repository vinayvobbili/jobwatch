#!/usr/bin/env python3
"""Which hosts jobwatch's links name fail certificate checks, and whether the system's trust store (jobwatch/tls.py)
settles it: a TLS handshake per host, nothing requested.

    scripts/tls_audit.py STATE.db            # the hosts of every tracked job's links
    scripts/tls_audit.py --host careers.example.com

Each host is tried against Python's own certificate file and against the operating system's store. Only hosts where
one of the two refuses the certificate are listed. LinkedIn and Indeed are never connected to. The state file is
opened read-only.
"""

from __future__ import annotations

import argparse
import json
import socket
import sqlite3
import ssl
import sys
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import truststore

NEVER = ("linkedin.com", "indeed.com")
TIMEOUT = 10
OK, UNREACHABLE = "ok", "unreachable"


def host_of(link: str) -> str:
    """The host of an https link, "" for anything else or a site that is never connected to."""
    try:
        parts = urlsplit(link or "")
        host = (parts.hostname or "") if parts.scheme == "https" else ""
    except ValueError:
        return ""
    return "" if any(host == n or host.endswith(f".{n}") for n in NEVER) else host


def tracked_hosts(state: Path) -> dict[str, Counter]:
    """{host: how many tracked jobs link it, by status} from a jobwatch state file."""
    db = sqlite3.connect(f"{state.resolve().as_uri()}?mode=ro", uri=True)
    try:
        found: dict[str, Counter] = {}
        for data, alert, status in db.execute("SELECT data, alert_url, status FROM jobs"):
            for host in {host_of(json.loads(data).get("url")), host_of(alert)} - {""}:
                found.setdefault(host, Counter())[status] += 1
        return found
    finally:
        db.close()


def handshake(host: str, context: ssl.SSLContext) -> str:
    """OK, UNREACHABLE, or why the certificate was refused."""
    try:
        with socket.create_connection((host, 443), timeout=TIMEOUT) as raw, \
                context.wrap_socket(raw, server_hostname=host):
            return OK
    except ssl.SSLCertVerificationError as e:
        return getattr(e, "verify_message", "") or str(e)
    except (OSError, UnicodeError):
        return UNREACHABLE


def contexts() -> tuple[ssl.SSLContext, ssl.SSLContext]:
    """(Python's own, the system's)."""
    return ssl.create_default_context(), truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def audit(hosts: list[str], shake: Callable[[str, str], str] | None = None) -> list[tuple[str, str, str]]:
    """(host, what Python's own file says, what the system's store says) for each host either one refuses."""
    if shake is None:
        own, system = contexts()

        def shake(host: str, which: str) -> str:
            return handshake(host, own if which == "own" else system)

    def both(host: str) -> tuple[str, str, str]:
        return host, shake(host, "own"), shake(host, "system")
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(both, hosts))
    return [r for r in results if any(v not in (OK, UNREACHABLE) for v in r[1:])]


def report(found: list[tuple[str, str, str]], jobs: dict[str, Counter], checked: int) -> list[str]:
    fixed = [r for r in found if r[1] != OK and r[2] == OK]
    broken = [r for r in found if r[2] != OK]
    out = [f"{checked} hosts checked: {len(fixed)} refused by Python's own certificate file and accepted by the "
           f"system's store, {len(broken)} refused by the system's store"]
    sections = (("Fixed by the system's store", fixed, 1), ("Refused by the system's store", broken, 2))
    for title, rows, column in sections:
        if rows:
            out.append(f"{title}:")
        for row in sorted(rows):
            count = jobs.get(row[0], Counter())
            tracked = ", ".join(f"{n} {status}" for status, n in count.most_common())
            out.append(f"  {row[0]}  ({row[column]})" + (f"  tracked jobs: {tracked}" if tracked else ""))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("state", nargs="?", type=Path, help="a jobwatch state file: check the hosts of its jobs' links")
    p.add_argument("--host", action="append", default=[], help="a host to check (repeat for several)")
    args = p.parse_args(argv)
    if not (args.state or args.host):
        p.error("give a state file or --host")
    if args.state and not args.state.is_file():
        p.error(f"no state file at {args.state}")
    jobs = tracked_hosts(args.state) if args.state else {}
    hosts = sorted(set(jobs) | set(args.host))
    print("\n".join(report(audit(hosts), jobs, len(hosts))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
