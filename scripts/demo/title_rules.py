"""Seed the demo with a long set of title rules, to see Settings' Job titles card at the scale a seasoned search
reaches: six rules of about forty words each, most of the words they leave out written into every rule again.

    python scripts/demo/title_rules.py -o /tmp/title-rules
    jobwatch -c /tmp/title-rules/jobwatch.yaml ui --port 8899 --no-browser --no-band

Made-up rules and titles only. TITLES are titles to paste into the card's "Try a title" box."""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from jobwatch.demo.seed import seed

# Words every rule leaves out (a title with one never shows), then each rule's own extra ones.
SHARED = ["sales", "marketing", r"recruit\w*", "designer", "support", "trainee", "apprentice", "payroll", "warehouse",
          "driver", "nurse", "teacher", "cashier", r"intern\w*", "junior", "jr", "entry", "new grad", "scientist",
          "researcher", "counsel", "lecturer", "adjunct", "faculty", r"technician\w*", "clerk"]
LEVEL = r"senior|sr\.?|staff|principal|lead|distinguished"


def rule(own_out: list[str], also: list[str], has: str) -> str:
    """^(?!.*\\b(none of)\\b)(?=...)... .*\\b(has)\\b: a title with `has`, one of each `also`, none of the words out."""
    out = "|".join(SHARED + own_out)
    return rf"^(?!.*\b({out})\b)" + "".join(f"(?=.*{a})" for a in also) + rf".*\b({has})\b"


RULES = [
    rule(["manager", "owner"], [rf"\b({LEVEL})\b", r"\b(data|analytics|etl|streaming|lakehouse|warehousing)\b"],
         r"engineer\w*|architect\w*"),
    rule(["manager", "help desk", "desktop"],
         [rf"\b({LEVEL})\b", r"\b(platform|cloud|infra\w*|kubernetes|devops|sre)\b"],
         r"engineer\w*|architect\w*|developer"),
    rule(["manager", "owner", "test"],
         [r"\b(staff|principal|distinguished|fellow)\b", r"(robot\w*|autonom\w*|perception|controls)"],
         r"engineer\w*"),
    rule(["analyst", "manager", "collections", "teller"],
         [rf"\b({LEVEL})\b", r"\b(payments?|billing|fintech|ledger|risk)\b"],
         r"engineer\w*|developer"),
    rule(["coordinator", "assistant"], [r"\b(engineering|platform|data|infrastructure|technology)\b"],
         r"head of|director|vp|vice president"),
    rule(["artist", "producer", "qa", "tester", "manager"],
         [rf"\b({LEVEL})\b", r"\b(game\w*|graphics|rendering|engine|shader\w*)\b"],
         r"engineer\w*|programmer|developer"),
]
EXCLUDE_TITLES = [r"\b(contract|temporary)\b"]
# Titles to try in the card's "Try a title" box: shown, hidden by a shared word, hidden by a rule's own word, no rule.
TITLES = ["Staff Data Engineer", "Staff Applied Robotics Scientist", "Senior Payments Analyst Engineer",
          "Office Coordinator"]


def write(out: Path) -> Path:
    """The demo watchlist in `out` with RULES as its job titles."""
    path = seed(out)
    data = yaml.safe_load(path.read_text())
    data["filters"]["titles"] = RULES
    data["filters"]["exclude_titles"] = EXCLUDE_TITLES
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=10_000))
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, required=True, help="the demo's folder (made or replaced)")
    print(f"Demo watchlist: {write(ap.parse_args().out)}")


if __name__ == "__main__":
    main()
