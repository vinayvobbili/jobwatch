"""The demo staged for the applying scenes: the job whose Apply button the videos press is the one whose page opens.

The tutorials' demo gets one more queued job, matching chrome-extension/demo/job-posting.html, and nothing else at
that company is in progress there (or its card would say to hold off while the video presses Apply). Videos with other
Applications or Interviews scenes run those on the tutorials' demo as it is.
"""

from __future__ import annotations

from pathlib import Path

from demo import seed

from jobwatch.score import resume_id
from jobwatch.store import Store

COMPANY, TITLE = "Initech", "Platform Engineer"  # as on the posting and the application form
PAY = (150000, 190000)
IN_PROGRESS = "ashby:initech:c0"  # the tutorials' interview there


def stage(folder: Path) -> None:
    """Queue the job the videos apply to in the demo seeded in `folder` (seed(..., more=True))."""
    job = seed.job("ashby", "initech", COMPANY, "c2", TITLE,
                   ["Boulder, CO, United States", "Remote, United States"], *PAY, 1,
                   seed.posting("Initech's platform team builds the road every product team ships on.",
                                ["Run and improve the build, test and release pipelines",
                                 "Take a turn in the on-call rotation"],
                                ["Python", "CI/CD", "Kubernetes"], ["Developer guides"]))
    store = Store(folder / "state" / "state.db")
    try:
        store.sync("ashby", "initech", [*seed.BOARDS[("ashby", "initech")], job])
        store.set_status([IN_PROGRESS], "skipped")
        store.set_status([job.key], "queued")
        store.save_score(job.key, resume_id(folder / "resume.txt"),
                         {"score": 91, "must_haves_met": 3, "must_haves_total": 3, "gaps": [],
                          "summary": "Platform and release work match.", "flags": []})
    finally:
        store.close()
