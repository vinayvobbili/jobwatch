"""Seed the demo: a watchlist and a state file holding only made-up companies (Acme, Globex, Initech, Umbrella,
Hooli), made-up jobs and a made-up resume. It is the data of `jobwatch ui --demo` (demo mode: see session.py) and of
the README's demo video; scripts/demo/seed.py runs it from a checkout.

    python scripts/demo/seed.py -o scripts/demo/out/demo
    python scripts/demo/seed.py -o scripts/demo/out/demo-more --more    # + the tutorials' records
    python scripts/demo/seed.py -o scripts/demo/out/fresh --fresh       # a first run: nothing watched yet
    python scripts/demo/seed.py -o scripts/demo/out/insights --insights  # + four months for the Insights tab

Everything lives in that folder (watchlist, resume, state, cache). Nothing reads or writes your own watchlist or
~/.local/share/jobwatch, and nothing reaches the network: the jobs are written straight into the state file.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import random
import shutil
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from jobwatch import DEMO_MARK, config, logos, prepare, stories, storyfit, timeline
from jobwatch.contacts import TIES_FILE
from jobwatch.models import Job
from jobwatch.score import resume_id
from jobwatch.store import Store
from jobwatch.suggest import company_id

OUT = Path(__file__).resolve().parents[2] / "scripts" / "demo" / "out" / "demo"  # in a checkout; -o names another
MARK = DEMO_MARK  # written into the folder: seeding again only ever clears a demo folder, and its page says DEMO

WATCHLIST = """\
# jobwatch DEMO watchlist: made-up companies only.
companies:
  - {source: greenhouse, board: acme, name: Acme}
  - {source: lever, board: globex, name: Globex}
  - {source: ashby, board: initech, name: Initech}
  - {source: workable, board: umbrella, name: Umbrella}
  - {source: workday, board: hooli.wd5/Careers, name: Hooli}
filters:
  titles: ["engineer", "architect"]
  exclude_titles: ["intern", "manager"]
  locations: ["remote", "Denver"]
  remote_country: US
  min_salary: 150000
  max_age_days: 30
keywords:
  Python: 2
  LLM: 3
  RAG: 3
  agents: 2
  Kubernetes: 1
resume: resume.txt
scoring:
  backend: local
  auto: false
display:
  theme: light
  today_defaults: {fit: 80, pay: 175000}   # Today opens on the Fit 80+ and Top pay $175K+ chips
fetch_every: off   # the page checks no board by itself: nothing here reaches the web
state: state/state.db
cache: cache
"""

FRESH = """\
# jobwatch DEMO watchlist: a first run, with nothing watched yet.
companies: []
scoring:
  backend: local
  auto: false
fetch_every: off
state: state/state.db
cache: cache
"""

RESUME = """\
Sample Candidate
Senior Software Engineer

