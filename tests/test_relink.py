"""`jobwatch relink KEY URL`: a job tracked from a LinkedIn alert gets the posting link a recruiter sent as its own,
keeping the LinkedIn link as its second, with the posting's text read from the new link. Its status, applied day, notes,
next step and follow-up never change. Every company, link and posting here is made up."""

import json

import pytest

from jobwatch import cli, config, relink, sources
from jobwatch.store import Store

from .test_alerts import emailed

LINKEDIN = "https://www.linkedin.com/jobs/view/1/"
POSTING = "https://initech.breezy.example/p/9f3a-principal-engineer?state=published"
TEXT = ("We are hiring a Principal Engineer to design the reporting platform behind Initech's banking tools. You will "
        "lead a small team, write Python and Rust, and own the on-call rotation for the data platform. ") * 2

BREEZY_PAGE = f"""<!doctype html><html><head><title>Principal Engineer</title>
<script>window.config = {{"tracking": "do not show this"}};</script><style>.x {{ color: red }}</style></head>
<body><nav><a href="/">All jobs</a></nav>
<div class="description"><h1>Principal Engineer</h1><p>{TEXT}</p><ul><li>5+ years of Python</li></ul></div>
<footer>Powered by a hiring tool</footer></body></html>"""

JSON_LD_PAGE = ('<html><head><script type="application/ld+json">'
                + json.dumps({"@type": "JobPosting", "title": "Principal Engineer", "description": TEXT,
                              "hiringOrganization": {"name": "Initech"}}) + "</script></head><body>hi</body></html>")


@pytest.fixture
def pages(monkeypatch, web):
    """Pages by address, served in place of the web (robots.txt allows everything); anything else is a 404."""
    served = {POSTING: BREEZY_PAGE}
    asked = []

    def get(url, timeout=30):
        asked.append(url)
        if url.endswith("/robots.txt"):
            return ""
        if url not in served:
            raise sources.NotFound(url)
        return served[url]

    monkeypatch.setattr(sources, "get_text", get)
    get.served, get.asked = served, asked
    return get


@pytest.fixture
def cfg(watchlist):
    return config.load(watchlist)


@pytest.fixture
def store(cfg):
    s = Store(cfg.state)
    yield s
    s.close()


def applied_job(store, text=""):
    """A LinkedIn alert's job, applied to on a day, with a note, a next step and a follow-up day."""
    key = emailed(store, "Initech", "Principal Engineer")
    store.set_status([key], "applied", "2026-11-20: applied by hand", on="2026-11-20")
    store.track(key, next_step="recruiter call Tuesday", follow_up="2026-12-02")
    if text:
        store.set_description(key, text)
    return key


def run(cfg_path, *argv):
    cli.main(["-c", str(cfg_path), "relink", *argv])


def test_relink_keeps_everything_else_and_the_old_link_as_the_second(store, cfg, watchlist, pages, capsys):
    key = applied_job(store)
    before = store.find(key)[1]
    run(watchlist, key, POSTING, "--reason", "from the recruiter")
    out = capsys.readouterr().out
    job, rec = store.find(key)
    assert job.url == POSTING and rec["alert_url"] == LINKEDIN and job.key == key
    assert "We are hiring a Principal Engineer" in job.description and "do not show this" not in job.description
    assert "Powered by" not in job.description and "All jobs" not in job.description
    for field in ("status", "applied_at", "next_step", "follow_up", "round"):
        assert rec[field] == before[field]
    assert rec["note"].startswith(before["note"])
    assert rec["note"].endswith(f"link set to initech.breezy.example, from the recruiter (the old link was {LINKEDIN})")
    assert "characters read from initech.breezy.example" in out and f"also on: {LINKEDIN}" in out
    assert "unchanged: key, status" in out


def test_the_page_s_job_posting_markup_is_read_first(store, cfg, watchlist, pages):
    pages.served[POSTING] = JSON_LD_PAGE
    key = applied_job(store)
    r = relink.relink(cfg, store, key, POSTING)
    assert r.text == "saved" and store.find(key)[0].description == TEXT.strip()


def test_text_from_a_file_is_used_without_reading_the_link(store, cfg, watchlist, pages, tmp_path):
    key = applied_job(store)
    f = tmp_path / "posting.txt"
    f.write_text("Pasted: lead the platform team. " * 10, encoding="utf-8")
    run(watchlist, key, POSTING, "--text", str(f))
    assert store.find(key)[0].description.startswith("Pasted: lead the platform team.")
    assert POSTING not in pages.asked


def test_a_link_that_cannot_be_read_still_sets_the_link_and_leaves_the_old_text(store, cfg, watchlist, pages, capsys):
    key = applied_job(store, text="What LinkedIn showed: build reporting tools. " * 8)
    old_text = store.find(key)[0].description
    gone = "https://initech.breezy.example/p/0000-gone"
    run(watchlist, key, gone)
    out = capsys.readouterr().out
    job, rec = store.find(key)
    assert job.url == gone and rec["alert_url"] == LINKEDIN
    assert job.description == old_text
    assert "not read from the link" in out and f"the {len(old_text):,} characters there stay" in out


