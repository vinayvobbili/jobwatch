"""Avature careers portals: postings listed from the portal's sitemap (or its RSS feed, or its search page), read from
their pages."""

import re
from pathlib import Path

import pytest

from jobwatch import sources
from jobwatch.models import Job
from jobwatch.watch import still_open

from .conftest import FakeWeb

FIXTURES = Path(__file__).parent / "fixtures"
# A made-up Initech portal, laid out like a real one: the sitemap index (es_ES listed first here, to show en_US
# is picked), the en_US sitemap with a few non-posting pages and five postings, the RSS feed for one search,
# and one posting's page.
INDEX = (FIXTURES / "avature_sitemap_index.xml").read_text(encoding="utf-8")
SITEMAP = (FIXTURES / "avature_sitemap.xml").read_text(encoding="utf-8")
FEED = (FIXTURES / "avature_feed.xml").read_text(encoding="utf-8")
PAGE = (FIXTURES / "avature_job.html").read_text(encoding="utf-8")

BOARD = "careers.initech.example/careers"
FDE = "https://careers.initech.example/en_US/careers/JobDetail/Senior-Platform-Engineer/31415"
FEED_SEARCH = "https://careers.initech.example/careers/SearchJobs/feed/?search=platform"

# A posting on another company's portal, trimmed: other labels (Location, Business Area), no date, no og:url.
BLOOMBERG = "https://bloomberg.avature.net/careers/JobDetail/Buyside-Pre-Sales-Engineer-OMS-Enterprise-Sales-" \
            "Financial-Solutions/45161"
BLOOMBERG_PAGE = """<html><head>
<meta property="og:title" content="Buyside Pre Sales Engineer (OMS), Enterprise Sales - Financial Solutions" />
<meta property="og:url" content="" />
<meta name="Description" content="" />
</head><body><main>
<article class="article article--details " >
  <div class="article__content"><div class="article__content__view">
    <div class="article__content__view__field article__content__view__field__value--font">
      <div class="article__content__view__field__value">
        Buyside Pre Sales Engineer (OMS), Enterprise Sales - Financial Solutions
      </div>
    </div>
  </div></div>
</article>
<article class="article article--details regular-fields--cols-2Z regular-fields-label--inline" >
  <div class="article__content"><div class="article__content__view">
    <div class="article__content__view__field ">
      <div class="article__content__view__field__label">Location</div>
      <div class="article__content__view__field__value">London</div>
    </div>
    <div class="article__content__view__field ">
      <div class="article__content__view__field__label">Business Area</div>
      <div class="article__content__view__field__value">Sales and Client Service</div>
    </div>
    <div class="article__content__view__field ">
      <div class="article__content__view__field__label">Ref #</div>
      <div class="article__content__view__field__value">10054428</div>
    </div>
  </div></div>
</article>
<article class="article article--details " >
  <div class="article__header " ><div class="article__header__text">
    <h2 class="article__header__text__title title title--04">Description &amp; Requirements</h2>
  </div></div>
  <div class="article__content"><div class="article__content__view">
    <div class="article__content__view__field tf_replaceFieldVideoTokens field--rich-text">
      <div class="article__content__view__field__value">
        <div><strong>What's the role?&nbsp;</strong></div><div><br></div><div>We are seeking an experienced \
Pre-Sales Engineer / Solutions Architect with a deep knowledge of buyside workflows, particularly in order \
management solutions (OMS).&nbsp;</div>
      </div>
    </div>
  </div></div>
</article>
</main></body></html>"""


# A made-up portal laid out like a big firm's: fields as field-title/field-value spans, places in the header, the
# posting's details as JobPosting markup (whose title og:title wraps in "Check out this job at ..."), and stock
# sections (accommodations, benefits) after the job's own text.
GLOBEX_BOARD = "apply.globex.example/careers"
GLOBEX = "https://apply.globex.example/en_US/careers/JobDetail/Agentic-AI-Engineer-Widgets/424242"
GLOBEX_LD = ('{"@context":"https:\\/\\/schema.org\\/","@type":"JobPosting",'
             '"title":"Agentic AI Engineer \\u2014 Widgets",'
             '"description":"Globex is building agents for widgets.\\n\\n\\tWork you\\u2019ll do\\n\\n\\t\\u2022 Build '
             'agents with LangGraph.\\n\\n\\tThe estimated base salary range is $150,000-$300,000.",'
             '"hiringOrganization":{"@type":"Organization","name":"Globex"},"datePosted":"2026-06-09",'
             '"validThrough":"2027-01-29T00:00"}')
