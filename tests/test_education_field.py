"""The field of study read from a profile's degree line (education.field_of). Made-up data."""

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