def test_a_failed_read_of_a_job_with_no_text_says_it_has_none(store, cfg, pages):
    key = applied_job(store)
    r = relink.relink(cfg, store, key, "https://initech.breezy.example/p/0000-gone")
    assert r.text == "unread" and "no posting text" in relink.summary(r) and store.find(key)[0].description == ""


def test_text_read_from_the_new_link_replaces_what_linkedin_showed(store, cfg, pages):
    key = applied_job(store, text="What LinkedIn showed. " * 20)
    r = relink.relink(cfg, store, key, POSTING)
    assert r.text == "replaced" and "We are hiring" in store.find(key)[0].description


def test_text_from_the_company_s_own_page_is_kept_unless_asked_to_replace(store, cfg, pages):
    key = applied_job(store, text="The company's own text. " * 20)
    store.set_url(key, "https://globex.example/careers/old")
    store.set_alert_url(key, LINKEDIN)
    r = relink.relink(cfg, store, key, POSTING)
    assert r.text == "kept" and store.find(key)[0].description.startswith("The company's own text.")
    assert POSTING not in pages.asked


def test_drop_old_leaves_no_second_link_but_the_note_keeps_it(store, cfg, watchlist, pages):
    key = applied_job(store)
    run(watchlist, key, POSTING, "--drop-old")
    _, rec = store.find(key)
    assert not rec["alert_url"] and LINKEDIN in rec["note"]


def test_a_second_link_already_kept_stays(store, cfg, pages):
    key = applied_job(store)
    store.set_alert_url(key, "https://www.indeed.com/viewjob?jk=abc")
    store.set_url(key, "https://globex.example/careers/old")
    r = relink.relink(cfg, store, key, POSTING)
    assert r.also_on == "" and "already https://www.indeed.com/viewjob?jk=abc" in relink.summary(r)
    rec = store.find(key)[1]
    assert rec["alert_url"] == "https://www.indeed.com/viewjob?jk=abc"
    assert "the old link was https://globex.example/careers/old" in rec["note"]


def test_a_link_that_is_another_jobs_is_refused_naming_it(store, cfg, watchlist, pages):
    key = applied_job(store)
    other = store.add("Initech", "Principal Engineer II", url=POSTING, status="queued").key
    before = store.find(key)
    with pytest.raises(SystemExit) as e:
        run(watchlist, key, POSTING)
    assert other in str(e.value) and "jobwatch dupes" in str(e.value)
    assert store.find(key) == before
    with pytest.raises(ValueError, match=other):  # tracking in the query is the same link
        relink.relink(cfg, store, key, POSTING + "&utm_source=mail")


def test_a_job_s_own_link_is_refused(store, cfg):
    key = applied_job(store)
    with pytest.raises(ValueError, match="already has that link"):
        relink.relink(cfg, store, key, LINKEDIN)


def with_login(*login: str) -> str:
    """A link with a user name (and password) in it, put together here so no file holds one written out."""
    return "https://" + ":".join(login) + "@" + "initech.example" + "/p/1"


@pytest.mark.parametrize("url, why", [
    ("ftp://initech.example/p/1", "starting http://"),
    ("initech.example/p/1", "starting http://"),
    ("javascript:alert(1)", "starting http://"),
    (with_login("alice", "pw"), "sign-in"),
    (with_login("alice"), "sign-in"),
    ("https://initech/p/1", "no host name"),
    ("https://initech.example/p 1", "space"),
    ("", "give the new link"),
])
def test_a_link_that_is_not_a_plain_web_address_is_refused(store, cfg, pages, url, why):
    key = applied_job(store)
    before = store.find(key)
    with pytest.raises(ValueError, match=why):
        relink.relink(cfg, store, key, url)
    assert store.find(key) == before and not pages.asked


def test_a_missing_key_fails_clearly(watchlist, pages):
    with pytest.raises(SystemExit, match="no job matches"):
        run(watchlist, "manual:nobody:nothing", POSTING)


def test_a_job_from_a_board_is_refused(store, cfg, pages):
    from jobwatch.models import Job

    job = Job(source="greenhouse", company="initech", id="7", title="Principal Engineer",
              url="https://job-boards.greenhouse.io/initech/jobs/7", company_name="Initech")
    store.keep(job)
    with pytest.raises(ValueError, match="comes from its board"):
        relink.relink(cfg, store, job.key, POSTING)


def test_a_dry_run_reads_the_link_and_records_nothing(store, cfg, watchlist, pages, capsys):
    key = applied_job(store)
    before = store.find(key)
    run(watchlist, key, POSTING, "--dry-run")
    out = capsys.readouterr().out
    assert out.startswith("Dry run: nothing recorded.") and "characters read from" in out
    assert store.find(key) == before


def test_a_page_with_only_a_menu_and_a_robots_ban_are_not_taken_for_a_posting(store, cfg, pages):
    pages.served[POSTING] = "<html><body><nav>Jobs</nav><div>Sign in to see this job</div></body></html>"
    key = applied_job(store)
    r = relink.relink(cfg, store, key, POSTING)
    assert r.text == "unread" and "no posting text on it" in r.why and store.find(key)[0].description == ""
    with pytest.raises(sources.SourceError, match=r"robots\.txt doesn't allow"):
        sources.page_text(POSTING, lambda url, timeout=30: "User-agent: *\nDisallow: /p/" if "robots" in url else "x")