# The first of the page's two JobPostings: named by an internal requisition title, its text the page's HTML
GLOBEX_INTERNAL_LD = ('{"@context":"http://schema.org","@type":"JobPosting","datePosted":"2026-06-09",'
                      '"title":"US Widgets Services-Agentic AI Engineer-Widgets-GLBX",'
                      '"description":"<p>Globex is building agents for widgets.</p>","validThrough":"2027-01-29"}')


def globex_page(ld=True):
    return f"""<html><head>
<meta property="og:title" content="Check out this job at Globex, Agentic AI Engineer — Widgets" />
<meta property="og:url" content="{GLOBEX}" />
</head><body><main>
<article class="article article--details article--grow">
  <div class="article__header"><div class="article__header__text">
    <h2 class="article__header__text__title article__header__text__title--4">Agentic AI Engineer — Widgets</h2>
    <div class="article__header__text__subtitle"><span>Data</span> | <span>Data and Analytics</span></div>
    <div class="article__header__text__subtitle">
      <a class="link toggleLocations toggleLocations--show">Same job available in 2 locations</a>
<div class="article__header--locations article__header--locations article__header--locations-none" >
    <div class="fluid-cols fluid-cols--cols2">
        <p class="paragraph">Denver, Colorado, United States</p>
        <p class="paragraph">Springfield, Illinois, United States</p>
    </div>
</div></div>
  </div></div>
</article>
<article class="article article--details"><div class="article__content"><div class="article__view">
  <div class="article__view__item view--row no-label view--rich-text">
    <span data-map="item-title" class="field-title"> </span>
    <span data-map="item-value" class="field-value"><p>Globex is building agents for widgets.</p>
      <p><span>Work you’ll do</span></p><ul><li>Build agents with LangGraph.</li></ul>
      <p>The estimated base salary range is $150,000-$300,000.</p></span>
  </div>
  <div class="article__view__item view--row view--rich-text">
    <span data-map="item-title" class="field-title"></span>
    <span data-map="item-value" class="field-value"><p>Benefits: Globex offers a stock benefits section.</p></span>
  </div>
  <div class="article__view__item ">
    <span data-map="item-title" class="field-title">Work type</span>
    <span data-map="item-value" class="field-value">Hybrid</span>
  </div>
  <div class="article__view__item visibility--hidden">
    <span data-map="item-title" class="field-title">Job ID</span>
    <span data-map="item-value" class="field-value">424242</span>
  </div>
</div></div></article>
</main>
{'<script type="application/ld+json">' + GLOBEX_INTERNAL_LD + '</script>' if ld else ''}
{'<script type="application/ld+json">' + GLOBEX_LD + '</script>' if ld else ''}
</body></html>"""


def initech_web(**more):
    return FakeWeb({
        f"https://{BOARD}/sitemap_index.xml": INDEX,
        "https://careers.initech.example/en_US/careers/sitemap.xml": SITEMAP,
        FDE: PAGE,
        "https://careers.initech.example/careers/JobDetail/Senior-Platform-Engineer/31415": PAGE,  # redirects to en_US
        **more,
    })


def test_avature_lists_postings_from_the_sitemap_and_reads_the_wanted_ones():
    web = initech_web()
    jobs = {j.id: j for j in sources.fetch("avature", BOARD, web, search=["platform"],
                                           wanted=lambda t: t == "Senior Platform Engineer")}
    assert set(jobs) == {"27182", "29979", "31415"}
    fde = jobs["31415"]
    assert fde.key == f"avature:{BOARD}:31415" and fde.title == "Senior Platform Engineer" and fde.url == FDE
    assert fde.locations == ["Golden, Colorado, United States of America"] and fde.remote is None
    assert (fde.company_name, fde.department) == ("initech", "Engineering")
    assert fde.posted.date().isoformat() == "2026-09-30"
    assert (fde.salary_min, fde.salary_max, fde.currency) == (140_000, 210_000, "USD")
    assert "Terraform" in fde.description and "PAY TRANSPARENCY" in fde.description
    assert "REQ-0003" not in fde.description  # labeled fields are the job's details, not its text
    assert fde.description.count("* United States of America") == 1  # the hidden copies are left out
    sr = jobs["27182"]  # listed, not read: its title is the one in its link
    assert sr.title == "Sr Platform Engineer REMOTE" and sr.description == "" and sr.company_name == "initech"
    assert web.calls == [f"https://{BOARD}/sitemap_index.xml", "https://careers.initech.example/en_US/careers/sitemap.xml",
                         FDE]


