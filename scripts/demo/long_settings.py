"""Seed the demo with long lists everywhere in Settings, to check each sub-page's layout at the scale a seasoned search
reaches: 80 companies, 24 job titles, 64 words left out of titles with several rule cards beside them, long lists of
posting words, companies, places, keywords and warnings. Look at the top, middle and bottom of each sub-page.

    python scripts/demo/long_settings.py -o /tmp/long-settings
    jobwatch -c /tmp/long-settings/jobwatch.yaml ui --port 8899 --no-browser --no-band

Made-up companies and words only."""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from jobwatch.demo.seed import seed

SOURCES = ["greenhouse", "lever", "ashby", "workable"]
NAMES = ["Acme", "Globex", "Initech", "Umbrella", "Hooli", "Vandelay", "Stark Pines", "Wonka Works", "Tyrell Labs",
         "Cyberdyne Farms", "Soylent Mills", "Massive Dynamic", "Oscorp Gardens", "Pied Piper", "Aperture Bakery",
         "Gringotts Ledger", "Monarch Tiles", "Duff Brewing", "Krusty Foods", "Sterling Cooper"]
COMPANIES = [{"source": SOURCES[i % len(SOURCES)],
              "board": f"{NAMES[i % len(NAMES)].lower().replace(' ', '')}{i // 20 or ''}",
              "name": f"{NAMES[i % len(NAMES)]}{' ' + str(i // 20 + 1) if i >= 20 else ''}"} for i in range(80)]
TITLE_WORDS = ["engineer", "architect", "developer", "platform engineer", "data engineer", "site reliability",
               "security engineer", "cloud architect", "ml engineer", "ai engineer", "backend engineer",
               "infrastructure engineer", "devops", "solutions architect", "staff engineer", "principal engineer",
               "tech lead", "engineering lead", "applied scientist", "research engineer", "integration engineer",
               "automation engineer", "systems engineer", "software craftsperson"]
EXCLUDE_WORDS = ["intern", "internship", "new grad", "junior", "associate", "apprentice", "I", "II", r"technician\w*",
                 "hardware", "mechanical", "electrical", "firmware", "embedded", "silicon", "asic", "rf",
                 "manufacturing", "robotics", "thermal", r"network engineer\w*", "network assurance",
                 r"network architect\w*", "ios", "android", "mobile", "front-end|front end|frontend", "designer",
                 r"recruit\w*", "sales", "account", "test engineer", "qa", "quality", "offensive security",
                 r"red team\w*", r"penetration test\w*", "payroll", "warehouse", "driver", "nurse", "teacher",
                 "cashier", "clerk", "counsel", "lecturer", "adjunct", "faculty", "barista", "chef", "pilot",
                 "plumber", "welder", "carpenter", "electrician", "dispatcher", "receptionist", "concierge", "tutor",
                 "coach", "photographer", "translator", "auditor", "actuary", "underwriter"]
# rule cards: "has these, unless it has those", one the words can't say (a look-behind), and a long one
RULES = [r"^(?!.*\b(engineer\w*|engineering|technolog\w*|ai|genai|ml|machine learning|security|cyber\w*|automation"
         r"|architect\w*|data|platform|software|cloud|infrastructure|devsecops|detection|threat)\b)"
         r".*\b(director|principal|head of|leader)\b",
         r"(?<![a-z])socs?\b",
         r"^(?!.*\b(sr|senior|principal|staff|lead|III)\b).*\bsoftware dev\w* engineer\b",
         r"^(?!.*\b(remote|hybrid)\b).*\b(onsite only|on-site only|in office)\b"]
EXCLUDE_TEXT = ["security clearance", "top secret", "ts/sci", "polygraph", "must relocate", "100% travel",
                "commission only", "unpaid", "volunteer", "cold calling", "door to door", "quota carrying",
                "night shift", "weekend shifts", "on-call 24/7", "lift 50 pounds", "valid driver's license",
                "cdl", "forklift", "us citizens only"]
EXCLUDE_COMPANIES = [f"Nadir Holdings {i}" for i in range(1, 31)]
LOCATIONS = ["remote", "Boulder, CO", "Denver, CO", "Austin, TX", "Portland, OR", "Madison, WI", "Eugene, OR",
             "Columbus, OH", "Salt Lake City, UT", "Minneapolis, MN", "Pittsburgh, PA", "Tucson, AZ"]
KEYWORDS = {w: (i % 3) + 1 for i, w in enumerate(
    ["Python", "LLM", "RAG", "agents", "Kubernetes", "Terraform", "AWS", "GCP", "Azure", "Go", "Rust", "TypeScript",
     "SQL", "Spark", "Kafka", "Airflow", "dbt", "DuckDB", "PostgreSQL", "Redis", "gRPC", "GraphQL", "containers",
     "CI/CD", "observability", "OpenTelemetry", "SRE", "incident response", "threat detection", "SIEM", "SOAR",
     "zero trust", "IAM", "vector search", "evaluation", "fine-tuning", "prompt engineering", "MLOps", "ray",
     "pytorch"])}
FLAGS = {f"warning phrase {i}": f"A made-up reason number {i} why this phrase matters on a queued job."
         for i in range(1, 13)}


def write(out: Path) -> Path:
    """The demo watchlist in `out` with every Settings list made long."""
    path = seed(out)
    data = yaml.safe_load(path.read_text())
    data["companies"] = COMPANIES
    f = data["filters"]
    f.update(titles=TITLE_WORDS, exclude_titles=EXCLUDE_WORDS + RULES, exclude_text=EXCLUDE_TEXT,
             exclude_companies=EXCLUDE_COMPANIES, locations=LOCATIONS, nearby_offices=[n for n in NAMES[:12]],
             exclude_departments=["sales", "recruiting", "facilities", "legal", "finance", "marketing"], flags=FLAGS,
             home_state="CO")
    data["keywords"] = KEYWORDS
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=10_000))
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, required=True, help="the demo's folder (made or replaced)")
    print(f"Demo watchlist: {write(ap.parse_args().out)}")


if __name__ == "__main__":
    main()
