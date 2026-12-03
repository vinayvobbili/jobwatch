"""Company logos (logos.py): the company's site from its jobs, the icon from the site, and the page's /logo/ route."""

from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import pytest

from jobwatch import logos, sources
from jobwatch.alerts import Robots
from jobwatch.models import Job
from jobwatch.store import Store

from .conftest import TOKEN, FakeWeb, request

PNG = b"\x89PNG\r\n\x1a\n" + bytes(40)
ICO = b"\x00\x00\x01\x00" + bytes(40)


def job(company="Acme", board="acme", url="https://boards.greenhouse.io/acme/jobs/1", text=""):
    return Job(source="greenhouse", company=board, id="1", title="Engineer", url=url, company_name=company,
               description=text)


class Bytes(FakeWeb):
    """get_bytes: serves bytes, 404s everything else."""


def finder(pages: dict, files: dict):
    get = FakeWeb({"https://acme.com/robots.txt": "", **pages})
    return dict(get=get, get_bytes=Bytes(files), robots=Robots(get)), get


def test_the_site_is_one_the_jobs_point_to_whose_name_is_the_company():
    jobs = [job(text="See https://www.acme.com/about and careers.acme.com, or eeoc.gov and https://linkedin.com/x"),
            job(url="https://careers.acme.com/jobs/2")]
    assert logos.sites(jobs) == [("acme.com", False)]
    assert logos.sites([job(company="Globex", board="globex", text="globexcorp.com")]) == [
        ("globexcorp.com", False), ("globex.com", True)]
    # A Workday board's name isn't a name to guess a domain from
    wd = job(company="Initech", board="initech.wd1/InitechCareers")
    assert logos.sites([wd]) == [("initech.com", True)]
    assert logos.site_of("www.acme.co.uk") == "acme.co.uk" and logos.site_of("jobs.eu.acme.com") == "acme.com"


def test_icons_biggest_first_then_the_favicon():
    html = ('<link rel="icon" href="/f-16.png" sizes="16x16"><link rel=apple-touch-icon href="/touch.png">'
            '<link rel="shortcut icon" href="https://cdn.acme.com/f.svg"><link rel="mask-icon" href="/m.svg">'
            '<link rel="stylesheet" href="/s.css"><link rel="icon" href="data:image/png;base64,xx">')
    assert logos.icons(html, "https://acme.com/") == [
        "https://cdn.acme.com/f.svg", "https://acme.com/touch.png", "https://acme.com/f-16.png",
        "https://acme.com/favicon.ico"]


def test_only_an_image_is_kept_by_its_bytes():
    assert logos.image_type(PNG) == "image/png" and logos.image_type(ICO) == "image/x-icon"
    assert logos.image_type(b'<?xml version="1.0"?>\n<svg xmlns="x"></svg>') == "image/svg+xml"
    assert logos.image_type(b"<!doctype html><html>not found</html>") is None


def test_find_takes_the_first_icon_that_is_an_image():
    kw, _ = finder({"https://acme.com/": '<link rel="icon" href="/a.png" sizes="64x64">'},
                   {"https://acme.com/a.png": b"<html>oops</html>", "https://acme.com/favicon.ico": ICO})
    assert logos.find([job(text="acme.com")], **kw) == ("acme.com", "image/x-icon", ICO)


def test_a_guessed_domain_must_name_the_company_and_robots_is_obeyed():
    kw, _ = finder({"https://acme.com/": "<title>Domain for sale</title>"}, {"https://acme.com/favicon.ico": ICO})
    assert logos.find([job()], **kw) == ("", "", b"")
    kw, _ = finder({"https://acme.com/": "<title>Acme | Rockets</title>"}, {"https://acme.com/favicon.ico": ICO})
    assert logos.find([job()], **kw)[0] == "acme.com"
    kw, get = finder({"https://acme.com/robots.txt": "User-agent: *\nDisallow: /\n"},
                     {"https://acme.com/favicon.ico": ICO})
    assert logos.find([job(text="acme.com")], **kw) == ("", "", b"")
    assert get.calls == ["https://acme.com/robots.txt"]