def test_avature_without_search_terms_lists_every_posting():
    jobs = sources.fetch("avature", BOARD, initech_web(), wanted=lambda t: False)
    assert sorted(j.id for j in jobs) == ["14142", "16180", "27182", "29979", "31415"]
    assert all(not j.description for j in jobs)
    assert len(sources.fetch("avature", BOARD, initech_web(), wanted=lambda t: False, cap=2)) == 2


def test_avature_known_postings_are_not_read_again():
    known = Job(source="avature", company=BOARD, id="31415", title="Senior Platform Engineer", url=FDE,
                description="read before")
    web = initech_web()
    jobs = sources.fetch("avature", BOARD, web, search=["platform"], known={known.key: known})
    assert next(j for j in jobs if j.id == "31415") is known and FDE not in web.calls


def test_reread_reads_a_boards_stored_postings_again(tmp_path, monkeypatch):
    from jobwatch import config
    from jobwatch.store import Store
    from jobwatch.watch import fetch_all

    path = tmp_path / "jobwatch.yaml"
    path.write_text(f"companies:\n  - {{source: avature, board: {BOARD}, name: Initech}}\n"
                    "filters:\n  titles: [platform]\nstate: state.db\ncache: cache\n")
    cfg, web = config.load(path), initech_web()
    monkeypatch.setattr(sources, "get_text", web)
    store = Store(cfg.state)
    reads = lambda: sum(u == FDE for u in web.calls)  # noqa: E731
    fetch_all(cfg, store)
    fetch_all(cfg, store)
    assert reads() == 1  # stored: not read again
    fetch_all(cfg, store, reread=("initech",))
    assert reads() == 2
    with pytest.raises(ValueError, match="no watched board named globex"):
        fetch_all(cfg, store, reread=("Globex",))


def test_a_portal_without_postings_in_its_sitemap_is_read_from_its_feed():
    web = FakeWeb({f"https://{BOARD}/sitemap_index.xml": INDEX,
                   "https://careers.initech.example/en_US/careers/sitemap.xml": "", FEED_SEARCH: FEED})
    jobs = {j.id: j for j in sources.fetch("avature", BOARD, web, search=["platform"], wanted=lambda t: False)}
    assert set(jobs) == {"27182", "31415"}  # the feed's search found "Application Developer" in its text only
    assert jobs["27182"].title == "Sr. Platform Engineer - REMOTE"
    assert jobs["27182"].posted.date().isoformat() == "2026-07-28"
    assert jobs["31415"].url == "https://careers.initech.example/careers/JobDetail/Senior-Platform-Engineer/31415"


def search_page(*results) -> str:
    """A portal's public search page: each (link, title) result links to its posting by title, then by Apply."""
    return "<html><body>" + "".join(f'<h3><a class="link" href="{link}">{title}</a></h3><a href="{link}">Apply</a>'
                                    for link, title in results) + "</body></html>"


def search_url(offset: int, term: str = "platform") -> str:
    return f"https://{BOARD}/SearchJobs/?search={term}&jobRecordsPerPage=50&jobOffset={offset}"


EMPTY_LISTS = {f"https://{BOARD}/sitemap_index.xml": INDEX,
               "https://careers.initech.example/en_US/careers/sitemap.xml": "", FEED_SEARCH: ""}


