"""The boards of the companies counted as having an office near you: looked for, checked to be theirs, watched."""

import json

import pytest

from jobwatch import careersystem, cli, config, officeboards, officeverify, officewatch, sources, talentbrew, web
from jobwatch.models import Job
from jobwatch.officeverify import Company
from jobwatch.store import Store


def cfg_with(tmp_path, *counted, companies=(), extra=""):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: [" + ", ".join(companies) + "]\nfilters:\n  locations: [remote, Boulder]\n"
                    f"  nearby_offices: [{', '.join(counted)}]\nstate: state.db\n{extra}")
    return config.load(path)


def posting(company, title="Senior Widget Platform Engineer", text=None, **kw):
    return Job(source="greenhouse", company=company, id=kw.pop("id", "1"), title=title, url="https://x.example/1",
               company_name=kw.pop("company_name", company.title()), locations=["Boulder, CO"],
               description=text if text is not None else f"{company.title()} builds widgets.", **kw)


def says(answer):
    return lambda *a, **k: json.dumps(answer)


def no_model(*a, **k):
    raise officeverify.NoModel("none")


def test_only_a_counted_company_with_no_board_is_looked_for(tmp_path):
    cfg = cfg_with(tmp_path, "Initech", "Globex Bank", "Globex", "Umbrella Group", '"Hooli Staffing"',
                   companies=["greenhouse:initech", "ashby:globex", "'sitemap:careers.umbrellagroup.com'"])
    assert officeboards.unwatched(cfg) == ["Globex Bank", "Hooli Staffing"]
    assert officeboards.left_out(cfg, "Hooli Staffing") == "a staffing or recruiting agency"
    assert officeboards.longer_name_of(cfg, "Globex Bank") == "ashby:globex"


def test_a_model_no_leaves_a_same_name_board_out(tmp_path, monkeypatch):
    cfg = cfg_with(tmp_path, "Initech")
    monkeypatch.setattr(officeverify, "ask", says({"same": "no", "why": "a bakery, not the software firm"}))
    v = officeverify.verify(cfg, Company("Initech"), "greenhouse", "initech", [posting("initech")])
    assert not v.ok and "bakery" in v.why


def test_without_a_model_the_pattern_match_decides(tmp_path, monkeypatch):
    cfg = cfg_with(tmp_path, "Initech")
    monkeypatch.setattr(officeverify, "ask", no_model)
    theirs = [posting("initech"), posting("initech", id="2")]
    others = [posting("initech", text="We bake bread.", company_name=""), posting("initech", id="2")]
    assert officeverify.verify(cfg, Company("Initech"), "greenhouse", "initech", theirs).ok
    assert not officeverify.verify(cfg, Company("Initech"), "greenhouse", "initech", others).ok
    seen = Company("Initech", titles=["Senior Widget Platform Engineer"])  # a long title seen before, and named
    assert "seen from them before" in officeverify.verify(cfg, seen, "greenhouse", "initech", others).why


def lookup(monkeypatch, boards: dict, offered=(), answers=None):
    """A fake web: `boards` (name or link -> hits) for probe; a model that offers links and vouches for boards."""
    def probe(query, get=None, page=None, limited=None, untested=None, **kw):
        if page and query.startswith("https://careers."):
            page(query)
        return boards.get(query, [])
    monkeypatch.setattr(sources, "probe", probe)

    def ask(cfg, system, prompt, say, tokens=200):
        if system == officeboards.SYSTEM:
            return json.dumps({"links": list(offered), "system": ""})
        return json.dumps({"same": (answers or {}).get(prompt.split('id="')[1].split('"')[0], "yes"), "why": "so"})
    monkeypatch.setattr(officeverify, "ask", ask)


def test_a_verified_board_is_watched_and_a_doubtful_one_reported(tmp_path, monkeypatch, capsys):
    cfg = cfg_with(tmp_path, "Initech", "Globex", "Umbrella")
    lookup(monkeypatch, {"Initech": [("greenhouse", "initech", [posting("initech")])],
                         "Globex": [("greenhouse", "globex", [posting("globex")])]}, answers={"globex": "no"})
    store = Store(cfg.state)
    results = {r.name: r for r in officeboards.report(cfg, store, read=lambda url: "")}
    store.close()
    assert (results["Initech"].status, results["Initech"].entry) == ("added", "greenhouse:initech")
    assert results["Globex"].status == "doubtful" and results["Umbrella"].status == "not found"
    after = config.load(cfg.path)
    assert [(b.entry, b.name) for b in after.boards] == [("greenhouse:initech", "Initech")]
    assert "not added, greenhouse:globex is doubtful" in capsys.readouterr().out
    assert officeboards.saved(after)["globex"]["status"] == "doubtful"
    cli.main(["-c", str(cfg.path), "offices", "--boards"])
    assert "Without a board, by careers system" in capsys.readouterr().out


def test_a_careers_link_you_give_is_tried_and_still_checked(tmp_path, monkeypatch):
    cfg = cfg_with(tmp_path, "Initech")
    link = "https://work.initech.example/jobs"
    lookup(monkeypatch, {link: [("greenhouse", "itch", [posting("initech")])]})
    store = Store(cfg.state)
    [r] = officeboards.report(cfg, store, ["Initech"], read=lambda url: "", link=link)
    with pytest.raises(ValueError, match="one company"):
        officeboards.report(cfg, store, link=link)
    store.close()
    assert (r.status, r.entry) == ("added", "greenhouse:itch")


