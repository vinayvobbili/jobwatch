"""The Job titles card's reading of the rules (title-rules.js), run in node on plainrules' own views of made-up rules:
the "but none of" words every rule has are found once, taking one out of every rule changes only that word (the rules
read back with the rest as they were), and a rule with no name gets one from its words."""

import json
import shutil
import subprocess

import pytest

from jobwatch import plainrules

from .test_page_js import page_function

SHARED = r"sales|recruit\w*|scientist|new grad"
RULES = [
    rf"^(?!.*\b({SHARED}|owner)\b)(?=.*\b(senior|staff)\b)(?=.*\b(data|analytics)\b).*\b(engineer\w*)\b",
    rf"^(?!.*\b(owner|{SHARED}|artist)\b)(?=.*\b(senior|staff)\b)(?=.*(game\w*|graphics)).*\b(programmer|developer)\b",
    r"^(?!.*\b(sales|recruit\w*|scientist|new grad)\b).*\b(head of|director)\b",
    "Backend Engineer",  # plain words: it leaves nothing out, and doesn't stop a word being shared
]
FUNCTIONS = ("notWords", "sharedNotWords", "withoutNotWord", "ruleAutoName", "ruleLineParts", "titlesCounts",
             "chipFinds", "markPieces", "some")


def run_js(tmp_path, body: str):
    js = tmp_path / "titles.js"
    js.write_text("".join(page_function(n) + "\n" for n in FUNCTIONS) + body, encoding="utf-8")
    r = subprocess.run(["node", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_shared_words_are_found_once_and_taken_out_of_every_rule_alone(tmp_path):
    views = [plainrules.view(p, "titles") for p in RULES]
    got = run_js(tmp_path, f"""
const views = {json.dumps(views)};
const shared = sharedNotWords(views);
console.log(JSON.stringify({{
  shared: shared.map(c => c.text),
  without: views.map(v => withoutNotWord(v, "Scientist")),
  names: views.map(ruleAutoName),
  line: ruleLineParts(views[1], new Set(shared.map(c => c.text.toLowerCase()))),
  counts: titlesCounts(views, shared),
  none: sharedNotWords(views.slice(0, 1)).length,
  finds: [chipFinds("recruit…", "Recruiter"), chipFinds("…robot…", "Robotics"), chipFinds("sales", "Salesforce")],
  marks: markPieces("Staff Data Engineer, Data", ["data", "Engineer"]),
}}));
""")
    assert got["shared"] == ["sales", "recruit…", "scientist", "new grad"]  # the first rule's order; not owner
    assert got["none"] == 0  # one rule alone shares nothing
    for before, after in zip(RULES, got["without"], strict=True):
        if before == RULES[3]:
            assert after == before  # no such word: the rule as it was
            continue
        assert "scientist" not in after and after == before.replace("scientist|", "")
        reread = plainrules.view(after, "titles")
        assert reread["kind"] == "sentence"
        old = plainrules.view(before, "titles")
        assert [c["text"] for p in reread["parts"] for c in p["chips"]] == \
            [c["text"] for p in old["parts"] for c in p["chips"] if c["text"] != "scientist"]
    assert got["names"][:3] == ["Senior data engineer", "Senior game programmer", "Head of"]
    assert got["line"] == {"need": [["senior", "staff"], ["…game…", "…graphics…"], ["programmer", "developer"]],
                           "own": ["owner", "artist"]}
    assert got["counts"] == {"rules": 4, "long": 3, "shared": 4, "own": 2}
    assert got["finds"] == [True, True, False]
    assert got["marks"] == [["Staff ", False], ["Data", True], [" ", False], ["Engineer", True], [", ", False],
                            ["Data", True]]
