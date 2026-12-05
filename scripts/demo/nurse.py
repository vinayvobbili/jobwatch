"""Seed a nurse's search: the demo for people outside software. Marisol Quenby, RN, in Maplewick, OR, and every
employer, job, person and figure here are made up.

    python scripts/demo/nurse.py -o scripts/demo/out/nurse
    jobwatch -c scripts/demo/out/nurse/jobwatch.yaml ui --port 8899 --no-browser

Like seed.py (whose folder rules it keeps): everything lives in that folder, nothing reads or writes your own
watchlist, and nothing reaches the network.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import shutil
from datetime import date, timedelta
from pathlib import Path

from jobwatch import config, logos
from jobwatch.score import resume_id
from jobwatch.store import Store

_spec = importlib.util.spec_from_file_location("demo_seed", Path(__file__).resolve().parent / "seed.py")
seed_demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed_demo)

OUT = Path(__file__).resolve().parent / "out" / "nurse"
TOWN = "Maplewick, OR, United States"

WATCHLIST = """\
# jobwatch DEMO watchlist: a nurse's search, made-up employers only.
companies:
  - {source: workday, board: fernhollow.wd5/Careers, name: Fernhollow Regional Health}
  - {source: icims, board: quillbrook, name: Quillbrook Children's Hospital}
  - {source: greenhouse, board: pemberlane, name: Pemberlane Home Health}
  - {source: lever, board: tansycreek, name: Tansy Creek Clinics}
filters:
  titles: ["nurse", "\\\\b(?:RN)\\\\b"]
  exclude_titles: ["travel", "director", "assistant"]
  locations: ["remote", "Maplewick"]
  remote_country: US
  min_salary: 78000
  max_age_days: 30
keywords:
  ICU: 3
  telemetry: 2
  BLS: 1
  ACLS: 2
  patient education: 1
resume: resume.txt
scoring:
  backend: local
  auto: false
display:
  today_defaults: {posted: 14}
fetch_every: off   # the page checks no board by itself: nothing here reaches the web
connections: connections/Connections.csv
state: state/state.db
cache: cache
"""

RESUME = """\
Marisol Quenby, RN, BSN
Registered Nurse, Maplewick, OR

- 7 years of bedside nursing: 4 in a medical-surgical unit, 3 in a step-down unit with telemetry.
- Cared for 4 to 5 patients a shift; charge nurse on nights two shifts a week.
- Precepted 9 new graduate nurses through their first twelve weeks.
- Led a unit project on bedside shift report that cut missed follow-ups.
- Taught patients and families discharge plans, wound care and new medicines.
- Licensed RN (Oregon). BLS and ACLS current. BSN.
"""


def _job(source, board, name, id_, title, where, lo, hi, age, desc, dept="Nursing"):
    return seed_demo.job(source, board, name, id_, title, [where], lo, hi, age, desc, dept)


STEPDOWN = seed_demo.posting(
    "Fernhollow's cardiac step-down unit cares for patients moving out of intensive care.",
    ["Care for 3 to 4 telemetry patients a shift", "Read rhythm strips and act on changes",
     "Teach patients and families before discharge"],
    ["Active RN license", "2+ years of acute care nursing", "Telemetry experience", "BLS and ACLS"],
    ["BSN", "Charge nurse experience"])
ICU = seed_demo.posting(
    "Fernhollow's 16-bed ICU is adding night-shift nurses.",
    ["Care for critically ill adults", "Manage ventilators and drips with the care team"],
    ["Active RN license", "2+ years of ICU nursing", "ACLS"], ["CCRN certification"])
PEDS = seed_demo.posting(
    "Quillbrook is a children's hospital with a family-centered inpatient floor.",
    ["Care for children and support their families", "Coordinate discharge with community providers"],
    ["Active RN license", "1+ year of inpatient nursing", "BLS"], ["PALS certification", "Pediatric experience"])
HOME = seed_demo.posting(
    "Pemberlane nurses visit patients at home across the valley.",
    ["Plan and make home visits", "Teach wound care and new medicines", "Document the same day"],
    ["Active RN license", "2+ years of nursing", "A valid driver's license"], ["Home health experience"])
TRIAGE = seed_demo.posting(
    "Tansy Creek's nurse line answers patients' calls from home.",
    ["Triage symptoms by phone with written protocols", "Book follow-ups and educate callers"],
    ["Active RN license", "3+ years of bedside nursing", "A quiet place to work"], ["Compact license"])
EDUCATOR = seed_demo.posting(
    "Quillbrook's education team helps new nurses find their feet.",
    ["Run orientation for new graduate nurses", "Coach preceptors on the units"],
    ["Active RN license", "BSN", "5+ years of nursing", "Experience precepting"], ["Master's in nursing education"])

BOARDS = {
    ("workday", "fernhollow.wd5/Careers"): [
        _job("workday", "fernhollow.wd5/Careers", "Fernhollow Regional Health", "R2041", "Registered Nurse, "
             "Cardiac Step-Down", TOWN, 88000, 108000, 1, STEPDOWN),
        _job("workday", "fernhollow.wd5/Careers", "Fernhollow Regional Health", "R2037", "ICU Nurse, Nights",
             TOWN, 92000, 112000, 3, ICU),
        _job("workday", "fernhollow.wd5/Careers", "Fernhollow Regional Health", "R1988", "RN, Medical-Surgical",
             TOWN, 82000, 100000, 12, STEPDOWN),
    ],
    ("icims", "quillbrook"): [
        _job("icims", "quillbrook", "Quillbrook Children's Hospital", "5120", "Registered Nurse, Pediatric Inpatient",
             TOWN, 84000, 104000, 2, PEDS),
        _job("icims", "quillbrook", "Quillbrook Children's Hospital", "5098", "Nurse Educator", TOWN,
             90000, 110000, 6, EDUCATOR, "Education"),
    ],
    ("greenhouse", "pemberlane"): [
        _job("greenhouse", "pemberlane", "Pemberlane Home Health", "7301", "Home Health RN", TOWN,
             80000, 96000, 0, HOME),
        _job("greenhouse", "pemberlane", "Pemberlane Home Health", "7288", "RN Case Manager", TOWN,
             82000, 98000, 9, HOME),
    ],
    ("lever", "tansycreek"): [
        _job("lever", "tansycreek", "Tansy Creek Clinics", "t41", "Telephone Triage Nurse",
             "Remote, United States", 78000, 92000, 4, TRIAGE),
        _job("lever", "tansycreek", "Tansy Creek Clinics", "t37", "Clinic Nurse, Primary Care", TOWN,
             None, None, 5, HOME),
    ],
}

# key -> (fit, must-haves met, in all, gaps, summary): made-up, in shortlist-ai's shape
FIT = {
    "workday:fernhollow.wd5/Careers:R2041": (91, 4, 4, [], "Telemetry, step-down and charge nights all shown."),
    "workday:fernhollow.wd5/Careers:R2037": (62, 2, 3, ["2+ years of ICU nursing"],
                                             "Step-down work is close, but no ICU years are shown."),
    "workday:fernhollow.wd5/Careers:R1988": (86, 4, 4, [], "Four years of medical-surgical nursing."),
    "icims:quillbrook:5120": (68, 3, 3, ["PALS certification", "Pediatric experience"],
                              "Inpatient work fits; no pediatrics shown."),
    "icims:quillbrook:5098": (82, 4, 4, ["Master's in nursing education"], "Precepting nine new nurses stands out."),
    "greenhouse:pemberlane:7301": (80, 2, 3, ["A valid driver's license"],
                                   "Teaching and wound care match; the resume doesn't say you drive."),
    "greenhouse:pemberlane:7288": (74, 3, 3, ["Home health experience"], "Discharge planning carries over."),
    "lever:tansycreek:t41": (83, 3, 3, ["Compact license"], "Bedside years and patient teaching fit."),
}

# key -> (status, applied days ago, next step, follow-up, note)
TRACK = {
    "workday:fernhollow.wd5/Careers:R2041": ("queued", None, None, None, "Ask Hollis about the unit first"),
    "lever:tansycreek:t41": ("queued", None, None, None, None),
    "greenhouse:pemberlane:7288": ("applied", 5, None, "+4", None),
    "icims:quillbrook:5098": ("screening", 9, "Recruiter call", "today", None),
    "workday:fernhollow.wd5/Careers:R1988": ("interviewing", 14, "Unit interview with the nurse manager", "+3",
                                             "Recruiter screen went well"),
    "icims:quillbrook:5120": ("rejected", 22, None, None, "They wanted pediatric experience"),
}

CONNECTIONS = [("Hollis Varga", "Fernhollow Regional Health", "Charge Nurse"),
               ("June Abernathy", "Quillbrook Children's Hospital", "Nurse Recruiter"),
               ("Perry Oyelaran", "Pemberlane Home Health", "Registered Nurse")]


def seed(out: Path) -> Path:
    """Write the nurse's demo into `out`, replacing an earlier demo there; returns its watchlist."""
    out = out.expanduser().resolve()
    if out.exists() and any(out.iterdir()):
        if not (out / seed_demo.MARK).is_file():
            raise SystemExit(f"{out} isn't empty and isn't a jobwatch demo: give an empty or new folder")
        shutil.rmtree(out)
    (out / "state").mkdir(parents=True)
    (out / "connections").mkdir()
    (out / seed_demo.MARK).write_text("Made by scripts/demo/nurse.py: seeding again replaces this folder.\n")
    (out / "jobwatch.yaml").write_text(WATCHLIST)
    (out / "resume.txt").write_text(RESUME)
    with (out / "connections" / "Connections.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["First Name", "Last Name", "URL", "Email Address", "Company", "Position", "Connected On"])
        for name, company, position in CONNECTIONS:
            first, _, last = name.partition(" ")
            w.writerow([first, last, f"https://www.linkedin.com/in/{first.lower()}-{last.lower()}-demo", "",
                        company, position, ""])
    cfg = config.load(out / "jobwatch.yaml")
    store = Store(cfg.state)
    for (source, board), jobs in BOARDS.items():
        store.sync(source, board, jobs)
    rid = resume_id(out / "resume.txt")
    for key, (score, met, total, gaps, summary) in FIT.items():
        store.save_score(key, rid, {"score": score, "must_haves_met": met, "must_haves_total": total,
                                    "gaps": gaps, "summary": summary, "flags": []})
    for key, (status, ago, next_step, follow, note) in TRACK.items():
        on = (date.today() - timedelta(days=ago)).isoformat() if ago else None
        store.set_status([key], status, note, on=on)
        store.track(key, next_step=next_step, follow_up=follow)
    store.add_round("workday:fernhollow.wd5/Careers:R1988", kind="recruiter_screen", state="done",
                    day=(date.today() - timedelta(days=6)).isoformat(), outcome="Went well")
    for job_, _ in store.jobs(include_closed=True):  # no logo to look for on the web: the page draws initials
        store.save_logo(logos.key(job_.display_company), "", "", b"")
    seed_demo.settle_dates(store, BOARDS)
    store.close()
    return out / "jobwatch.yaml"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, default=OUT, help=f"the demo's folder (default: {OUT})")
    print(f"Demo watchlist: {seed(ap.parse_args().out)}")


if __name__ == "__main__":
    main()