- 8 years building software in Python: APIs, data pipelines and tools.
- Shipped LLM features to production: agents that answer support questions with retrieval (RAG) and vector search.
- Designed an evaluation harness for prompts and models; cut regressions before release.
- Ran Python APIs on AWS with Terraform and CI/CD; on call for a 24x7 platform.
- Led a team of four engineers; mentored two new hires.
- Wrote data pipelines in SQL and Spark for analytics.
"""


def posting(intro: str, do: list[str], need: list[str], nice: list[str]) -> str:
    lines = [intro, "", "What you'll do:"] + [f"- {x}" for x in do]
    lines += ["", "What we're looking for:"] + [f"- {x}" for x in need]
    lines += ["", "Nice to have:"] + [f"- {x}" for x in nice]
    return "\n".join(lines)


NOW = datetime.now(UTC)


def job(source, board, name, id_, title, locs, lo, hi, age, desc, dept="Engineering"):
    return Job(source=source, company=board, id=id_, title=title,
               url=f"https://jobs.example.com/{name.lower()}/{id_}", company_name=name, locations=locs,
               department=dept, salary_min=lo, salary_max=hi, currency="USD",
               posted=NOW - timedelta(days=age, hours=3), description=desc)


AGENTS = posting("Acme builds tools that help teams ship faster.",
                 ["Build LLM agents and RAG pipelines in Python", "Own evaluation of prompts and models",
                  "Work with customers to take prototypes to production"],
                 ["5+ years building software in Python", "Experience shipping LLM features to production",
                  "Retrieval (RAG) and vector search", "3+ years with Kubernetes in production"],
                 ["Experience with fine-tuning", "Open-source contributions"])
PLATFORM = posting("Initech's ML platform serves every product team.",
                   ["Run the training and serving platform on Kubernetes", "Build Python tooling for model teams"],
                   ["Python and distributed systems", "Kubernetes and Terraform", "On-call for production systems"],
                   ["Experience with GPUs", "Spark or Ray"])
CUSTOMER = posting("Globex sends engineers to sit with customers and ship.",
              ["Deploy LLM agents at customer sites", "Turn field feedback into product changes"],
              ["Strong Python", "Customer-facing engineering experience", "Comfort with ambiguity"],
              ["Travel up to 25%"])
PRINCIPAL = posting("Hooli is building agents for its developer platform.",
                    ["Set technical direction for agent infrastructure", "Mentor senior engineers"],
                    ["10+ years in software engineering", "Large-scale distributed systems", "LLM agents and tools"],
                    ["Go or Rust"])
APPLIED = posting("Umbrella's applied AI team builds assistants for analysts.",
                  ["Build RAG assistants in Python", "Measure answer quality"],
                  ["Python", "LLM applications", "SQL"], ["Security domain experience"])
GENERIC = posting("A small team with a big remit.", ["Build and run Python services"],
                  ["Python", "AWS", "CI/CD"], ["Kubernetes"])

BOARDS = {
    ("greenhouse", "acme"): [
        job("greenhouse", "acme", "Acme", "4101", "Staff Data Engineer", ["Remote, United States"],
            210000, 260000, 1, AGENTS),
        job("greenhouse", "acme", "Acme", "4102", "Solutions Architect, AI", ["Denver, CO, United States"],
            170000, 215000, 5, GENERIC),
        job("greenhouse", "acme", "Acme", "4090", "Platform Engineer", ["Remote, United States"],
            165000, 205000, 18, GENERIC),
        job("greenhouse", "acme", "Acme", "4103", "Senior Software Engineer, Integrations",
            ["Remote, United States"], None, None, 3, GENERIC),  # no pay clue and no fit score yet
    ],
    ("lever", "globex"): [
        job("lever", "globex", "Globex", "a7c2", "Data Platform Engineer", ["Remote, United States"],
            180000, 230000, 2, CUSTOMER),
        job("lever", "globex", "Globex", "a6f1", "Senior Backend Engineer (Python)", ["Denver, CO, United States"],
            175000, 220000, 8, GENERIC),
        job("lever", "globex", "Globex", "a5d9", "Machine Learning Engineer", ["Remote, United States"],
            170000, 210000, 25, PLATFORM),
    ],
    ("ashby", "initech"): [
        job("ashby", "initech", "Initech", "c1", "Senior ML Platform Engineer",
            ["Denver, CO, United States", "Remote, United States"], 190000, 240000, 0, PLATFORM),
        job("ashby", "initech", "Initech", "c0", "AI Engineer, LLM Apps", ["Remote, United States"],
            196000, 235000, 20, AGENTS.replace("Acme", "Initech")),
    ],
    ("workable", "umbrella"): [
        job("workable", "umbrella", "Umbrella", "U1A2B3", "Senior Data Platform Engineer", ["Remote, United States"],
            170000, 210000, 4, APPLIED),
        job("workable", "umbrella", "Umbrella", "U0Z9Y8", "Senior Data Engineer", ["Remote, United States"],
            160000, 190000, 14, GENERIC),
    ],
    ("workday", "hooli.wd5/Careers"): [
        job("workday", "hooli.wd5/Careers", "Hooli", "R0104211", "Principal Engineer, Agents",
            ["Remote, United States"], 240000, 320000, 3, PRINCIPAL),
        job("workday", "hooli.wd5/Careers", "Hooli", "R0103877", "Staff Engineer, Developer Platform",
            ["Remote, United States"], 220000, 280000, 9, GENERIC),
    ],
}

FIT = {  # made-up fit scores, in shortlist-ai's shape
    "greenhouse:acme:4101": (86, 6, 7, ["3+ years with Kubernetes in production"],
                             "Strong match on Python, LLM agents and RAG; Kubernetes depth isn't shown."),
    "ashby:initech:c1": (78, 5, 7, ["GPU serving experience", "Ray or Spark at scale"],
                         "Solid platform and Python background; GPU serving not shown."),
    "lever:globex:a7c2": (74, 4, 5, ["Customer-facing engineering experience"],
                          "Agent and Python work match; no customer-site deployments shown."),
    "workday:hooli.wd5/Careers:R0104211": (69, 4, 6, ["10+ years in software engineering",
                                                      "Large-scale distributed systems"],
                                           "Agent experience fits; seniority asks may be a stretch."),
    "workable:umbrella:U1A2B3": (81, 5, 6, ["Security domain experience"],
                                 "RAG assistants in Python match closely."),
    "lever:globex:a6f1": (72, 4, 5, ["Go or Rust"], "Python services match."),
    "workday:hooli.wd5/Careers:R0103877": (70, 4, 6, ["Kubernetes in production"], "Platform work matches."),
    "ashby:initech:c0": (84, 6, 7, ["3+ years with Kubernetes in production"], "LLM apps experience matches."),
}

# key -> (status, applied days ago, next step, follow-up, note)
TRACK = {
    "lever:globex:a6f1": ("queued", None, None, None, "Ask for a referral first"),
    "workday:hooli.wd5/Careers:R0103877": ("queued", None, None, None, None),
    "ashby:initech:c0": ("interviewing", 12, "Panel interview, Thursday 10:00", "+2", "Recruiter screen went well"),
    "workable:umbrella:U0Z9Y8": ("screening", 9, "Recruiter call", "today", None),
    "greenhouse:acme:4090": ("applied", 6, None, "+5", None),
    "lever:globex:a5d9": ("rejected", 21, None, None, "Closed after the first round"),
}


# -- the tutorials' extras (seed(..., more=True)): comps, contacts, interviews, a package, prep sheets and stories,
# all made up, in a separate folder so the README demo's scenes stay as they are.

MORE_PAY = """\
pay:
  target: 170000-230000
  floor: 180000
