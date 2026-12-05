"""The title and text filters read in plain words (plainrules.py): what each shape reads as, that a pattern nobody edits
is never changed, that an edit changes only the chip it's about, that new words are matched literally, and that a
pattern that can't be read faithfully is called advanced rather than described wrongly. Made-up patterns."""

import re

import pytest

from jobwatch import plainrules, titlematch
from jobwatch.plainrules import add, insert, try_title, view


def chips(v, role="has"):
    return [c["text"] for p in v["parts"] if p["role"] == role for c in p["chips"]]


@pytest.mark.parametrize("kind,pattern,words", [
    ("exclude_titles", r"\b(intern|new grad|apprentice)\b", ["intern", "new grad", "apprentice"]),
    ("exclude_titles", r"\btechnicians?\b", ["technician(s)"]),
    ("exclude_titles", r"\b(ios|front[- ]?end|recruit\w*)\b", ["ios", "front-end / front end / frontend", "recruit…"]),
    ("exclude_titles", "manager", ["…manager…"]),  # no edges: inside a longer word too (Submanager, managerial)
    ("exclude_titles", r"\bpen ?test\w*\b", ["pen test… / pentest…"]),
    ("exclude_titles", r"\bnetwork (engineer\w*|assurance)\b", ["network engineer…", "network assurance"]),
    ("exclude_titles", r"\bfoo\b|\bbar", ["foo", "bar…"]),
    ("exclude_titles", r"(?i)data scientist", ["…data scientist…"]),
    ("exclude_titles", r"\b(I|II)\b", ["I", "II"]),
    ("exclude_titles", r"\blevel [5-7]\b", ["level 5 / level 6 / level 7"]),
    ("exclude_text", r"\b(GPU|TPU) kernels?\b", ["GPU kernel(s)", "TPU kernel(s)"]),
    ("exclude_text", r"\bactive\b[^.\n]{0,50}\bclearance\b", ["active …up to 50 characters… clearance"]),
    ("exclude_text", r"\bstaff\b.*\bengineer\b", ["staff … engineer"]),
    ("exclude_text", r"staff.*engineer", ["…staff…engineer…"]),  # anything between, glued: "staffengineer" too
    ("exclude_text", r"\b0\s*[-–]\s*2 years of (relevant )?experience\b", ["0-2 years of (maybe relevant) experience"]),
    ("flags", r"\bon-?site (5|five) days\b",
     ["on-site 5 days / onsite 5 days", "on-site five days / onsite five days"]),
    ("flags", r"\b(full|part)[- ]time (5|five) days\b", ["(full / part)-time (5 / five) days"]),
    ("titles", r"\b(security|cloud) engineer\b", ["“security engineer”", "“cloud engineer”"]),  # regex: in order
    ("titles", r"\b(senior|staff) (security|cloud) engineer\b", ["“(senior / staff) (security / cloud) engineer”"]),
])
def test_a_pattern_reads_as_words(kind, pattern, words):
    v = view(pattern, kind)
    assert v["kind"] == "words", v.get("why")
    assert chips(v) == words
    assert v["pattern"] == pattern


@pytest.mark.parametrize("pattern,chip,anyorder", [
    ("Backend Engineer", "Backend Engineer", True),
    (r"C\+\+ Developer", "C++ Developer", True),
    (r"\b(?:RN)\b", "RN", False),
    ('"Data Engineer"', "“Data Engineer”", False),
])
def test_a_plain_title_is_one_chip_in_its_own_words(pattern, chip, anyorder):
    v = view(pattern, "titles")
    assert chips(v) == [chip] and bool(v.get("anyorder")) is anyorder


def test_a_sentence_reads_as_what_it_looks_for_and_what_it_must_or_must_not_have():
    p = r"^(?!.*\b(engineer\w*|data)\b)(?=.*\bmanager\b).*\b(director|head of)\b"
    v = view(p, "exclude_titles")
    assert v["kind"] == "sentence"
    assert chips(v) == ["director", "head of"] and chips(v, "not") == ["engineer…", "data"]
    assert chips(v, "also") == ["manager"]
    assert v["text"] == "director, head of; with one of manager; unless with engineer…, data"


