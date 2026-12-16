"""Why a hidden role is hidden, in plain words (hiddenwhy.py): the title filter names the word that hides a title or
what the closest rule lacks, an exclusion names the company or word, a fit names the cut-off, and a place keeps its
own line. The verdict is filters.rejection's; made-up rules and roles."""

from jobwatch.filters import Filters, rejection
from jobwatch.hiddenwhy import hidden_words
from jobwatch.models import Job

DATA = (r"^(?!.*\b(sales|scientist|intern\w*)\b)(?=.*\b(senior|staff)\b)(?=.*\b(data|analytics)\b)"
        r".*\b(engineer\w*)\b")


def role(title, company="Globex"):
    return Job(source="lever", company="globex", id="1", title=title, url="https://jobs.example/globex/1",
               company_name=company, locations=["Boulder, CO"])


def words(job, f, fit=None):
    kind, why = rejection(job, f, fit)
    return kind, hidden_words(job, f, kind, why)


def test_a_title_says_the_word_that_hides_it_or_what_the_closest_rule_lacks():
    f = Filters(titles=[DATA])
    assert words(role("Staff Data Scientist Engineer"), f) == (
        "title", {"label": "title filter", "detail": "“Scientist” is a word your job titles never show"})
    kind, got = words(role("Data Engineer"), f)  # no level word
    assert kind == "title" and got["detail"].startswith("no title rule finds all its words; the closest still needs ")
    assert words(role("Office Coordinator"), f)[1]["detail"] == "none of your job titles match it"


def test_an_exclusion_names_the_company_or_word_and_a_fit_names_the_cut_off():
    assert words(role("Engineer", "Initech"), Filters(exclude_companies=["Initech"]))[1] == {
        "label": "excluded", "detail": "company 'Initech' is on your leave-out list"}
    assert words(role("Engineering Manager"), Filters(exclude_titles=["manager"]))[1]["detail"] == (
        "its title has 'manager', a word you leave out")
    assert words(role("Engineer"), Filters(min_fit=60), {"score": 38})[1] == {
        "label": "fit", "detail": "38/100, below your cut-off of 60"}


def test_a_place_keeps_its_own_line():
    f = Filters(locations=["Austin, TX"])
    kind, got = words(role("Engineer"), f)
    assert (kind, got) == ("place", {"label": "place", "detail": ""})