"""
MORE_WATCHLIST = MORE_PAY + """\
connections: connections/Connections.csv
stories: stories.yaml
prep:
  sheets: prep
calendar:
  remind: 30
"""

CONNECTIONS = [  # name, company, position, how well the made-up candidate knows them: (messages, last message)
    ("Maya Okafor", "Initech", "Staff Engineer", (14, "2026-09-02")),
    ("Theo Brandt", "Initech", "Recruiter", (3, "2026-07-18")),
    ("Priya Raman", "Acme", "Engineering Manager", (9, "2026-08-11")),
    ("Lucas Ferreira", "Globex", "Senior Engineer", (1, "2026-02-05")),
    ("Nora Kim", "Umbrella", "Director of Data", (6, "2026-06-30")),
    ("Sam Whitfield", "Hooli", "Principal Engineer", (2, "2026-04-21")),
    ("Elena Petrova", "Vandelay Industries", "Engineering Manager", (11, "2026-10-01")),
    ("Jonas Albrecht", "Acme", "Recruiter", (0, "")),
]
STORIES = """\
# Made-up stories for the demo candidate.
- id: eval-harness
  title: Built an evaluation harness for prompts and models
  did: Wrote a Python harness that replays saved questions against each prompt or model change and scores the answers.
  hard: The team disagreed on what a good answer was, so I wrote the rubric with the support leads first.
  result: Regressions caught before release went from none to about one a week.
  skills: [Python, LLM, evaluation]
- id: support-agent
  title: Shipped a support agent with retrieval
  did: Built an agent that answers support questions from the help center with RAG and vector search.
  hard: Old articles contradicted new ones, so I added a freshness rule to the retrieval step.
  result: The agent answered 40% of tickets without a person, with a thumbs-up rate of 82%.
  skills: [Python, RAG, agents]
- id: field-pilot
  title: Ran an on-site pilot with a customer team
  did: Spent two weeks with a customer's engineers putting our agent into their support workflow, fixing what they hit.
  hard: Their security review allowed no cloud calls, so I ran the model on their own servers.
  result: The pilot became a signed contract, and their feedback set the next quarter's roadmap.
  skills: [customer-facing engineering, deployment]
"""
# Globex's score with its requirement rows (Why this score), so the story check can show the fit with your stories.
GLOBEX_ROWS = [
    {"id": r, "requirement": text, "kind": kind, "verdict": verdict, "evidence": quote, "evidence_verified": True,
     "reasoning": ""}
    for r, text, kind, verdict, quote in (
        ("python", "Production Python services", "must_have", "met", ["Python services"]),
        ("agents", "Built LLM agents", "must_have", "met", ["LLM agents"]),
        ("rag", "Retrieval-augmented generation", "must_have", "met", ["RAG"]),
        ("apis", "Designing APIs", "must_have", "met", ["APIs"]),
        ("customer", "Customer-facing engineering experience", "must_have", "not_met", []),
        ("deploy", "On-premise deployment for enterprise customers", "nice_to_have", "partial", ["deployment"]))]
# Initech's platform role with a tiered gap list (gaptier.py): what the card's Gaps row shows folded to three
# bullets and "+1 more", hard ones first. Five of nine must-haves met, so its bottom line is a stretch, never "Skip it"
# (the best fit leads Today, and a demo card on top that says skip reads badly). (id, requirement, verdict, tier,
# what covers a soft gap)
TIERED_ROWS = [
    {"id": i, "requirement": text, "kind": "must_have", "verdict": verdict, "evidence": [], "evidence_verified": True,
     "reasoning": "", **({"tier": tier} if tier else {}), **({"covered_by": why} if why else {})}
    for i, text, verdict, tier, why in (
        ("lead", "Experience leading cross-functional programs", "partial", "soft",
         "fifteen years running programs across several teams"),
        ("gpu", "Hands-on GPU serving (Triton, vLLM) in production", "not_met", "hard", ""),
        ("ray", "Ray or Spark at scale", "not_met", "hard", ""),
        ("oncall", "On-call ownership of customer-facing services", "partial", "close", ""))]
SHEET = """<!doctype html><meta charset="utf-8"><title>Initech onsite</title>
<style>body{font:16px/1.5 -apple-system,sans-serif;max-width:640px;margin:40px auto}</style>
<h1>Initech: panel interview</h1>
<p>Made-up prep sheet for the demo.</p>
"""


def at(days: int, hour: str) -> str:
    """A next step's meeting time, `days` from today: "Tue 10/27 10:00 AM"."""
    d = date.today() + timedelta(days=days)
    return f"{d:%a} {d.month}/{d.day} {hour}"


