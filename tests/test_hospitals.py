"""The hospitals plug-in (hospitals.py) of employers near you (nearby.py): Medicare's hospital list read for a state
and kept, grouped into health systems by name, the ones near a town picked, and each system's board looked up and
kept. The hospitals, towns and boards here are made up; nothing reaches the network (a fake list stands in for
data.cms.gov)."""

from datetime import date

import pytest

from jobwatch import hospitals, nearby, sources
from jobwatch.hospitals import Hospital
from jobwatch.models import Job

DAY = date(2026, 3, 2)


def row(name, town, zip_code, county, kind="Acute Care Hospitals"):
    return {"facility_name": name, "citytown": town, "state": "OH", "zip_code": zip_code, "countyparish": county,
            "hospital_type": kind}


ROWS = [row("RIVERBEND HEALTH NORTHSIDE HOSPITAL", "MILLBROOK", "12301", "ASHWOOD"),
        row("RIVERBEND HEALTH - FAIRVIEW CAMPUS", "FAIRVIEW", "12302", "ASHWOOD"),
        row("RIVERBEND HEALTH SYSTEM", "MILLBROOK", "12303", "ASHWOOD"),
        row("SAINT AGATHA'S HOSPITAL-WESTSIDE", "FAIRVIEW", "12304", "ASHWOOD"),
        row("ST AGATHA MEDICAL CENTER", "OAK GROVE", "67801", "BIRCHLEY"),
        row("MEMORIAL HOSPITAL", "MILLBROOK", "12305", "ASHWOOD"),
        row("MEMORIAL HOSPITAL", "OAK GROVE", "67802", "BIRCHLEY"),
        row("MILLBROOK CHILDRENS HOSPITAL", "MILLBROOK", "12306", "ASHWOOD"),
        row("MILLBROOK VA MEDICAL CENTER", "MILLBROOK", "12307", "ASHWOOD", "Acute Care - Veterans Administration"),
        row("LAKESHORE GENERAL HOSPITAL", "PORT ELLIS", "54301", "WILLOWMERE")]

ROBOTS = "User-agent: *\nCrawl-delay: 10\nDisallow: /admin/\n"


class CMS:
    """data.cms.gov's hospital list for Ohio (ROWS), and its robots.txt; `down` makes both fail."""

    def __init__(self, robots=ROBOTS):
        self.asked, self.robots, self.down = [], robots, False

    def get(self, url):
        self.asked.append(url)
        if self.down:
            raise sources.Unreachable("no network")
        assert "conditions%5B0%5D%5Bvalue%5D=OH" in url
        return {"results": ROWS, "count": len(ROWS)}

    def page(self, url):
        if self.down:
            raise sources.Unreachable("no network")
        return self.robots


def ohio():
    return [Hospital(r["facility_name"], r["citytown"], "OH", r["zip_code"], r["countyparish"], r["hospital_type"])
            for r in ROWS]


def test_hospitals_are_grouped_into_systems_by_how_their_names_start():
    grouped = hospitals.group(ohio(), here={"MILLBROOK"})
    systems = {s.name: s for s in grouped}
    assert systems["Riverbend Health"].sites == 3
    assert systems["St Agatha"].sites == 2  # Saint and St., the apostrophe and the dash aside
    # nothing distinctive: each Memorial Hospital is its own, in its own town
    assert [s.sites for s in grouped if s.name == "Memorial Hospital"] == [1, 1]
    # a name starting with a town's takes the next word: the children's hospital isn't the VA's
    assert systems["Millbrook Childrens Hospital"].why == ""
    assert systems["Millbrook VA Medical Center"].why == hospitals.USAJOBS
    assert grouped[0].name == "Riverbend Health"  # in a town named, and the largest, first


def test_near_a_town_is_its_county_and_zip_area_and_a_town_with_none_gets_them_all():
    close, has = hospitals.near(ohio(), "Millbrook")
    assert has and {h.county for h in close} == {"ASHWOOD"}
    close, has = hospitals.near(ohio(), "Oak Grove")  # Birchley county, and the 678 ZIP area
    assert {h.town for h in close} == {"OAK GROVE"}
    close, has = hospitals.near(ohio(), "Nowhere")
    assert not has and len(close) == len(ROWS)


