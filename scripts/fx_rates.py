#!/usr/bin/env python3
"""Refresh the exchange rates jobwatch ships (jobwatch/data/fx_rates.yaml) from the European Central Bank's daily
reference rates: a maintainer's step before a release, never something jobwatch does on its own.

    scripts/fx_rates.py                 # fetch today's rates and rewrite the file
    scripts/fx_rates.py --from FILE     # read a saved copy of the ECB's XML instead

The pay filter compares a posting's pay in another currency with these rates, offline, as approximate: see
jobwatch/money.py. The file keeps the ECB's figures as given (units per euro) and the day they are for.
"""

from __future__ import annotations

import argparse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ECB = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
OUT = Path(__file__).resolve().parents[1] / "jobwatch" / "data" / "fx_rates.yaml"
HEAD = """\
# Approximate exchange rates for comparing pay in different currencies (jobwatch/money.py), bundled so the pay
# filter never needs the network. Units of each currency per euro, as the European Central Bank published them.
# Refreshed with scripts/fx_rates.py. A person can set their own in filters.fx_rates.
"""


def parse(xml: str) -> tuple[str, dict[str, float]]:
    """(the day the rates are for, {currency: units per euro}) from the ECB's eurofxref XML."""
    root = ET.fromstring(xml)
    day, rates = "", {"EUR": 1.0}
    for cube in root.iter():
        if cube.tag.endswith("Cube"):
            if cube.get("time"):
                day = cube.get("time")
            if cube.get("currency") and cube.get("rate"):
                rates[cube.get("currency").upper()] = float(cube.get("rate"))
    if not day or len(rates) < 2:
        raise ValueError("no rates in that XML: is it the ECB's eurofxref-daily.xml?")
    return day, rates


def render(day: str, rates: dict[str, float]) -> str:
    lines = [HEAD, f"date: '{day}'", "source: European Central Bank euro foreign exchange reference rates", "per_euro:"]
    lines += [f"  {code}: {rate}" for code, rate in sorted(rates.items())]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="source", help="a saved copy of the ECB's XML (default: fetch it)")
    p.add_argument("--out", default=str(OUT), help=f"where to write (default: {OUT})")
    args = p.parse_args(argv)
    if args.source:
        xml = Path(args.source).read_text(encoding="utf-8")
    else:
        with urllib.request.urlopen(ECB, timeout=30) as r:
            xml = r.read().decode("utf-8")
    day, rates = parse(xml)
    Path(args.out).write_text(render(day, rates), encoding="utf-8")
    print(f"{len(rates)} currencies, rates of {day}, written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