def test_a_site_that_turns_the_lookup_away_is_not_asked_again(tmp_path):
    asked = []

    def read(url):
        asked.append(url)
        raise sources.Refused("HTTP 403")
    refused, gentle = [], officeboards.Gentle(read)
    get = gentle.reader([], refused)
    for _ in range(2):
        with pytest.raises(sources.SourceError):
            get("https://careers.initech.com/jobs")
    assert len(asked) == 1 and refused == ["careers.initech.com"] * 2


def test_an_unreadable_careers_site_says_which_system_it_runs_on(tmp_path, monkeypatch):
    cfg = cfg_with(tmp_path, "Initech")
    lookup(monkeypatch, {}, offered=["https://careers.initech.com/jobs"])
    page = '<script src="https://cdn.phenompeople.com/x.js"></script>'
    store = Store(cfg.state)
    [r] = officeboards.run(cfg, store, read=lambda url: "" if url.endswith("robots.txt") else page)
    store.close()
    assert (r.status, r.system) == ("unsupported", "Phenom")
    assert "Phenom (1): Initech" in officeboards.summary([r])
    assert careersystem.of("https://initech.ultipro.com/x") == "UKG" and careersystem.of("plain words") == ""


def test_a_big_searched_board_gets_the_words_your_other_big_boards_use(tmp_path, monkeypatch):
    cfg = cfg_with(tmp_path, "Initech",
                   companies=["{board: 'amazon:amazon', search_words: [security engineer, detection]}"])
    monkeypatch.setattr(sources, "search_totals", lambda *a, **k: {"": 5000})
    r = officeboards.Result("Initech", "found", "workday:initech.wd1/External")
    board = officeboards.watch(cfg, r).boards[-1]
    assert set(board.search_words) == {"security engineer", "detection"} and r.status == "added"


def test_counting_a_company_on_the_page_looks_for_its_board(tmp_path, monkeypatch):
    cfg = cfg_with(tmp_path, "Initech")
    app = web.App(cfg.path)
    app.background = True
    monkeypatch.setattr(app, "score_in_background", lambda: None)
    heard, asked = app.events.subscribe(), []

    def run(cfg, store, names, again, progress):
        asked.extend(names)
        progress(officeboards.Result(names[0], "not found", why="no board under its name"))
    app.office_boards = officewatch.OfficeBoards(app, run)
    app.post_settings({"filters": {"locations": ["remote"], "nearby_offices": ["Initech", "Globex"]}})
    app.office_boards.wait(10)
    assert asked == ["Globex"]  # only the newly counted one
    said = [heard.get_nowait()[1] for _ in range(heard.qsize())]
    assert [d["phase"] for d in said] == ["start", "result", "end"]
    assert said[1]["line"] == "Globex: no board found (no board under its name)"


def test_a_new_boards_roles_are_read_and_counted_without_scoring(tmp_path, web, capsys):
    cfg = cfg_with(tmp_path, "Acme", companies=["greenhouse:acme"])
    store = Store(cfg.state)
    officeboards.fetch_new(cfg, store, get=web)
    out = capsys.readouterr().out
    assert "newly read roles pass your filters" in out and "need a fit score" in out
    officeboards.fetch_new(cfg, store, get=web)
    assert "has been read" in capsys.readouterr().out
    store.close()


# -- TalentBrew careers sites (sitemap boards)

PAGE = """<html><head><meta property="og:title" content="Widget Security Analyst at Initech Group">
<link href="https://tbcdn.talentbrew.com/x.css">
<script type="application/ld+json">{"@type": "JobPosting", "title": "Widget Security Analyst",
"hiringOrganization": {"name": "Enterprise Widget Office"}, "datePosted": "2026-01-02",
"description": "Guard the widgets.",
"jobLocation": [{"address": {"addressLocality": "Boulder", "addressRegion": "Colorado"}}]}</script></head>
<body><script>var job = {"IsTelecommute":"Yes"};</script></body></html>"""
HOST = "careers.initechgroup.com"
LINK = f"https://{HOST}/job/boulder/widget-security-analyst/100/200"


def test_talentbrew_job_links_and_pages_are_read():
    assert talentbrew.job_link(LINK) == ("200", "widget-security-analyst")
    assert talentbrew.job_link(f"https://{HOST}/category/widget-jobs/100/5/1") is None
    plain = f"https://{HOST}/job/boulder/baker/100/201"
    sitemap = (f"<urlset><url><loc>{plain}</loc></url><url><loc>{LINK}</loc></url></urlset>")

    def web(url):
        if url.endswith("sitemap.xml"):
            return sitemap
        if url == LINK:
            return PAGE
        raise sources.NotFound("404")
    # the cap keeps the wanted role, though the sitemap lists it last
    jobs = sources.fetch("sitemap", HOST, web, wanted=lambda t: "Security" in t, cap=1)
    [j] = list(jobs)
    assert (j.id, j.title, j.company_name, j.department) == ("200", "Widget Security Analyst", "Initech Group",
                                                             "Enterprise Widget Office")
    assert j.remote is True and j.locations == ["Boulder, Colorado"] and jobs.also == {f"sitemap:{HOST}:201"}