PAID_TEXT = (TEXT + "\nCompensation and Work Arrangement\n"
             "- $180,000 annual base salary target, plus bonus and equity.\n- Remote.\n")


def test_the_posted_pay_is_read_from_the_new_text_when_the_job_has_none(store, cfg, watchlist, pages, capsys):
    pages.served[POSTING] = f"<html><body><div class='description'><p>{PAID_TEXT}</p></div></body></html>"
    key = applied_job(store)
    run(watchlist, key, POSTING, "--dry-run")
    assert "posted pay: $180K, read from the text" in capsys.readouterr().out
    assert store.find(key)[0].pay() == ""  # a dry run records nothing
    run(watchlist, key, POSTING)
    assert "posted pay: $180K, read from the text" in capsys.readouterr().out
    assert store.find(key)[0].pay() == "$180K"


def test_a_posted_pay_the_job_has_is_never_overwritten_by_relink(store, cfg, pages, tmp_path):
    key = applied_job(store)
    job = store.find(key)[0]
    job.set_pay(150_000, 196_000, "USD")
    store.update(job)
    r = relink.relink(cfg, store, key, POSTING, text=PAID_TEXT)
    assert (r.pay_state, r.pay) == ("kept", "$150K–$196K") and "already set, unchanged" in relink.summary(r)
    assert store.find(key)[0].pay() == "$150K–$196K"


def test_a_text_that_states_no_pay_says_so(store, cfg, pages):
    key = applied_job(store)
    r = relink.relink(cfg, store, key, POSTING)
    assert (r.pay_state, r.pay) == ("none", "") and "posted pay: none (the text states no pay)" in relink.summary(r)
    assert store.find(key)[0].pay() == ""


def test_repay_reads_the_pay_from_the_saved_text_only_when_there_is_none(store, cfg, watchlist, capsys):
    key = applied_job(store, text=TEXT)
    job = store.find(key)[0]
    job.description = PAID_TEXT  # text saved by a version that did not read a single base figure
    store.update(job)
    assert store.find(key)[0].pay() == ""
    cli.main(["-c", str(watchlist), "repay", key])
    assert f"{key}: posted pay set to $180K, read from its posting text" in capsys.readouterr().out
    assert store.find(key)[0].pay() == "$180K"
    cli.main(["-c", str(watchlist), "repay", key])
    assert "already $180K; left as it is" in capsys.readouterr().out


def test_repay_says_when_the_text_states_no_pay_or_there_is_none(store, cfg, watchlist, capsys):
    plain, empty = applied_job(store, text=TEXT), emailed(store, "Globex", "Staff Engineer")
    cli.main(["-c", str(watchlist), "repay", plain])
    assert "the posting text states no pay" in capsys.readouterr().out
    cli.main(["-c", str(watchlist), "repay", empty])
    assert "no posting text to read a pay from" in capsys.readouterr().out


def test_repay_reads_a_pay_from_text_given_and_keeps_the_saved_text(store, cfg, watchlist, capsys, tmp_path):
    """The pay a posting's page shows outside its description (Indeed's header) never reached the saved text."""
    key = applied_job(store, text=TEXT)
    given = tmp_path / "pay.txt"
    given.write_text("Nothing here but words.")
    cli.main(["-c", str(watchlist), "repay", key, "--text", str(given)])
    assert "the text given states no pay" in capsys.readouterr().out
    given.write_text("Pay: $150,000 - $160,000 a year")
    cli.main(["-c", str(watchlist), "repay", key, "--text", str(given)])
    assert f"{key}: posted pay set to $150K–$160K, read from the text given" in capsys.readouterr().out
    job = store.find(key)[0]
    assert job.pay() == "$150K–$160K" and job.description == TEXT.strip()


def test_the_page_s_relink_keeps_the_old_link_and_refuses_in_plain_words(store, cfg, pages):
    from jobwatch.relinkweb import post_relink
    from jobwatch.web import ApiError, App

    key = applied_job(store)
    app = App(cfg.path)
    got = post_relink(app, {"key": key, "url": POSTING})
    assert got["also_on"] == LINKEDIN and got["url"] == POSTING and "Also on" in got["said"]
    assert store.find(key)[0].url == POSTING and store.find(key)[1]["alert_url"] == LINKEDIN
    with pytest.raises(ApiError, match="already has that link"):
        post_relink(app, {"key": key, "url": POSTING})
    with pytest.raises(ApiError, match="no job matches"):
        post_relink(app, {"key": "manual:nobody:nothing", "url": POSTING})


def test_a_linkedin_link_is_not_read(store, cfg, pages):
    key = applied_job(store)
    store.set_url(key, "https://globex.example/careers/old")
    r = relink.relink(cfg, store, key, "https://www.linkedin.com/jobs/view/987/")
    assert r.text == "unread" and "signed-in browser" in r.why and not pages.asked