def test_a_portal_whose_sitemap_and_feed_are_empty_is_read_from_its_search_page_page_by_page():
    first = search_page((FDE, "Senior Platform Engineer"),
                        ("/en_US/careers/JobDetail/Platform-Lead/27183", "Platform Lead"),  # relative links too
                        ("/en_US/careers/JobDetail/Platform-Ops/27184?qtvc=abc", "Platform Ops"))  # robots: never
    web = FakeWeb({**EMPTY_LISTS, search_url(0): first,
                   search_url(2): search_page(("https://careers.initech.example/en_US/careers/JobDetail?jobId=27185",
                                               "Platform &amp; Data Engineer")),
                   search_url(3): search_page()})
    jobs = {j.id: j for j in sources.fetch("avature", BOARD, web, search=["platform"], wanted=lambda t: False)}
    assert {i: j.title for i, j in jobs.items()} == {"31415": "Senior Platform Engineer", "27183": "Platform Lead",
                                                     "27185": "Platform & Data Engineer"}  # the title, not "Apply"
    assert jobs["27183"].url == "https://careers.initech.example/en_US/careers/JobDetail/Platform-Lead/27183"
    assert web.calls[-3:] == [search_url(0), search_url(2), search_url(3)]  # on until a page brings nothing new


def test_the_search_page_stops_at_the_cap_and_at_a_page_with_nothing_new():
    one = search_page((FDE, "Senior Platform Engineer"))
    web = FakeWeb({**EMPTY_LISTS, search_url(0): one, search_url(1): one})  # a portal that ignores jobOffset
    jobs = sources.fetch("avature", BOARD, web, search=["platform"], wanted=lambda t: False)
    assert [j.id for j in jobs] == ["31415"]
    assert web.calls[-2:] == [search_url(0), search_url(1)]
    web = FakeWeb({**EMPTY_LISTS, search_url(0): search_page((FDE, "Senior Platform Engineer"),
                                                             ("/en_US/careers/JobDetail/Platform-Lead/27183", "Lead"))})
    assert len(sources.fetch("avature", BOARD, web, search=["platform"], wanted=lambda t: False, cap=1)) == 1


def test_a_portal_with_more_results_than_the_page_limit_is_listed_that_far_and_a_trace_says_so(monkeypatch):
    steps: list[dict] = []
    monkeypatch.setattr(sources, "STEPS", steps)
    monkeypatch.setattr(sources, "AVATURE_PAGES", 2)
    pages = {search_url(0): search_page((FDE, "Senior Platform Engineer"),
                                        ("/en_US/careers/JobDetail/Platform-Lead/27183", "Platform Lead")),
             search_url(2): search_page(("/en_US/careers/JobDetail/Platform-Ops/27184", "Platform Ops")),
             search_url(3): search_page(("/en_US/careers/JobDetail/Platform-QA/27186", "Platform QA"))}
    jobs = sources.fetch("avature", BOARD, FakeWeb({**EMPTY_LISTS, **pages}), search=["platform"],
                         wanted=lambda t: False)
    assert len(jobs) == 3  # the third page is never asked for
    by_step = {}
    for s in steps:
        by_step.setdefault(s["step"], []).append(s)
    assert [s["new_roles"] for s in by_step["search page"]] == [2, 1]
    assert by_step["search page"][0]["job_links"] == 4  # each result links to its posting twice
    assert by_step["search page limit"] == [{"step": "search page limit", "term": "platform", "pages": 2, "roles": 3}]
    assert by_step["avature listed"][0]["via"] == "search page"


def test_nothing_is_noted_unless_a_trace_is_kept():
    assert sources.STEPS is None
    sources.note("anything", x=1)
    assert sources.STEPS is None


def test_a_search_page_behind_a_bot_check_is_blocked():
    web = FakeWeb({**EMPTY_LISTS, search_url(0): '<html><div id="challenge-container"></div></html>'})
    with pytest.raises(sources.Refused, match=re.escape(sources.CHALLENGED)):
        sources.fetch("avature", BOARD, web, search=["platform"])


def test_a_portal_with_an_empty_feed_has_no_roles():
    """Not "no element found": some portals list their roles on another site and answer the feed with nothing (and
    have no search page)."""
    web = FakeWeb({f"https://{BOARD}/sitemap_index.xml": INDEX,
                   "https://careers.initech.example/en_US/careers/sitemap.xml": "",
                   f"https://{BOARD}/SearchJobs/feed/": ""})
    assert sources.fetch("avature", BOARD, web) == []


