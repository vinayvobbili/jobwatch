"""A wanted title in plain words matches its words in any order; regexes, quoted titles and exclusions as written."""

import pytest

from jobwatch import config, filters, sources, titlematch, titleorder
from jobwatch.models import Job


@pytest.mark.parametrize("wanted, title", [
    ("Backend Engineer", "Software Engineer, Backend"),
    ("Backend Engineer", "Senior Backend Software Engineer"),
    ("Backend Engineer", "Engineer II - Backend (Payments)"),
    ("Security Engineer", "Staff Engineer, Product Security"),
    ("Security Engineer", "Software Engineer - Security"),  # a separator, not a compound
    ("Data Engineer", "Software Engineer, Data Platform"),
    ("Product Manager", "Senior Manager, Product"),
    ("Product Manager", "Manager, Product Management - Loyalty Data"),
    ("Sales Engineer", "Engineer, Sales"),  # a role word the wanted title has itself
    ("registered nurse", "Nurse, Registered - ICU"),
    (r"C\+\+ Developer", "Developer (C++), Trading Systems"),  # as set_search escapes it
])
def test_plain_words_match_in_any_order(wanted, title):
    assert titlematch.matches(wanted, title)


@pytest.mark.parametrize("wanted, title", [
    ("Security Engineer", "Sales Engineer, Security"),  # another kind of job, same words
    ("Security Engineer", "Solutions Engineer - Security"),
    ("Security Engineer", "Customer Engineer, Security"),
    ("Product Manager", "Engineering Manager, Product Platform"),
    ("Product Manager", "Manager, Product Marketing"),
    ("Product Manager", "Program Manager, Product"),
    ("Product Manager", "Senior Product Operations Manager"),  # a wanted word made into another thing
    ("Data Engineer", "Electrical Engineer, Data Center Design"),
    ("Data Engineer", "Senior Data Privacy Engineer"),
    ("Product Manager", "Regional Event Manager, Product Showcases"),  # a manager of another kind of work
    ("Data Analyst", "Financial Analyst, Data Services"),
    ("Backend Engineer", "Software Engineer, Frontend"),
    ("Backend Engineer", "Engineering Manager, Backend"),  # words whole: Engineering isn't Engineer
    ('"Backend Engineer"', "Software Engineer, Backend"),  # quoted: as written only
    (r"\bbackend engineer\b", "Software Engineer, Backend"),  # a regex: as written only
])
def test_out_of_order_is_refused(wanted, title):
    assert not titlematch.matches(wanted, title)


def test_what_matched_as_written_still_matches():
    # sales and engineering are role words, but the title holds the wanted one as written
    assert titlematch.matches("Security Engineer", "Security Engineering Sales Lead")
    assert titlematch.matches('"Backend Engineer"', "Senior Backend Engineer")
    assert titlematch.matches("engineer", "Engineering Manager")  # one word: found inside others, as always


def test_a_chips_soc_is_not_a_security_soc():
    wanted = [r"(?=.*(secur\w*|\bsoc\b)).*\bengineer", "SOC Engineer"]
    for chip in ("AI SoC Modeling Engineer, Initech Machine Learning", "SOC Verification Engineer",
                 "SoC Platform Engineer"):
        assert titlematch.first(wanted, chip) is None, chip
    for security in ("AI SOC Engineer", "SOC Automation Engineer", "SoC Engineer, Threat Detection"):
        assert titlematch.first(wanted, security), security
    assert titlematch.matches("SOC Analyst", "SOC Analyst")
    for chips in ("SoC Engineer", r"\bsoc\b.*\bverification\b"):  # a search for chips still finds them
        assert titlematch.matches(chips, "SoC Verification Engineer"), chips


def test_filters_and_exclusions():
    f = filters.Filters(titles=["Backend Engineer"], exclude_titles=["manager", "Software Engineer"])
    assert filters.title_ok("Engineer, Backend Platform", f)
    assert not filters.title_ok("Software Engineer, Backend", f)  # an exclusion still matches only as written
    assert filters.title_ok("Engineer, Backend Software", f)
    job = Job("greenhouse", "initech", "gh:1", "Engineer - Backend", "https://initech.example/1")
    assert filters.rejection(job, f) is None
    assert filters.search_terms(filters.Filters(titles=['"Backend Engineer"', r"\bsre\b"])) == ["Backend Engineer"]


def test_a_track_is_chosen_by_its_words_in_any_order(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies: [greenhouse:initech]\nfilters: {titles: [engineer], min_salary: 150000}\n"
                    "tracks:\n- titles: [part-time instructor]\n  filters: {min_salary: 0}\n", encoding="utf-8")
    cfg = config.load(path)
    job = Job("manual", "globex", "m:1", "Instructor (Part-Time), Networking", "https://globex.example/1")
    assert not cfg.filters_for(job).min_salary


def test_find_roles_matches_the_same_way():
    jobs = [Job("greenhouse", "umbrella", f"gh:{i}", t, "https://umbrella.example") for i, t in
            enumerate(["Software Engineer, Backend", "Sales Engineer, Backend", "Data Analyst"])]
    found = sources.roles_matching("greenhouse", "umbrella", "backend engineer", jobs)
    assert [j.title for j in found] == ["Software Engineer, Backend"]


def test_title_order_counts_what_any_order_adds():
    path_cfg = config.Config.__new__(config.Config)  # only filters_for is used
    f = filters.Filters(titles=["Backend Engineer"], exclude_titles=["intern"], locations=["Boulder"])
    path_cfg.board_filters, path_cfg.tracks, path_cfg.filters = {}, [], f
    rows = [(Job("greenhouse", "initech", f"gh:{i}", t, "https://initech.example", locations=[place]),
             {"first_seen": "2026-11-30"})
            for i, (t, place) in enumerate([("Backend Engineer", "Boulder, CO"),       # matched before too
                                            ("Software Engineer, Backend", "Boulder, CO"),  # added, shows
                                            ("Engineer, Backend (Intern)", "Boulder, CO"),  # added, excluded
                                            ("Software Engineer, Backend", "Austin, TX"),   # added, elsewhere
                                            ("Sales Engineer, Backend", "Boulder, CO")])]   # refused
    c = titleorder.compare(path_cfg, rows)
    assert c.looked == 5 and not c.dropped
    assert [(j.id, why is None) for j, why in c.added] == [("gh:1", True), ("gh:2", False), ("gh:3", False)]
    assert titleorder.compare(path_cfg, rows, skip=(rows[1][0].key,)).to_dict()["added_and_shown"] == 0
    tried = titleorder.compare(path_cfg, rows, titles=["Engineer"])
    assert tried.looked == 5 and not tried.added
    assert "Added: 3 titles" in titleorder.text(c)