def test_a_site_that_refuses_finds_nothing():
    kw, _ = finder({"https://acme.com/": sources.Refused("HTTP 403")}, {})
    assert logos.find([job(text="acme.com")], **kw) == ("", "", b"")


def test_a_name_with_an_ampersand_is_guessed_without_it_too():
    gi = job(company="Globex & Initech", board="globexinitech.wd1/Careers")
    assert logos.sites([gi]) == [("globexinitech.com", True), ("globexandinitech.com", True)]


def test_a_long_names_guess_is_taken_when_its_home_page_turns_programs_away():
    """A CDN's bot check 403s the home page, so it can't name the company: a long name is trusted anyway,
    a short one (acme.com could be anyone's) isn't."""
    kw, _ = finder({"https://umbrella.com/": sources.Refused("HTTP 403")}, {"https://umbrella.com/favicon.ico": ICO})
    umbrella = job(company="Umbrella", board="umbrella.wd1/Jobs")
    assert logos.find([umbrella], **kw) == ("umbrella.com", "image/x-icon", ICO)
    kw, _ = finder({"https://acme.com/": sources.Refused("HTTP 403")}, {"https://acme.com/favicon.ico": ICO})
    said = []
    assert logos.find([job(board="acme.wd1/Jobs")], **kw, say=said.append) == ("", "", b"")
    assert said == ["acme.com: couldn't read its home page (HTTP 403)",
                    "acme.com: a guess from the name, and its home page doesn't name the company (nothing read)"]


def test_an_icon_on_a_cdn_is_part_of_the_page_whatever_the_cdns_robots_says():
    kw, _ = finder({"https://acme.com/": '<link rel="icon" href="https://cdn.example.net/acme/a.png">',
                    "https://cdn.example.net/robots.txt": "User-agent: *\nDisallow: /\n"},
                   {"https://cdn.example.net/acme/a.png": PNG})
    assert logos.find([job(text="acme.com")], **kw) == ("acme.com", "image/png", PNG)


def test_a_logo_given_by_hand_is_an_image_and_outlives_a_look_up_that_finds_nothing(tmp_path, monkeypatch):
    (tmp_path / "a.png").write_bytes(PNG)
    (tmp_path / "a.html").write_text("<html>not found</html>")
    assert logos.read_image(str(tmp_path / "a.png")) == ("", "image/png", PNG)
    assert logos.read_image("https://cdn.example.net/x/a.png", Bytes({"https://cdn.example.net/x/a.png": ICO})) == (
        "example.net", "image/x-icon", ICO)
    with pytest.raises(ValueError, match="isn't an image"):
        logos.read_image(str(tmp_path / "a.html"))
    monkeypatch.setattr(logos, "PAUSE", 0)
    monkeypatch.setattr(logos, "due", lambda kept, now=None: True)
    store = Store(tmp_path / "state.db")
    store.save_logo("acme", "", "image/png", PNG)
    kw, _ = finder({"https://acme.com/": sources.Refused("HTTP 403")}, {})
    assert logos.look_up(store, ["Acme"], [job(text="acme.com")], **kw) == ["acme"]
    assert store.logo("acme")[:3] == ("", "image/png", PNG)
    store.close()


def test_look_up_keeps_what_it_found_and_waits_before_asking_again(tmp_path, monkeypatch):
    monkeypatch.setattr(logos, "PAUSE", 0)
    store = Store(tmp_path / "state.db")
    kw, get = finder({"https://acme.com/": "Acme"}, {"https://acme.com/favicon.ico": PNG})
    assert logos.look_up(store, ["Acme", "Acme, Inc.", "Nobody"], [job(text="acme.com")], **kw) == ["acme"]
    site, ctype, body, _ = store.logo("acme")
    assert (site, ctype, body) == ("acme.com", "image/png", PNG) and store.logo("nobody") is None
    asked = len(get.calls)
    assert logos.look_up(store, ["Acme"], [job()], **kw) == [] and len(get.calls) == asked
    store.save_logo("globex", "", "", b"")
    later = datetime.now(UTC) + logos.MISSING + timedelta(hours=1)
    assert not logos.due(store.logo("globex")) and logos.due(store.logo("globex"), later)
    assert not logos.due(store.logo("acme"), later) and logos.due(None)
    store.close()


