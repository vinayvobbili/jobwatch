"""Employers near you (nearby.py): the plug-in contract a registry of local employers meets, shown with a made-up
schools registry, and a first look that reads the employers near the person before the starter directory's. The
registries, employers and boards here are made up; nothing reaches the network."""

from datetime import date

from jobwatch import config, directory, discover, nearby
from jobwatch.models import Job
from jobwatch.nearby import Employer, Nearby
from jobwatch.store import Store

from .test_discover import greenhouse


def roles(*titles):
    return [Job(source="greenhouse", company="x", id=str(i), title=t, url=f"https://x.example/{i}")
            for i, t in enumerate(titles)]


class Schools:
    """A second plug-in, as one would be written: a registry of schools near each place, for teaching titles."""
    name = "schools"
    tlds = (".org",)

    def __init__(self, down=False):
        self.down, self.asked = down, []

    def wanted(self, titles):
        return any("teacher" in t.lower() for t in titles)

    def find(self, places, cache):
        self.asked.append(places)
        if self.down:
            return Nearby(note="Couldn't reach the schools list just now.")
        return Nearby(employers=[Employer("Millbrook Unified", 4, ["Millbrook"], "school", here=True),
                                 Employer("Globex Academy", 1, ["Fairview"], "school",
                                          look="https://globexacademy.example/careers")])

    def keep(self, name, source, board, found):
        return nearby.named_for(name, board) and any("Teacher" in j.title for j in found)


def test_a_plugin_gives_employers_near_the_places_and_the_board_finder_does_the_rest(tmp_path):
    plugin = Schools()
    near = nearby.look(["Math Teacher"], ["Millbrook, OH", "remote"], tmp_path, [plugin])
    assert plugin.asked == [[("Millbrook", "OH")]] and near.place == "Millbrook, OH"
    assert [e.name for e in near.employers] == ["Millbrook Unified", "Globex Academy"]
    assert {e.source for e in near.employers} == {"schools"}
    asked = []

    def probe(q, limited=None, unread=None, tlds=()):
        asked.append((q, tlds))
        return {"Millbrook Unified": [("greenhouse", "millbrookunified", roles("Math Teacher"))],
                "https://globexacademy.example/careers": [("lever", "hooli", roles("Math Teacher"))]}.get(q, [])
    nearby.find_boards(near.employers, tmp_path, [plugin], probe, today=date(2026, 3, 2))
    # the careers link is looked up when the registry has one, else the name; at the plug-in's own endings
    assert asked == [("Millbrook Unified", (".org",)), ("https://globexacademy.example/careers", (".org",))]
    assert [e.board for e in near.employers] == ["greenhouse:millbrookunified", ""]  # hooli isn't named for Globex
    assert nearby.look(["Nurse"], ["Millbrook, OH"], tmp_path, [plugin]).employers == []  # not for these titles


def test_a_registry_that_cant_be_reached_says_so_and_the_look_goes_on(tmp_path):
    near = nearby.look(["Math Teacher"], ["Millbrook, OH"], tmp_path, [Schools(down=True)])
    assert not near.employers and "Couldn't reach the schools list" in near.note
    assert "Add the state" in nearby.look(["Math Teacher"], ["Millbrook"], tmp_path, [Schools()]).note
    assert nearby.places(["Millbrook, OH", "remote", "Ohio", "Lyon, France"]) == [("Millbrook", "OH"), ("", "OH")]


def test_a_board_is_kept_only_when_it_is_named_for_the_employer():
    assert nearby.named_for("Riverbend Health", "riverbendhealth.wd5/External")
    assert nearby.named_for("St Agatha Medical Center", "careers-stagatha.icims.com")
    assert nearby.named_for("Riverbend Health", "riverbend")
    assert not nearby.named_for("Colorado Mental Health Hospital", "colorado")  # a state's name alone
    assert not nearby.named_for("St Agatha Medical Center", "ensemblehp.wd5/Careers")


def test_a_first_look_reads_the_employers_near_the_person_first_and_watches_the_one_hiring(web, tmp_path,
                                                                                          monkeypatch):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("filters:\n  titles: [Math Teacher]\n  locations: ['Millbrook, OH']\n"
                    "companies: []\nstate: state.db\ncache: cache\n")
    monkeypatch.setattr(directory, "load", lambda: [])
    web.responses["https://boards-api.greenhouse.io/v1/boards/millbrookunified/jobs?content=true"] = greenhouse(
        "millbrookunified", ("Math Teacher", "Millbrook, OH"))

    def probe(q, limited=None, unread=None, tlds=()):
        return [("greenhouse", "millbrookunified", roles("Math Teacher"))] if q == "Millbrook Unified" else []
    heard = []
    cfg = config.load(path)
    found = discover.run(cfg, Store(cfg.state), add=True, probe=probe, plugins=[Schools()],
                         progress=lambda p: heard.append(p.to_dict()))
    assert [f.item.name for f in found if f.matching] == ["Millbrook Unified"]
    assert {b.entry for b in config.load(path).boards} == {"greenhouse:millbrookunified"}
    assert heard[0]["phase"] == "nearby" and heard[-1]["near"]["employers"][0]["board"] == "greenhouse:millbrookunified"
    assert "Employers near Millbrook, OH: 2, 1 with a board" in discover.text(found, True, heard[-1]["near"])
    assert discover.run(config.load(path), Store(cfg.state), near=False, plugins=[Schools()]) == []
