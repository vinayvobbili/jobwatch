"""A careers site whose sitemap lists no job pages, read from its search page (searchpage.py). Made-up data."""

import json

import pytest

from jobwatch import searchpage, sources

HOST = "www.initechcareers.com"
BASE = f"https://{HOST}"


def card(pid, title, places):
    return (f'<div><a href="/jobdetail/?jobId={pid}" data-id="{pid}0"><div class="h4">{title}</div>'
            f'<div class="text-xs">{len(places)} Locations</div><div class="h5">{title}</div>'
            f'<div class="text-xs">Platforms | {"; ".join(places)}</div></a></div>')


def results(total, *cards):
    return f'<span data-action="count">{total}</span> Results{"".join(cards)}'


def posting(pid, title, places):
    data = {"@type": "JobPosting", "title": title, "datePosted": "Dec 1, 2026",
            "hiringOrganization": {"name": "Initech LLP"}, "description": "&lt;p&gt;Build things.&lt;/p&gt;",
            "jobLocation": {"address": {"addressLocality": "Albany", "addressRegion": " NY"}}}
    return (f'<p id="jd-location">{"; ".join(places)}</p><p id="jd-jobid">{pid}</p>'
            # a real line break inside a string, as some sites write it
            f'<script type="application/ld+json">{json.dumps(data).replace("Build ", chr(10) + "Build ")}</script>')


def site(extra=None):
    pages = {
        f"{BASE}/robots.txt": "User-agent: *\nDisallow: /private.php\n",
        f"{BASE}/sitemap.xml": f"<urlset><url><loc>{BASE}/job-search/</loc></url></urlset>",
        f"{BASE}/job-search/": results(3, card(101, "Platform Director", ["Albany, NY"]),
                                       card(102, "Tax Associate", ["Boise, ID"])),
        f"{BASE}/job-search/?spage=2": results(3, card(101, "Platform Director", ["Boulder, CO"])),
        f"{BASE}/jobdetail/?jobId=101": posting(101, "Platform Director", ["Albany, NY"]),
        **(extra or {}),
    }

    def get(url):
        if url not in pages:
            raise sources.NotFound(url)
        return pages[url]
    return get


def test_a_site_with_no_job_pages_in_its_sitemap_is_read_from_its_search_page():
    [job] = sources.fetch("sitemap", HOST, get=site(), search=["director"])
    assert (job.key, job.title, job.url) == (f"sitemap:{HOST}:101", "Platform Director", f"{BASE}/jobdetail/?jobId=101")
    assert job.locations == ["Albany, NY", "Boulder, CO"]  # both results' places, not just the markup's one
    assert job.posted.date().isoformat() == "2026-12-01"
    assert job.description == "Build things."


def test_a_list_that_stops_short_of_the_sites_count_is_partial():
    first = results(50, card(101, "Platform Director", ["Albany, NY"]))
    with pytest.raises(sources.Partial) as stopped:
        sources.fetch("sitemap", HOST, get=site({f"{BASE}/job-search/": first, f"{BASE}/job-search/?spage=2": first}),
                      search=["director"])
    assert [j.id for j in stopped.value.jobs] == ["101"]


def test_a_job_link_is_read_and_a_closed_one_showing_another_job_is_not_found():
    job = sources.posting(f"{BASE}/jobdetail/?jobId=101&src=x", get=site(), hosts=[HOST])
    assert (job.id, job.title, job.locations) == ("101", "Platform Director", ["Albany, NY"])
    gone = site({f"{BASE}/jobdetail/?jobId=999": posting(101, "Platform Director", ["Albany, NY"])})
    with pytest.raises(sources.NotFound):
        sources.posting(f"{BASE}/jobdetail?jobId=999".replace("jobdetail?", "jobdetail/?"), get=gone, hosts=[HOST])


def test_a_title_ending_in_a_bare_ampersand_word_is_kept(tmp_path, capsys):
    page = results(1, card(103, "Platform Lead, R&D", ["Albany, NY"]))
    assert searchpage.cards(page, f"{BASE}/job-search/")[0][1] == "Platform Lead, R&D"
    saved = tmp_path / "page.html"
    saved.write_text(page)
    searchpage._count_saved([str(saved)])
    assert "1 results read, 1 job links" in capsys.readouterr().out


def test_no_search_page_either_says_so():
    with pytest.raises(sources.SourceError, match="job search page"):
        sources.fetch("sitemap", HOST, get=site({f"{BASE}/job-search/": "<p>Hello</p>"}))
    assert searchpage.job_id(f"{BASE}/jobdetail/?jobId=abc") is None