def test_the_page_shows_a_kept_logo_and_asks_for_one_it_lacks(server, watchlist, monkeypatch):
    monkeypatch.setattr(sources, "get_bytes", Bytes({}))
    store = Store(watchlist.parent / "state.db")
    store.save_logo("acme", "acme.com", "image/png", PNG)
    store.close()
    status, body, headers = request(server, "GET", f"/logo/{TOKEN}/{quote('Acme, Inc.')}", with_headers=True)
    assert (status, body, headers["Content-Type"]) == (200, PNG, "image/png")
    assert headers["Content-Security-Policy"] == "sandbox" and "max-age" in headers["Cache-Control"]
    # No logo is a 204 with no body (the page shows initials; a 404 would be a red line in the console per company).
    assert request(server, "GET", f"/logo/{TOKEN}/Globex") == (204, b"")
    assert request(server, "GET", f"/logo/wrong/{quote('Acme')}")[0] == 403
    page = request(server, "GET", "/")[1].decode()
    assert "/logo/${TOKEN}/${encodeURIComponent(name)}" in page and 'el.classList.add("logo")' in page
    # A name with its initials beside it gets the company's logo; the page encodes its "/" in the address.
    store = Store(watchlist.parent / "state.db")
    store.save_logo("umbrellagarden", "umbrellagarden.com", "image/png", PNG)
    store.close()
    assert request(server, "GET", f"/logo/{TOKEN}/{quote('Umbrella Garden / TUG', safe='')}") == (200, PNG)


@pytest.mark.parametrize("name", [
    "The Umbrella Garden", "Umbrella Garden / TUG", "The Umbrella Garden/TUG", "Umbrella Garden (UG)",
    "TUG / The Umbrella Garden", "UG (Umbrella Garden)", "The Umbrella Garden, Inc. (T.U.G.)"])
def test_a_companys_initials_beside_its_name_do_not_make_it_another_company(name):
    assert logos.key(name) == "umbrellagarden"


def test_initials_with_an_ampersand_or_a_skipped_word_count():
    assert logos.key("Globex & Initech (G&I)") == logos.key("Globex & Initech")
    assert logos.key("Bank of Umbrella / BU") == logos.key("Bank of Umbrella")


@pytest.mark.parametrize("name", [
    "Globex / Initech", "Umbrella Garden / XYZ", "Umbrella Garden (Remote)", "Umbrella Garden (EU)",
    "Umbrella Garden / ug", "Globex / TG", "Umbrella Garden (YC W30)"])
def test_another_name_beside_a_companys_is_not_taken_for_its_initials(name):
    assert logos.without_alias(name) == name


def test_a_name_with_its_initials_is_looked_up_as_the_company(tmp_path, monkeypatch):
    """A job from an alert, with no link: the domain guessed is the company's name, not the name and initials."""
    monkeypatch.setattr(logos, "PAUSE", 0)
    alert = Job(source="manual", company="umbrella-garden-tug", id="1", title="Engineer", url="",
                company_name="Umbrella Garden / TUG")
    assert logos.sites([alert]) == [("umbrellagarden.com", True)]
    store = Store(tmp_path / "state.db")
    kw, _ = finder({"https://umbrellagarden.com/robots.txt": "", "https://umbrellagarden.com/": "Umbrella Garden"},
                   {"https://umbrellagarden.com/favicon.ico": PNG})
    assert logos.look_up(store, ["Umbrella Garden / TUG", "The Umbrella Garden"], [alert], **kw) == ["umbrellagarden"]
    assert store.logo(logos.key("The Umbrella Garden"))[2] == PNG
    store.close()