@pytest.mark.parametrize("url, expected", [
    (FDE, ("avature", BOARD)),
    ("https://careers.initech.example/careers/JobDetail/Senior-Platform-Engineer/31415", ("avature", BOARD)),
    ("careers.initech.example/en_US/careers/SearchJobs/?search=platform", ("avature", BOARD)),
    ("https://initech.avature.net/en_US/careers", ("avature", "initech.avature.net/careers")),
    (BLOOMBERG, ("avature", "bloomberg.avature.net/careers")),
    ("https://initech.avature.net/", None),
    ("https://www.initech.example/us/en/", None),
])
def test_avature_links(url, expected):
    assert sources.detect(url) == expected


def test_an_avature_link_is_read_from_its_page():
    web = initech_web()
    job = sources.posting(FDE + "?qtvc=abc123#top", web)  # robots.txt rules out qtvc=: it's dropped
    assert job.key == f"avature:{BOARD}:31415" and job.salary_max == 210_000 and job.description
    assert all("qtvc" not in u for u in web.calls)
    assert sources.posting(FDE.replace("/en_US", ""), web).id == "31415"
    assert sources.posting("https://careers.initech.example/en_US/careers/SearchJobs", web) is None
    detail = "https://careers.initech.example/en_US/careers/JobDetail"
    assert sources._posting_id("avature", f"{detail}?jobId=31415") == "31415"
    with pytest.raises(sources.NotFound):  # a closed posting's page is Avature's 404 error page
        sources.posting("https://careers.initech.example/en_US/careers/JobDetail/Senior-Platform-Engineer/1", web)
    with pytest.raises(sources.SourceError):
        sources._avature_get("https://careers.initech.example/careers/SearchJobs?qtvc=abc", web)
    assert sources.careers_url("avature", BOARD) == "https://careers.initech.example/careers/SearchJobs"
    with pytest.raises(sources.SourceError):
        sources.fetch("avature", "careers.initech.example", web)


def test_other_portals_name_their_fields_differently():
    job = sources.posting(BLOOMBERG, FakeWeb({BLOOMBERG: BLOOMBERG_PAGE}))
    assert job.title == "Buyside Pre Sales Engineer (OMS), Enterprise Sales - Financial Solutions"
    assert job.url == BLOOMBERG
    assert job.locations == ["London"] and job.department == "Sales and Client Service"
    assert job.company_name == "bloomberg" and job.posted is None and job.salary_min is None
    assert "order management solutions" in job.description and "10054428" not in job.description


def test_hiring_locations_in_the_text_are_places_too():
    """Some portals' Location field names one place and the text the rest, so the place filter sees them all."""
    url = "https://umbrella.avature.net/careers/JobDetail/Buyside-Pre-Sales-Engineer/778"
    role = "<div><strong>What's the role?"
    page = BLOOMBERG_PAGE.replace(role, "<div>HIRING LOCATIONS: London, Boulder - CO, Reno - NV</div>" + role)
    job = sources.posting(url, FakeWeb({url: page}))
    assert job.locations == ["London", "Boulder, CO", "Reno, NV"]
    # a job read before this counted them gets them from its kept text, without reading its page again
    kept = Job(source="avature", company=BOARD, id="31415", title="Senior Platform Engineer", url=FDE,
               locations=["London"], description="HIRING LOCATIONS: London, Boulder - CO")
    web = initech_web()
    jobs = sources.fetch("avature", BOARD, web, search=["platform"], known={kept.key: kept})
    assert next(j for j in jobs if j.id == "31415").locations == ["London", "Boulder, CO"] and FDE not in web.calls


@pytest.mark.parametrize("text, places", [
    ("HIRING LOCATIONS: Dayton - OH, Boise - ID, Tulsa - OK", ["Dayton, OH", "Boise, ID", "Tulsa, OK"]),
    ("Hiring location: Boulder, CO; Reno, NV.", ["Boulder, CO", "Reno, NV"]),
    ("We are hiring in many locations: soon", []),
])
def test_hiring_location_lines(text, places):
    from jobwatch.text import hiring_locations
    assert hiring_locations(text) == places


