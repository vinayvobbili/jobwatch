"""What the Claude directory's copy of the skill says instead of the full skill's commands and web addresses
(scripts/directory_text.py has the rule). The full plugin keeps them. Each first string must be in the full skill
exactly once, so a change to one of these passages stops the build until its pair here is brought up to date."""

REWRITES = (
    ("(MIT, on PyPI)", "(MIT)"),
    ("in the file or in Settings in `jobwatch ui`", "in the file or in Settings on the jobwatch page"),
    ("run the extractor (`jobwatch import-list --script`) on\n   the tab with the browser's JavaScript tool, then "
     "pass its records;",
     "read the jobs on the tab as the tool's own\n   description says, then pass its records;"),
    ("A MyGreenhouse (my.greenhouse.io) list", "A MyGreenhouse list"),
    ("With resume-kit installed", "With resume-kit set up"),
    ("""- Weekly silent-rejection check (command line, no MCP tool): `jobwatch portals --format json` lists the open
  applications by the applicant portal that holds each (Workday, MyGreenhouse, iCIMS...), with its link, the
  requisition id as the portal shows it, the day applied and what to look for. It reads only the tracker: the user
  opens each portal and signs in; never ask for a password. For one the portal shows closed, run the `hint` line
  (`jobwatch mark rejected KEY --add-note ... --next none --follow-up none`) after the user confirms.
""", ""),
    ("(never a link: jobwatch doesn't fetch linkedin.com)", "(never a link: jobwatch doesn't fetch LinkedIn)"),
    ("""application): tell the user to run `jobwatch relink KEY URL`, which makes the link the job's own, \
keeps the LinkedIn
  link as its second and reads the posting's text, leaving its status, notes and dates alone.""",
     """application): tell the user jobwatch can relink the job (its guide says how), which makes the new link the job's
  own, keeps the LinkedIn link as its second and leaves its status, notes and dates alone."""),
    ("""never add it again; tell the user to run
  `jobwatch client KEY "Client name"` (`--clear` undoes it), which makes""",
     """never add it again; tell the user jobwatch can set the
  job's client (its guide says how, and it can be undone), which makes"""),
    ("Give them the url it returns", "Give them the address it returns"),
)


def rewrite(skill: str) -> str:
    for old, new in REWRITES:
        if skill.count(old) != 1:
            raise SystemExit(f"scripts/directory_rewrites.py: the skill no longer has this passage once: {old!r}")
        skill = skill.replace(old, new)
    return skill