def test_removing_a_chip_changes_only_that_word():
    p = r"^(?!.*\b(engineer\w*|data)\b)(?=.*\bmanager\b).*\b(director|head of)\b"
    v = view(p, "exclude_titles")
    by = {c["text"]: c["drop"] for part in v["parts"] for c in part["chips"]}
    assert by["data"] == r"^(?!.*\b(engineer\w*)\b)(?=.*\bmanager\b).*\b(director|head of)\b"
    assert by["engineer…"] == r"^(?!.*\b(data)\b)(?=.*\bmanager\b).*\b(director|head of)\b"
    assert by["manager"] == r"^(?!.*\b(engineer\w*|data)\b).*\b(director|head of)\b"  # last word: condition goes
    assert by["head of"] == r"^(?!.*\b(engineer\w*|data)\b)(?=.*\bmanager\b).*\b(director)\b"
    assert view(r"\b(intern|new grad)\b", "exclude_titles")["parts"][0]["chips"][1]["drop"] == r"\b(intern)\b"
    assert view(r"\btechnicians?\b", "exclude_titles")["parts"][0]["chips"][0]["drop"] is None  # the rule itself goes


def test_a_word_added_to_a_part_goes_in_beside_its_words():
    p = r"^(?!.*\b(engineer\w*|data)\b).*\b(director|head of)\b"
    v = view(p, "exclude_titles")
    has, no = v["parts"]
    assert insert(p, "exclude_titles", has["add_at"], "VP") == \
        r"^(?!.*\b(engineer\w*|data)\b).*\b(director|head of|VP)\b"
    assert insert(p, "exclude_titles", no["add_at"], "sales…") == \
        r"^(?!.*\b(engineer\w*|data|sales\w*)\b).*\b(director|head of)\b"
    with pytest.raises(ValueError):
        insert(p, "exclude_titles", no["add_at"], "(contract)")  # starts with a symbol: a rule of its own
    assert view(r"\bnetwork (engineer|assurance)\b", "exclude_titles")["parts"][0]["add_at"] is None


@pytest.mark.parametrize("kind,pattern", [
    ("exclude_titles", r"(?!.*product).*engineer"),  # unanchored: "Product Engineer" matches, so no "without product"
    ("exclude_titles", r"\d+ years"),
    ("exclude_titles", r"(?<=senior )engineer"),
    ("exclude_titles", r"[A-Z]{3}"),
    ("exclude_titles", r"\bc\+\+\b"),  # \b after + needs a letter next: not "the word C++"
    ("exclude_titles", r"^engineer"),  # tied to the start
    ("exclude_titles", r"engineer$"),
    ("exclude_text", r"^(?!.*senior).*\bengineer\b"),  # in a posting, ^ and .* only see the first line
    ("exclude_text", r"\b(must|need to) be an? US citizen\b(?![^.\n]{0,40}\bgreen card)"),
    ("exclude_titles", r"(?x) a b"),
    ("exclude_titles", r"engineer(ing)?{2}"),
])
def test_a_pattern_it_cant_read_faithfully_is_advanced(kind, pattern):
    v = view(pattern, kind)
    assert v["kind"] == "advanced" and v["parts"] == [] and v["pattern"] == pattern


def test_an_invalid_pattern_is_advanced_with_the_error():
    v = view("(red", "exclude_titles")
    assert v["kind"] == "advanced" and "error" in v


@pytest.mark.parametrize("kind,phrase,title", [
    ("exclude_titles", "C++", "Senior C++ Engineer"),
    ("exclude_titles", "Sr.", "Sr. Analyst"),
    ("exclude_titles", "(contract)", "Platform Engineer (Contract)"),
    ("exclude_titles", "new grad", "Software Engineer, New Grad"),
    ("exclude_titles", "recruit…", "Technical Recruiter"),
    ("exclude_text", "a+b testing", "Owns A+B testing"),
    ("flags", "on-site 5 days", "We are on-site 5 days a week"),
    ("titles", "C++ Developer", "Developer, C++"),
    ("titles", "RN", "Night Shift RN"),
    ("titles", '"Data Engineer"', "Senior Data Engineer"),
])
def test_new_words_are_matched_literally_and_read_back_as_the_same_words(kind, phrase, title):
    p = add(kind, phrase)
    assert plainrules.matches(p, kind, title)
    v = view(p, kind)
    assert v["kind"] == "words"
    shown = chips(v)[0].strip("“”")
    assert shown == phrase.strip('"'), p


