"""The field of study read from a profile's degree line (education.field_of). Made-up data."""

import json

from jobwatch import education


def test_a_degree_named_of_its_kind_gives_the_subject_after_it_not_the_kind():
    """Seen live: "Bachelor of Technology, <subject>" filled Field of Study with "Technology", which no list holds."""
    assert education.field_of("Bachelor of Technology, Mechanical Engineering") == "Mechanical Engineering"
    assert education.field_of("Master of Engineering in Robotics") == "Robotics"
    assert education.field_of("BS in Computer Science, Security track") == "Computer Science"
    assert education.field_of("Master of Science") == ""
    edu = {"school": "Globex State University", "degree": "BS in Physics", "gpa": "3.5"}
    got = education.from_profile({"education": [edu]})
    assert got[0]["field"] == "Physics" and got[0]["gpa"] == "3.5"


def test_education_is_listed_most_recent_and_highest_first_whatever_the_profile_order():
    """Entry 1 of a form is the newest degree; of two that ended the same year, the higher one. A degree with no end
    year leaves the profile's own order (nothing says where it belongs)."""
    items = [{"school": "Globex College", "degree": "BS in Physics", "dates": "2019"},
             {"school": "Initech University", "degree": "MS in Physics", "dates": "2025"},
             {"school": "Umbrella Institute", "degree": "BS in Chemistry", "dates": "2025"}]
    assert [e["school"] for e in education.from_profile({"education": items})] == [
        "Initech University", "Umbrella Institute", "Globex College"]
    items[0]["dates"] = ""
    assert [e["school"] for e in education.from_profile({"education": items})] == [
        "Globex College", "Initech University", "Umbrella Institute"]


def test_form_years_come_from_the_profile_and_reach_the_year_boxes(tmp_path):
    """Seen live: a form's Education entry's From and To (Actual or Expected) year boxes stayed empty. The profile's
    start_year / end_year (the end falling back to `dates`) are what the plan puts in them."""
    from tests.test_extension_logic import run_js
    items = [
        {"school": "Initech University", "degree": "MS in Physics", "dates": "May 2025",
         "start_year": 2021, "end_year": "2025"},
        {"school": "Globex College", "degree": "BS in Physics", "dates": "June 2019"},
    ]
    got = education.from_profile({"education": items})
    assert [(e["start_year"], e["end_year"]) for e in got] == [("2021", "2025"), ("", "2019")]
    out = run_js(tmp_path, f"""
const edu = {json.dumps(got)};
const field = (id, kind, q, n) => ({{ id, kind, question: q, parts: ['year'], sections: ['Education ' + n],
  hint: '', options: [] }});
const fields = [];
for (const n of [1, 2]) fields.push(field('s' + n, 'text', 'School or University', n),
  field('f' + n, 'date', 'From', n), field('t' + n, 'date', 'To (Actual or Expected)', n));
const plan = JW.buildPlan(fields, {{}}, [], {{ education: edu }});
const years = plan.filter((it) => /^[ft]/.test(it.id));
console.log(JSON.stringify(years.map((it) => [it.id, it.value || '', it.source])));""")
    assert out == [["f1", "2021", "education"], ["t1", "2025", "education"],
                   ["f2", "", "none"], ["t2", "2019", "education"]]