def test_a_labeled_text_field_is_the_posting_text():
    url = "https://umbrella.avature.net/careers/JobDetail/Buyside-Pre-Sales-Engineer/777"
    rich = 'field--rich-text">\n'
    page = BLOOMBERG_PAGE.replace(rich, rich + '<div class="article__content__view__field__label">'
                                               'Job Description and Requirements</div>\n')
    assert page != BLOOMBERG_PAGE
    job = sources.posting(url, FakeWeb({url: page}))
    assert "order management solutions" in job.description and "10054428" not in job.description


def test_a_portal_with_field_spans_and_jobposting_markup_is_read():
    job = sources.posting(GLOBEX, FakeWeb({GLOBEX: globex_page()}))
    assert job.key == f"avature:{GLOBEX_BOARD}:424242"
    assert job.title == "Agentic AI Engineer — Widgets"  # the markup's, not og:title's "Check out this job at"
    assert job.locations == ["Denver, Colorado, United States", "Springfield, Illinois, United States"]
    assert job.posted.date().isoformat() == "2026-06-09"
    assert (job.salary_min, job.salary_max) == (150_000, 300_000)
    assert job.description.startswith("Globex is building agents for widgets.")
    assert "• Build agents with LangGraph." in job.description and "\t" not in job.description
    assert "stock benefits" not in job.description and "424242" not in job.description


def test_field_spans_alone_give_the_text_and_labeled_fields():
    job = sources.posting(GLOBEX, FakeWeb({GLOBEX: globex_page(ld=False)}))
    assert "Build agents with LangGraph." in job.description and "424242" not in job.description  # hidden
    assert "Hybrid" not in job.description  # a labeled field: a detail, not the text
    assert job.locations[0] == "Denver, Colorado, United States" and job.salary_max == 300_000


def test_a_page_with_no_posting_on_it_is_unreadable_not_closed():
    blank = "<html><body><main><p>Something went wrong. Try again later.</p></main></body></html>"
    web = FakeWeb({GLOBEX: blank})
    with pytest.raises(sources.SourceError) as e:
        sources.posting(GLOBEX, web)
    assert not isinstance(e.value, sources.NotFound) and "couldn't read" in str(e.value)
    job = Job(source="avature", company=GLOBEX_BOARD, id="424242", title="Agentic AI Engineer", url=GLOBEX)
    with pytest.raises(sources.SourceError):  # check_postings reports this as unknown, not closed
        still_open(job, web)


def test_a_field_span_portal_is_a_board():
    assert sources.detect(GLOBEX) == ("avature", GLOBEX_BOARD)
    index = ('<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap>'
             '<loc>https://apply.globex.example/en_US/careers/sitemap.xml</loc></sitemap></sitemapindex>')
    sitemap = ('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
               '<url><loc>https://apply.globex.example/en_US/careers/JobDetail</loc></url>'
               f'<url><loc>{GLOBEX}</loc></url>'
               '<url><loc>https://apply.globex.example/en_US/careers/JobDetail/Tax-Manager/424243</loc></url>'
               '</urlset>')
    web = FakeWeb({f"https://{GLOBEX_BOARD}/sitemap_index.xml": index,
                   "https://apply.globex.example/en_US/careers/sitemap.xml": sitemap, GLOBEX: globex_page()})
    jobs = {j.id: j for j in sources.fetch("avature", GLOBEX_BOARD, web, wanted=lambda t: "Agentic" in t)}
    assert set(jobs) == {"424242", "424243"} and jobs["424242"].salary_max == 300_000
    assert jobs["424243"].description == ""  # listed, not read


def test_avature_is_found_by_name_and_its_jobs_checked():
    web = initech_web(**{"https://initech.avature.net/careers/sitemap_index.xml": INDEX})
    hits = sources.probe("Initech", web)  # initech.avature.net's portal lives on careers.initech.example
    assert [(s, b, sources.open_roles(j)) for s, b, j in hits] == [("avature", BOARD, "5")]
    assert not any(s == "avature" for s, _, _ in sources.probe("Globex", web))
    job = sources.posting(FDE, web)
    assert still_open(job, web) is True
    job.url = "https://careers.initech.example/en_US/careers/JobDetail/Senior-Platform-Engineer/1"
    assert still_open(job, web) is False