def test_a_new_word_is_whole_so_intern_isnt_internal():
    p = add("exclude_titles", "intern")
    assert plainrules.matches(p, "exclude_titles", "Intern, Summer") and not plainrules.matches(
        p, "exclude_titles", "Internal Tools Engineer")
    assert add("titles", "Backend Engineer") == "Backend Engineer"  # titles keep their any-order rule
    with pytest.raises(ValueError):
        add("exclude_titles", "  …  ")


def test_every_reading_leaves_the_patterns_as_they_are():
    filters = {"titles": ["Backend Engineer", r"\b(?:RN)\b", r"^(?!.*\bsales\b).*\bengineer\b", r"\d+"],
               "exclude_titles": [r"\b(intern|new grad)\b", "manager ", "(red"],
               "exclude_text": [r"\bTS/SCI\b"], "flags": {r"\bclearance\b": "clearance"}}
    before = {k: (list(v) if isinstance(v, list) else dict(v)) for k, v in filters.items()}
    views = plainrules.views(filters)
    assert filters == before
    assert [v["pattern"] for v in views["exclude_titles"]] == before["exclude_titles"]
    assert views["flags"][0]["warning"] == "clearance"
    assert plainrules.counts(filters)["titles"] == {"rules": 4, "chips": 2, "sentences": 1, "advanced": 1}


def test_a_title_is_tried_with_the_reason_in_its_own_words():
    f = {"titles": ["Backend Engineer", r"\bplatform\b"], "exclude_titles": [r"\b(intern|new grad)\b"],
         "exclude_text": [r"\bclearance\b"]}
    assert try_title(f, "Engineer, Backend") == {
        "shown": True, "why": "Shown: it has the words of “Backend Engineer”, in another order (Job titles).",
        "rule": {"list": "titles", "index": 0}}
    out = try_title(f, "Backend Engineer Intern")
    assert out["shown"] is False and out["why"] == "Left out: it has “Intern” (Leave out titles with)."
    assert out["rule"] == {"list": "exclude_titles", "index": 0}
    assert try_title(f, "Designer")["why"] == "Left out: none of your job titles match it."
    assert try_title({}, "Designer")["shown"] is True


def test_examples_show_what_a_rule_finds_in_the_saved_jobs():
    titles = ["Senior Platform Engineer", "Platform Engineering Manager", "Product Designer",
              "Senior Platform Engineer"]
    ex = plainrules.examples(r"^(?!.*\bmanager\b).*\bplatform engineer\b", "titles", titles)
    assert [e["title"] for e in ex["found"]] == ["Senior Platform Engineer"] and ex["found_n"] == 1
    assert [e["title"] for e in ex["near"]] == ["Platform Engineering Manager"]
    text = plainrules.examples(r"\bclearance\b", "exclude_text", postings=[
        ("Analyst", "Must hold an active clearance."), ("Engineer", "Remote friendly.")])
    assert text["found_n"] == 1 and "clearance" in text["found"][0]["said"]


def test_the_rules_command_reads_the_watchlist(tmp_path, capsys):
    import yaml

    from jobwatch import cli
    path = tmp_path / "jobwatch.yaml"
    path.write_text(yaml.safe_dump({"companies": [], "filters": {
        "titles": ["Backend Engineer"], "exclude_titles": [r"\b(intern|new grad)\b", r"\d+ years"],
        "labels": {r"\d+ years": "Years asked for"}}}))
    cli.main(["-c", str(path), "rules"])
    out = capsys.readouterr().out
    assert "intern, new grad" in out and "“Years asked for”: advanced rule" in out
    cli.main(["-c", str(path), "rules", "--counts"])
    assert "2 rules; 2 words as chips, 0 sentences, 1 advanced" in capsys.readouterr().out
    cli.main(["-c", str(path), "rules", "--try", "Backend Engineer Intern"])
    assert capsys.readouterr().out.strip() == "Left out: it has “Intern” (Leave out titles with)."


@pytest.mark.parametrize("pattern", [
    r"\b(intern|new grad)\b", r"^(?!.*\b(engineer\w*|data)\b).*\b(director|head of)\b", r"\bpen ?test\w*\b",
    r"\b(I|II)\b", r"\blevel [5-7]\b",
])
def test_the_parse_is_pythons_own(pattern):
    """The self-check passes on what is read, so it isn't what makes these words."""
    tree = plainrules.parse(pattern)
    assert re.compile(plainrules._emit(tree))
    assert titlematch.exact(pattern) == pattern