def extras(out: Path, store: Store):
    """Add the tutorials' records to the seeded demo: more applications (one gone quiet, one with an offer),
    interviews with times, pay and company details, a saved package, connections, stories and a prep sheet."""
    with (out / "jobwatch.yaml").open("a") as f:
        f.write(MORE_WATCHLIST)
    (out / "stories.yaml").write_text(STORIES)
    (out / "prep").mkdir()
    (out / "prep" / "initech-panel.html").write_text(SHEET)
    (out / "connections").mkdir()
    with (out / "connections" / "Connections.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["First Name", "Last Name", "URL", "Email Address", "Company", "Position", "Connected On"])
        for name, company, position, _ in CONNECTIONS:
            first, _, last = name.partition(" ")
            w.writerow([first, last, f"https://www.linkedin.com/in/{first.lower()}-{last.lower()}-demo", "",
                        company, position, ""])
    ties = {f"{n.split()[0].lower()}-{n.split()[1].lower()}-demo": {"messages": m, "last_message": last,
            **({"thread": f"2-demo-{n.split()[0].lower()}"} if m > 2 else {})}  # the others link to the profile
            for n, _, _, (m, last) in CONNECTIONS if m}
    (out / "connections" / TIES_FILE).write_text(json.dumps(ties, indent=1))

    def ago(n: int) -> str:
        d = date.today() - timedelta(days=n)
        return f"{d.month}/{d.day}"

    notes = (f"{ago(10)}: Recruiter screen went well.", f"{ago(6)}: Sent the take-home; they liked the design.",
             f"{ago(1)}: Panel confirmed.")
    store.track("ashby:initech:c0", next_step=f"Panel interview {at(3, '10:00 AM')} with Dana Lee and Sam Ortiz",
                follow_up="+9", note="\n".join(notes))
    store.add_round("ashby:initech:c0", kind="recruiter_screen", state="done",
                    day=(date.today() - timedelta(days=10)).isoformat(), outcome="Went well; moved to a panel")
    store.add_round("ashby:initech:c0", kind="coding_assessment", state="done",
                    day=(date.today() - timedelta(days=6)).isoformat(), outcome="Design liked")
    timeline.flag_next(store, "ashby:initech:c0", True)  # the panel is the last round: "Round 3 of 3 · final"
    store.track("workable:umbrella:U0Z9Y8", next_step=f"Recruiter call {at(2, '2:15-3:00 PM')}")
    quiet = store.add("Soylent", "Principal Engineer", "https://jobs.example.com/soylent/p1", "applied",
                      applied=(date.today() - timedelta(days=30)).isoformat(), note="Via a recruiter",
                      follow_up=(date.today() - timedelta(days=16)).isoformat())
    offer = store.add("Vandelay Industries", "Staff Platform Engineer", "https://jobs.example.com/vandelay/s1",
                      "offer", applied=(date.today() - timedelta(days=26)).isoformat(),
                      note="Offer call went well", next_step="Decide on the offer", follow_up="+3")
    unwatched = [(quiet.display_company, quiet.key), (offer.display_company, offer.key)]
    for name, title in (("Pied Piper", "Senior Platform Engineer"), ("Cyberdyne", "AI Engineer")):
        alert = store.add(name, title, f"https://jobs.example.com/{name.lower().replace(' ', '')}/a1", "new",
                          location="Remote, United States", came="linkedin-alert",
                          description=posting(f"{name} is hiring.", ["Build Python services and LLM features"],
                                              ["Python", "AWS"], ["Kubernetes"]) + "\n\nPay: $180,000 - $220,000")
        store.set_via(alert.key, "linkedin-alert")
        unwatched.append((name, alert.key))
    store.saw(unwatched[-1][1], "board", url="https://jobs.ashbyhq.com/cyberdyne/a1", source="ashby")  # seen twice
    for name, key in unwatched:  # a board given for each company, so the page looks none up on the web
        store.note_unwatched(company_id(name), name, key, entry=f"greenhouse:{company_id(name)}",
                             found_by="posting")
    for job_, _ in store.jobs(include_closed=True):  # no logo to look for on the web: the page draws initials
        store.save_logo(logos.key(job_.display_company), "", "", b"")

    # The story check (storyfit.py) by tags: the field-pilot story covers Globex's customer-facing gap.
    rid, bank = resume_id(out / "resume.txt"), stories.load(out / "stories.yaml")
    score, met, total, gaps, summary = FIT["lever:globex:a7c2"]
    store.save_score("lever:globex:a7c2", rid, {"score": score, "must_haves_met": met, "must_haves_total": total,
                                                "gaps": gaps, "summary": summary, "flags": [],
                                                "requirements": GLOBEX_ROWS})
    store.save_score("ashby:initech:c1", rid, {"score": 82, "must_haves_met": 5, "must_haves_total": 9,
                                               "gaps": [r["requirement"] for r in TIERED_ROWS],
                                               "summary": "Platform and Python work match; GPU serving isn't shown.",
                                               "flags": [], "requirements": TIERED_ROWS})
    for key in FIT:
        store.save_story_evidence(key, storyfit.check(store.score(key, rid), bank, model=False))
    store.set_comp("ashby:initech:c0", base="190-220K", bonus="10% target", equity="40K RSUs over 4 years",
                   asked="220-240K", role="product", career_note="LLM apps, staff IC",
                   note="Recruiter said 220K is the top of the band")
    store.set_comp("workable:umbrella:U0Z9Y8", base="165-196K", bonus="8% target", role="internal",
                   career_note="Internal analyst tools")
    store.set_comp(offer.key, base="205K", bonus="10% target", equity="60K RSUs over 4 years", signon="15K",
                   asked="215K", offered="205K", role="customer", career_note="Works with customers, travel 20%")
    store.set_health("Initech", kind="tech", listing="private", stage="Series C, $90M, 2025", raised="$180M",
                     revenue="1.8x YoY", headcount="growing", layoffs="none", rating="4.2 Glassdoor",
                     sources="https://example.com/initech")
    store.set_health("Umbrella", kind="enterprise", listing="public", headcount="shrinking",
                     layoffs="8% in 2026", rating="3.2 Glassdoor", risk="reorganizing the data group",
                     sources="https://example.com/umbrella")
    store.set_health("Vandelay Industries", kind="consulting", listing="private", stage="Series A, $20M, 2025",
                     raised="$25M", headcount="growing", layoffs="none", rating="3.9 Glassdoor",
                     sources="https://example.com/vandelay")
    store.rate_contact("maya-okafor-demo", "use", "answers fast")
    store.rate_contact("jonas-albrecht-demo", "skip", "doesn't check LinkedIn")

    package = store.package("ashby:initech:c0")
    package.attach("Resume_Initech.pdf", b"%PDF-1.4 demo resume")
    package.attach("Cover_Letter_Initech.pdf", b"%PDF-1.4 demo cover letter")
    package.write(answers=[{"question": "Salary expectation", "answer": "Open, based on the full package"},
                           {"question": "Notice period", "answer": "Two weeks"},
                           {"question": "Why Initech?", "answer": "The ML platform serves every product team."}])
    package.practise("Tell me about an LLM feature you shipped.",
                     "I built a support agent with retrieval.",
                     "I built a support agent that answers from the help center with RAG, and added a freshness "
                     "rule so old articles don't win. It answered 40% of tickets without a person.")


# Rejections with no interview, for the Applications table: (company, title, applied days ago, days until rejected,
# fit, resume score, keywords found and in all, has posting text). None: that number was never worked out.
REJECTIONS = (
    ("Initech", "Platform Engineer", 30, 2, 88, 41, (2, 5), True),
    ("Globex", "Data Engineer", 28, 12, 74, 74, (4, 5), True),
    ("Umbrella", "Backend Engineer", 25, 1, 91, 56, None, True),
    ("Hooli", "ML Engineer", 21, 9, 66, 66, None, True),
    ("Vandelay", "API Engineer", 18, 6, None, None, None, True),
    ("Soylent", "Tools Engineer", 12, 3, None, None, None, False),
)
REJECTED_POSTING = "Requirements: Python, Kubernetes, Terraform, SQL and AWS."


def rejections(cfg, store: Store):
    """Add REJECTIONS to a watchlist's store (cfg: its loaded config, with a resume set)."""
    today = date.today()
    for company, title, applied, took, fit, resume, words, has_text in REJECTIONS:
        job = store.add(company, title, status="applied", applied=(today - timedelta(days=applied)).isoformat(),
                        description=REJECTED_POSTING if has_text else "")
        store.set_status([job.key], "rejected")
        when = datetime.now().astimezone().replace(hour=12) - timedelta(days=applied - took)
        with store.db:  # a status is stamped as it is set: these were set on earlier days
            store.db.execute("UPDATE jobs SET status_at=? WHERE key=?", (when.astimezone(UTC).isoformat(), job.key))
        if fit:
            store.save_score(job.key, resume_id(cfg.resume, cfg.prompts, cfg.context_id),
                             {"score": fit, "must_haves_met": 3, "must_haves_total": 4, "gaps": [], "summary": "",
                              "flags": []})
        if resume:
            store.package(job.key).keep_resume_score(
                {"score": resume, "must_haves_met": 2, "must_haves_total": 4, "gaps": [], "unmet": [], "flags": [],
                 "summary": "", "version": "demo", "scored_by": "local", "scored_at": today.isoformat()})
        if has_text:  # a keyword pass reads only the job's own resume, so each of these keeps one
            store.package(job.key).attach(f"Resume_{company}.txt", cfg.resume.read_bytes())
        if words:
            found, total = words
            terms = [{"term": f"skill {n}", "kind": "must", "count": 1} for n in range(total)]
            prepare.save_ats(store, job, job, {"file": cfg.resume.name, "tailored": True, "checks": [],
                                               "score": round(100 * found / total), "found_n": found, "total": total,
                                               "found": terms[:found], "missing": terms[found:]}, cfg.resume)


# The Insights tab's demo: four months of made-up applications with a spread of outcomes, scores and kinds, so every
# chart and card has something to show. Seeded, so it is the same every time.
INSIGHT_COMPANIES = ("Initech", "Globex", "Umbrella", "Hooli", "Vandelay", "Soylent", "Cyberdyne", "Acme", "Wonka",
                     "Tyrell", "Aperture", "Massive Dynamic", "Pied Piper", "Gringotts", "Monsters Inc", "Dunder")
INSIGHT_TITLES = ("Senior Platform Engineer", "Staff Software Engineer", "Senior Backend Engineer", "ML Engineer",
                  "Security Engineer", "Principal AI Engineer", "Senior Data Engineer", "Lead Software Engineer")
INSIGHT_LINKS = ("https://boards.greenhouse.io/{c}/jobs/{n}", "https://jobs.lever.co/{c}/{n}",
                 "https://jobs.ashbyhq.com/{c}/{n}", "https://{c}.wd5.myworkdayjobs.com/Careers/job/Remote/Engineer_R{n}",
                 "https://careers.{c}.example.com/jobs/{n}")
INSIGHT_POSTING = ("Requirements: Python, Kubernetes, Terraform, SQL, AWS, LLM, RAG, Spark, Go and CI/CD.\n"
                   "Nice to have: Rust, React.")
INSIGHT_PAY = "pay:\n  target: 190000\n"


def insights_demo(cfg, store: Store, n: int = 76):
    """Add n applications for the Insights tab: open, rejected unseen (some marked on one catch-up day), reached a
    person, interviewed, one offer; with fit, keyword and resume scores (two scorers), posting ages and pay. A few keep
    a resume and posting text with no keyword check yet, for the tab's Check button."""
    rng = random.Random(7)
    today = date.today()
    catch_up, caught = today - timedelta(days=45), 0
    rid = resume_id(cfg.resume, cfg.prompts, cfg.context_id)
    for i in range(n):
        company, title = rng.choice(INSIGHT_COMPANIES), rng.choice(INSIGHT_TITLES)
        slug = company.lower().replace(" ", "")
        ago = int(rng.triangular(1, 122, 40))
        applied = today - timedelta(days=ago)
        good = rng.random()  # how well it fits: fit and keywords follow it, and so (loosely) does the outcome
        referred = rng.random() < .15
        job = store.add(company, title, INSIGHT_LINKS[i % len(INSIGHT_LINKS)].format(c=slug, n=4100 + i),
                        status="applied", applied=applied.isoformat(), description=INSIGHT_POSTING,
                        note="Referred by a friend on the team" if referred else None)
        age = rng.choice((0, 1, 2, 3, 5, 6, 9, 12, 16, 22, 35))
        low = rng.choice((0, 150_000, 170_000, 185_000, 200_000))
        job = dataclasses.replace(job, posted=datetime.combine(applied - timedelta(days=age), datetime.min.time(), UTC),
                                  salary_min=low or None, salary_max=low + 40_000 if low else None)
        store.update(job, titles=True)
        store.save_score(job.key, rid, {"score": round(48 + 46 * good + rng.uniform(-6, 6)), "must_haves_met": 3,
                                        "must_haves_total": 4, "gaps": [], "summary": "", "flags": []})
        package = store.package(job.key)
        package.attach(f"Resume_{slug.title()}.txt", (RESUME + f"\n{company} {i}\n").encode())
        resume = max(package.dir.glob("Resume_*.txt"))
        if i % 9:  # every ninth is left for the Check button
            score = max(20, min(95, round(30 + 50 * good + rng.uniform(-10, 10))))
            prepare.save_ats(store, job, job, {"file": resume.name, "tailored": True, "checks": [], "score": score,
                                               "found_n": score // 10, "total": 10, "found": [], "missing": []}, resume)
        if i % 4:
            package.keep_resume_score({"score": round(50 + 40 * good + rng.uniform(-8, 8)), "must_haves_met": 2,
                                       "must_haves_total": 4, "gaps": [], "unmet": [], "flags": [], "summary": "",
                                       "version": "demo", "scored_by": "cloud:demo" if i % 7 == 0 else "local:demo",
                                       "scored_at": today.isoformat()})
        chance = .08 + .45 * good + (.3 if referred else 0) - (.12 if age > 14 else 0)
        if ago < 28 and rng.random() < .75:
            continue  # still open
        if rng.random() < .05:
            store.set_status([job.key], "withdrawn")
            continue
        if rng.random() < chance:
            store.set_status([job.key], "screening")
            heard = applied + timedelta(days=rng.randint(3, 12))
            store.add_round(job.key, kind="recruiter_screen", state="done", day=min(heard, today).isoformat())
            far = rng.random()
            if far > .45:
                store.set_status([job.key], "interviewing")
                store.add_round(job.key, kind="technical", state="done",
                                day=min(heard + timedelta(days=6), today).isoformat())
                if far > .85:
                    store.add_round(job.key, kind="panel", state="done",
                                    day=min(heard + timedelta(days=12), today).isoformat())
                    if far > .95 and ago > 30:
                        store.set_status([job.key], "offer")
                        continue
            if ago < 30 and far > .45:
                continue  # still talking
            took = (heard - applied).days + rng.randint(4, 14)
        else:
            took = rng.choice((0, 1, 1, 2, 3, 5, 6, 8, 9, 11, 14, 17, 21, 26, 33))
        store.set_status([job.key], "rejected")
        when = applied + timedelta(days=took)
        if applied < catch_up < when and caught < 6:  # marked late, on one evening with five others
            when, caught = catch_up, caught + 1
        stamp = datetime.combine(min(when, today), datetime.min.time()).replace(hour=19).astimezone()
        at = stamp.astimezone(UTC).isoformat()
        with store.db:  # a status is stamped as it is set, in its history too: these were set on earlier days
            store.db.execute("UPDATE jobs SET status_at=? WHERE key=?", (at, job.key))
            store.db.execute("UPDATE status_history SET at=? WHERE key=? AND status='rejected'", (at, job.key))


def settle_dates(store: Store, boards: dict | None = None):
    """Dates a person would see: a job applied to was first seen the day before at the latest (local days, so no
    UTC day ahead of today), and the boards were last checked three hours ago, with nothing failed."""
    local = datetime.now().astimezone()
    for job_, rec in store.applications():
        if rec["applied_at"]:
            applied = datetime.fromisoformat(rec["applied_at"]).replace(hour=12, tzinfo=local.tzinfo)
            seen = min(datetime.fromisoformat(rec["first_seen"]), applied - timedelta(days=1))
            with store.db:
                store.db.execute("UPDATE jobs SET first_seen=? WHERE key=?", (seen.isoformat(), job_.key))
    boards = BOARDS if boards is None else boards
    store.record_fetch(len(boards), sum(map(len, boards.values())), 6, {}, {})
    with store.db:
        three_hours_ago = (local - timedelta(hours=3)).astimezone(UTC)
        store.db.execute("UPDATE fetches SET at=?", (three_hours_ago.isoformat(),))


def usage_demo(store: Store):
    """Say which backend made each fit score (made-up: most on this computer, some by agy, a few by Claude's API), and
    record a small Claude run, so Settings' usage counts and cost on each backend's card are not all zero."""
    local, claude_model = "local:Qwen3.5-9B", "claude:claude-sonnet-5-5"
    who = (local, "agy:gemini-3.8-flash", local, claude_model, local)
    with store.db:
        rows = store.db.execute("SELECT key, resume, result FROM scores ORDER BY key").fetchall()
        for i, row in enumerate(rows):
            fit = json.loads(row["result"])
            fit["scored_by"] = who[i % len(who)]
            store.db.execute("UPDATE scores SET result=? WHERE key=? AND resume=?",
                             (json.dumps(fit), row["key"], row["resume"]))
    claude = sum(1 for i in range(len(rows)) if who[i % len(who)] == claude_model)
    if claude:
        store.add_score_cost("claude", "claude-sonnet-5-5", False, claude, claude * 3200, claude * 450)


def ingested_demo(store: Store, rid: str, n: int = 320):
    """n more jobs the boards listed, for Insights' "Where jobs went": most fail the filters (a place far away, a
    manager's title, pay under the minimum, too old), the rest are scored into bands, queued, skipped, closed, or still
    open and a few not scored yet."""
    rng = random.Random(11)
    today = datetime.now(UTC)
    made: list[tuple[Job, bool]] = []
    for i in range(n):
        company = rng.choice(INSIGHT_COMPANIES)
        slug = company.lower().replace(" ", "")
        fail = rng.random() < .62
        ago = rng.randint(0, 70) if fail else rng.randint(0, 25)  # the filters' age limit is 30 days
        place = ["Singapore"] if fail and rng.random() < .4 else ["Remote, United States"]
        title = "Engineering Manager" if fail and rng.random() < .3 else rng.choice(INSIGHT_TITLES)
        low = 120_000 if fail and rng.random() < .3 else rng.choice((160_000, 180_000, 200_000))
        link = f"https://boards.greenhouse.io/{slug}/jobs/{7000 + i}"
        made.append((Job("greenhouse", slug, str(7000 + i), title, link,
                         company_name=company, locations=place, salary_min=low, salary_max=low + 40_000,
                         posted=today - timedelta(days=ago), description=INSIGHT_POSTING), fail))
    for slug in {job.company for job, _ in made}:  # a board is synced whole: the jobs it leaves out read as closed
        store.sync("greenhouse", slug, [job for job, _ in made if job.company == slug])
    for job, fail in made:
        with store.db:
            store.db.execute("UPDATE jobs SET first_seen=? WHERE key=?", (job.posted.isoformat(), job.key))
        if fail:
            continue
        roll = rng.random()
        if roll < .55:  # scored, in a band that follows how well it fits
            store.save_score(job.key, rid, {"score": round(rng.triangular(30, 96, 78)), "must_haves_met": 3,
                                            "must_haves_total": 4, "gaps": [], "summary": "", "flags": []})
        if roll < .2:
            store.set_status([job.key], "queued")
        elif roll < .38:
            store.set_status([job.key], "skipped")
        elif roll < .46:
            store.set_closed(job.key, True)


def seed(out: Path, more: bool = False, rejected: bool = False, fresh: bool = False, insights: bool = False) -> Path:
    """Write the demo into `out`, replacing an earlier demo there; returns its watchlist. more: the tutorials'
    extra records on top (see extras). rejected: applications rejected with no interview (see rejections).
    fresh: a first run instead, with no company, job or resume yet, so the page opens on its welcome.
    insights: four months of applications for the Insights tab (see insights_demo)."""
    out = out.expanduser().resolve()
    if out.exists() and any(out.iterdir()):
        if not (out / MARK).is_file():
            raise SystemExit(f"{out} isn't empty and isn't a jobwatch demo: give an empty or new folder")
        shutil.rmtree(out)
    (out / "state").mkdir(parents=True)
    (out / MARK).write_text("Made by jobwatch.demo.seed: seeding again replaces this folder.\n")
    if fresh:
        (out / "jobwatch.yaml").write_text(FRESH)
        return out / "jobwatch.yaml"
    (out / "jobwatch.yaml").write_text(WATCHLIST)
    (out / "resume.txt").write_text(RESUME)
    store = Store(out / "state" / "state.db")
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
    if more:
        extras(out, store)
        usage_demo(store)
    if rejected:
        rejections(config.load(out / "jobwatch.yaml"), store)
    if insights:
        # one `pay:` in the file, whatever the extras wrote: a key twice makes the page's Save fail
        text = (out / "jobwatch.yaml").read_text()
        (out / "jobwatch.yaml").write_text(text.replace(MORE_PAY, INSIGHT_PAY) if MORE_PAY in text
                                           else text + INSIGHT_PAY)
        insights_demo(config.load(out / "jobwatch.yaml"), store)
        ingested_demo(store, rid)
    settle_dates(store)
    store.close()
    return out / "jobwatch.yaml"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", type=Path, default=OUT, help=f"the demo's folder (default: {OUT})")
    ap.add_argument("--more", action="store_true", help="add the tutorials' records: comps, contacts, interviews...")
    ap.add_argument("--rejected", action="store_true",
                    help="add applications rejected with no interview, some with scores")
    ap.add_argument("--fresh", action="store_true", help="a first run: nothing watched yet, to see the welcome")
    ap.add_argument("--insights", action="store_true",
                    help="add four months of applications with outcomes and scores, for the Insights tab")
    args = ap.parse_args()
    if args.fresh and (args.more or args.rejected or args.insights):
        ap.error("--fresh is a first run: it takes no --more, --rejected or --insights")
    print(f"Demo watchlist: {seed(args.out, args.more, args.rejected, args.fresh, args.insights)}")


if __name__ == "__main__":
    main()