def test_the_list_is_kept_and_an_old_one_is_used_when_the_site_is_down(tmp_path):
    cms = CMS()
    rows, note = hospitals.state_list("OH", tmp_path, cms.get, cms.page, DAY)
    assert len(rows) == len(ROWS) and not note and len(cms.asked) == 1
    hospitals.state_list("OH", tmp_path, cms.get, cms.page, date(2026, 3, 20))
    assert len(cms.asked) == 1  # fresh: not asked again
    cms.down = True
    rows, note = hospitals.state_list("OH", tmp_path, cms.get, cms.page, date(2026, 6, 1))
    assert len(rows) == len(ROWS) and "2026-03-02" in note


def test_offline_with_nothing_kept_says_so_in_plain_words(tmp_path):
    cms = CMS()
    cms.down = True
    plugin = hospitals.Hospitals(cms.get, cms.page, DAY)
    near = nearby.look(["Registered Nurse"], ["Millbrook, OH"], tmp_path, [plugin])
    assert not near.employers and near.note == hospitals.OFFLINE
    closed = CMS(robots="User-agent: *\nDisallow: /provider-data/\n")
    with pytest.raises(hospitals.Offline):
        hospitals.state_list("OH", tmp_path, closed.get, closed.page, DAY)
    assert not closed.asked  # robots.txt said no: the list isn't asked for


def test_the_systems_near_the_town_come_first_and_a_town_with_none_is_said(tmp_path):
    cms = CMS()
    plugin = hospitals.Hospitals(cms.get, cms.page, DAY)
    near = nearby.look(["Registered Nurse"], ["Millbrook, OH"], tmp_path, [plugin])
    assert near.place == "Millbrook, OH" and near.employers[0].name == "Riverbend Health"
    assert "Lakeshore General Hospital" not in [e.name for e in near.employers]  # another county and ZIP area
    near = nearby.look(["Registered Nurse"], ["Nowhere, OH"], tmp_path, [plugin])
    assert "No hospital in Nowhere" in near.note and len(near.employers) > 1
    assert not nearby.look(["Data Analyst"], ["Millbrook, OH"], tmp_path, [plugin]).employers  # not for these titles


def jobs(*titles):
    return [Job(source="greenhouse", company="x", id=str(i), title=t, url=f"https://x.example/{i}")
            for i, t in enumerate(titles)]


def test_each_systems_board_is_looked_up_once_kept_and_only_when_it_is_a_hospitals(tmp_path):
    systems = hospitals.group(ohio(), here={"MILLBROOK"})
    asked = []

    def probe(name, limited=None, unread=None, tlds=()):
        asked.append(name)
        assert tlds == hospitals.Hospitals.tlds
        if name == "Riverbend Health":
            return [("greenhouse", "riverbend", jobs("Registered Nurse", "Pharmacy Technician"))]
        if name == "St Agatha":  # a board under its name, but no clinical roles: another employer's
            return [("lever", "stagatha", jobs("Pastry Chef"))]
        if name == "Millbrook Childrens Hospital":  # clinical roles, on a billing firm's board linked from its page
            unread.add("UKG")
            return [("workday", "billingco.wd5/External", jobs("Registered Nurse"))]
        return []
    nearby.find_boards(systems, tmp_path, [hospitals.SOURCE], probe, today=DAY)
    by = {s.name: s for s in systems}
    assert by["Riverbend Health"].board == "greenhouse:riverbend"
    assert by["St Agatha"].board == "" and by["St Agatha"].why == nearby.NOT_FOUND
    assert by["Millbrook Childrens Hospital"].board == "" and "UKG" in by["Millbrook Childrens Hospital"].why
    assert "Millbrook VA Medical Center" not in asked  # USAJOBS: not looked up
    assert [i.board for i in nearby.listed(systems)] == ["greenhouse:riverbend"]
    again = hospitals.group(ohio(), here={"MILLBROOK"})
    nearby.find_boards(again, tmp_path, [hospitals.SOURCE], lambda *a, **k: pytest.fail("looked up again"), today=DAY)
    assert {s.name: s.board for s in again}["Riverbend Health"] == "greenhouse:riverbend"


def test_a_careers_page_linking_an_ats_jobwatch_doesnt_read_says_which():
    assert sources.unread_ats(["https://recruiting.ultipro.com/RIV1000/JobBoard/x", "https://example.org/"]) == {"UKG"}
    assert sources.careers_hosts("Riverbend Health", (".org",)) == ["riverbendhealth.org"]
