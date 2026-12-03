"""A job site's own sidebar and footer never stay with a posting's text: cut as it is stored, cleaned out of what was
kept before (`jobwatch trim-pages`), and `jobwatch staffing-why` says what a staffing guess rests on. All made up."""

import json

import pytest

from jobwatch import autofill, config, filltext
from jobwatch.models import Job
from jobwatch.store import Store
from jobwatch.text import without_site_chrome

from .test_cli import run

POSTING = ("Initech builds routers. You will run the field team's deployments and write the tooling they use, "
           "from the first call with a customer to the day the system is theirs.\n\n"
           "Requirements: five years of Python, and patience with other people's networks.\n\n"
           "Pay is $150,000 to $196,000 a year.")
FOOTER = ("Looking for talent?\n\nStart hiring\n\nAbout\n\nAccessibility\n\nTalent Solutions\n\n"
          "Community Guidelines\n\nLinkedIn Corporation © 2026\n\nSelect language\n\nEnglish (English)")
PREMIUM = "Job search smarter with Premium\n\nPat Example and millions of other members use Premium\n\n" + FOOTER


@pytest.mark.parametrize("chrome", [PREMIUM, FOOTER, FOOTER.removeprefix("Looking for talent?\n\nStart hiring\n\n"),
                                    "LinkedIn Corporation © 2027\n\nQuestions?"])
def test_the_site_s_sidebar_and_footer_are_cut(chrome):
    assert without_site_chrome(f"{POSTING}\n\n{chrome}") == POSTING


@pytest.mark.parametrize("text", [POSTING, f"{POSTING}\n\nLooking for talent?\n\nSo are we: refer a friend.",
                                  "We sell to LinkedIn Corporation © and others."])
def test_a_text_without_the_site_s_copyright_line_is_left_alone(text):
    assert without_site_chrome(text) == text


def test_a_page_read_while_loading_gives_the_posting_alone():
    page = f"Initech\n\nField Engineer\n\nAbout the job\n{POSTING}\n\n{PREMIUM}"
    assert filltext.posting_from_page("linkedin", page).text == POSTING


@pytest.fixture
def watch(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies:\n  - greenhouse:example\nstate: state.db\ncache: cache\n")
    return path


def test_text_the_extension_sends_is_stored_without_the_footer(watch):
    cfg = config.load(watch)
    store = Store(cfg.state)
    got = autofill.posting(cfg, store, {"linkedin": "4000000001", "company": "Initech", "title": "Field Engineer",
                                        "text": f"{POSTING}\n\n{PREMIUM}"})
    assert store.find(got["key"])[0].description == POSTING
    store.close()


def kept_with_footer(watch) -> str:
    """A job and an application's kept posting from before the cut: the footer is in both."""
    cfg = config.load(watch)
    store = Store(cfg.state)
    job = store.add("Initech", "Field Engineer", status="applied", description=POSTING)
    old = Job.from_dict({**job.to_dict(), "description": f"{POSTING}\n\n{PREMIUM}"})
    with store.db:
        store.db.execute("UPDATE jobs SET data=? WHERE key=?", (json.dumps(old.to_dict()), job.key))
    store.package(job.key).keep_posting(old, again=True)
    store.close()
    return job.key


def kept(watch, key) -> tuple[str, str, str]:
    store = Store(config.load(watch).state)
    job, rec = store.find(key)
    saved = (store.package(key).dir / "posting.md").read_text()
    store.close()
    return job.description, saved, rec["status"]


def test_trim_pages_lists_then_cuts(watch, capsys):
    key = kept_with_footer(watch)
    out = run(capsys, "-c", str(watch), "trim-pages").out
    assert f"Initech: Field Engineer (applied): {len(PREMIUM) + 2:,} characters  `{key}`" in out
    assert "Nothing was changed: --apply cuts 1 saved posting" in out
    assert "Premium" in kept(watch, key)[0]
    out = run(capsys, "-c", str(watch), "trim-pages", "--apply").out
    assert "Cut 1 saved posting. Copy of the database:" in out
    text, saved, status = kept(watch, key)
    assert text == POSTING and status == "applied"
    assert POSTING in saved and "Premium" not in saved and "Talent Solutions" not in saved
    assert "No saved posting text holds a job site's footer." in run(capsys, "-c", str(watch), "trim-pages").out


def test_staffing_why_shows_the_wording_a_guess_rests_on(watch, capsys):
    cfg = config.load(watch)
    store = Store(cfg.state)
    store.add("Globex", "Analyst", status="queued", description="Our client is seeking an analyst in Boulder.")
    store.add("Globex", "Writer", status="queued", description="Write our docs.")
    store.add("Umbrella Staffing", "Tester", status="queued")
    store.add("Initech", "Field Engineer", status="queued", description=POSTING)
    store.close()
    out = run(capsys, "-c", str(watch), "staffing-why").out
    assert "2 jobs at 2 companies counted as a staffing firm's on a guess" in out
    why = 'text "our client is seeking" (1): Analyst Our client is seeking an analyst in Boulder.'
    assert f"Globex: 1 of 2\n  {why}" in out
    assert "Umbrella Staffing: 1 of 1\n  name \"staffing\" (1): Umbrella Staffing" in out
    assert "Initech" not in out
    got = json.loads(run(capsys, "-c", str(watch), "staffing-why", "globex", "--format", "json").out)
    assert [(c["company"], c["guessed"], c["why"][0]["rule"]) for c in got] == [("Globex", 1, "text")]
    assert "No job counts" in run(capsys, "-c", str(watch), "staffing-why", "Initech").out
