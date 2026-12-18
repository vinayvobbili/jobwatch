"""Work authorization and sponsorship questions: a legal answer is given only to a plain wording, never guessed. Also
what a submitted form's capture keeps (chrome-extension/logic.js)."""
# ruff: noqa: E501  (the cases are tables of form text)

import json

from jobwatch import legalanswers
from jobwatch.models import Job

from .test_extension_logic import needs_node, run_js

NEEDS, MAY, LEFT, OTHER = "needs_sponsorship", "work_authorized", "", None
WORDINGS = {
    # the sponsorship question, with or without the word: a yes means "I need your help to work"
    "Will you require work authorization of any type?": NEEDS,
    "Do you now, or will you later, require work authorization?": NEEDS,
    "Will you need any new employment authorization to take this role?": NEEDS,
    "Will you require authorization to work in Canada?": NEEDS,
    "Will you now or in the future require visa sponsorship?": NEEDS,
    "Do you require sponsorship to maintain your work authorization?": NEEDS,
    "Visa sponsorship required?": NEEDS,
    "I will require sponsorship now or in the future": NEEDS,
    # may you work: a yes means "I may"
    "Are you legally authorized to work in the United States?": MAY,
    "Do you have the right to work in the UK?": MAY,
    "Are you eligible to lawfully work in this country?": MAY,
    "Do you currently hold work authorization for the US?": MAY,
    # inverted, two questions in one, or something else: the person's to answer
    "Can you work without sponsorship?": LEFT,
    "Are you authorized to work in the US without sponsorship?": LEFT,
    "Can you work for us without requiring work authorization?": LEFT,
    "Please confirm you do not require sponsorship": LEFT,
    "I will not need work authorization from an employer": LEFT,
    "Are you authorized to work here, and will you require sponsorship?": LEFT,
    "Are you authorized to work, or do you require work authorization?": LEFT,
    "Are you unable to work without a visa?": LEFT,
    "What is your work authorization status?": LEFT,
    "Do you require a work permit?": LEFT,
    "Do you need to provide proof of work authorization?": LEFT,
    "Have you ever required visa sponsorship?": LEFT,
    "Are you currently on a visa?": LEFT,
    "Do you require tuition sponsorship?": LEFT,
    # "may you work" asked as "will you be able to", around a need for sponsorship: read as the sponsorship question,
    # a "No" (no sponsorship needed) answered "I won't be able to work"
    "Will you be able to work in the US with no sponsorship required?": LEFT,
    "Would you be able to work in Freedonia free of any sponsorship requirement?": LEFT,
    "Do you have the ability to work here with no visa sponsorship needed?": LEFT,
    "Is sponsorship not required for you to work in the US?": LEFT,
    "Select No if you will require visa sponsorship now or in the future": LEFT,
    "Answer Yes only if you do not need sponsorship": LEFT,
    "Will you require visa sponsorship now or in the future? Please answer yes or no.": NEEDS,
    "Will you be able to provide proof of eligibility to work in the US?": MAY,
    "Will you now or in the future require sponsorship for employment visa status (e.g. H-1B)?": NEEDS,
    # a question, then only what it means: read alone, unless the rest asks again or turns it around
    ("Will you now or later require immigration support to keep U.S. work authorization? Support here covers any"
     " certification or filing the employer makes for a temporary visa. If you will need such support, please answer"
     " Yes."): NEEDS,
    "Are you authorized to work in the US? Sponsorship is not offered for this role.": MAY,
    "Are you authorized to work in the US? If not, will you require sponsorship.": LEFT,
    "Will you require sponsorship? Answer No if you hold a green card.": LEFT,
    "Do you require sponsorship? Have you ever been sponsored?": LEFT,
    # no legal question at all
    "How many years of experience do you have with Visa's card network?": OTHER,
    "Which sponsor of a project did you report to?": OTHER,
    "Why do you want to work here?": OTHER,
}


@needs_node
def test_only_a_plain_wording_is_read(tmp_path):
    got = run_js(tmp_path, f"const q = {json.dumps(list(WORDINGS))};"
                           "console.log(JSON.stringify(Object.fromEntries(q.map(t => [t, JW.readLegal(t)]))));")
    assert got == WORDINGS


@needs_node
def test_a_job_location_question_fills_for_a_job_in_your_country_and_says_why_when_it_cannot(tmp_path):
    """"... to work in this location?" is about the job's country: filled when that is yours, else left with the reason.
    A row answered by hand on the page leaves "Need you", and comes back when emptied."""
    got = run_js(tmp_path, """
const details = { needs_sponsorship: 'no', country: 'United States' };
const fields = [{ id: '0:f1', kind: 'buttons', options: ['Yes', 'No'], required: true, type: '', hint: '', autocomplete: '',
  question: 'Will you now or in the future require sponsorship for employment visa status to work in this location?' }];
const plan = (jobCountry) => JW.buildPlan(fields, details, [], { jobCountry });
const unknown = plan('');
const blank = () => JW.leftBlank(unknown).length;
const steps = [blank()];
for (const [frame, on] of [[1, true], [0, true], [0, false]]) { JW.answeredOnPage(unknown, frame, { f1: on }); steps.push(blank()); }
console.log(JSON.stringify({ us: [plan('United States')[0].value, plan('United States')[0].checked], note: unknown[0].note, steps }));""")
    assert got["us"] == ["No", True]
    assert "doesn't know which country this job is in" in got["note"]
    assert got["steps"] == [1, 1, 0, 1]


@needs_node
def test_a_job_listed_in_your_country_and_another_takes_your_answer_for_this_location(tmp_path):
    """The bug: a posting in two countries had no one country, so "this location" was left, though one of them was
    yours. Not listed, or no country told at all, stays the person's to answer."""
    job = Job(source="ashby", company="initech", id="1", title="Engineer", url="",
              locations=["Remote - US, United States", "Remote - Canada"])
    listed = legalanswers.job_countries(job)
    assert listed == ["canada", "united states"]
    got = run_js(tmp_path, f"const listed = {json.dumps(listed)};" + """
const fields = [{ id: 'a', kind: 'buttons', options: ['Yes', 'No'], required: true, type: '', hint: '', autocomplete: '',
  question: 'Will you now or in the future require sponsorship for employment visa status to work in this location?' }];
const plan = (country, jobCountries) => JW.buildPlan(fields, { needs_sponsorship: 'no', country }, [], { jobCountry: '', jobCountries })[0];
console.log(JSON.stringify([['United States', listed], ['Germany', listed], ['United States', []]].map(([c, l]) => plan(c, l).value)));""")
    assert got == ["No", "", ""]


@needs_node
def test_the_plan_answers_the_plain_one_and_flags_the_rest(tmp_path):
    """The bug: "Will you require work authorization of any type?" read as "may you work", whose answer is the
    opposite. An inverted wording is left blank, whatever an earlier form was told, and listed as left blank; so is
    one naming a country when the settings hold none (see the Canada test below)."""
    got = run_js(tmp_path, """
const details = { work_authorized: 'yes', needs_sponsorship: 'no' };
const radio = (id, question) => ({ id, kind: 'radio', question, options: ['Yes', 'No'], required: true, type: 'radio', hint: 'needs sponsorship', autocomplete: '' });
const fields = [radio('a', 'Will you require work authorization of any type?'), radio('b', 'Can you work without sponsorship?'),
  radio('c', 'Are you authorized to work in Canada?')];
const past = [{ question: 'Can you work without sponsorship?', answer: 'Yes' }, { question: 'Are you authorized to work in Mexico?', answer: 'Yes' }];
const plan = JW.buildPlan(fields, details, past, {});
const unset = JW.buildPlan(fields.slice(0, 1), {}, [], {})[0];
console.log(JSON.stringify({ rows: plan.map((r) => [r.id, r.key, r.value, r.source, r.checked, r.legal]),
  blank: JW.leftBlank(plan).map((r) => r.id), unset: [unset.value, unset.checked, /jobwatch Settings/.test(unset.note)] }));""")
    assert got == {"rows": [["a", "needs_sponsorship", "No", "details", True, True],
                            ["b", None, "Yes", "past", False, True],  # offered from the very same question, never ticked
                            ["c", None, "", "none", False, True]],
                   "blank": ["b", "c"], "unset": ["", False, True]}


@needs_node
def test_a_sponsorship_question_with_its_long_definition_after_it_gets_your_answer(tmp_path):
    """Seen live: the question, then a paragraph on what "support" covers (naming "certification") and "please answer
    Yes" if you need it, all in one label. Too long and naming another kind of help, it was left to the person."""
    got = run_js(tmp_path, """
const q = 'Will you now or later require immigration support to keep U.S. work authorization? Support here covers any '
  + 'documentation, certification or filing the employer makes for any temporary visa status, including but not limited '
  + 'to the usual student and specialty visas, now or in the future. If you will need such support or sponsorship, please answer "Yes."';
const fields = [{ id: 'a', kind: 'combobox', question: q, options: ['Select One', 'Yes', 'No'], required: true, hint: '', autocomplete: '' }];
const [row] = JW.buildPlan(fields, { needs_sponsorship: 'no', country: 'United States' }, [], {});
console.log(JSON.stringify([row.key, row.value, row.checked]));""")
    assert got == ["needs_sponsorship", "No", True]


@needs_node
def test_another_countrys_right_to_work_is_left_to_you(tmp_path):
    """The bug: settings for someone in the US answered "Are you authorized to work in Canada?" Yes, and an earlier
    answer to the same words was offered too. The settings answer only for their own country: a question naming
    another, or about "this country" for a job in another, is left blank with a note saying why."""
    got = run_js(tmp_path, """
const details = { country: 'USA', work_authorized: 'yes', needs_sponsorship: 'no' };
const radio = (id, question) => ({ id, kind: 'radio', question, options: ['Yes', 'No'], required: true, type: 'radio', hint: '', autocomplete: '' });
const fields = [radio('ca', 'Are you authorized to work in Canada?'), radio('us', 'Are you legally authorized to work in the U.S.?'),
  radio('here', 'Will you require sponsorship to work in the country in which this job is located?')];
const past = [{ question: 'Are you authorized to work in Canada?', answer: 'Yes', company: 'Globex' }];
const row = (r) => [r.id, r.value, r.source, r.checked];
const inCanada = JW.buildPlan(fields, details, past, { jobCountry: 'Canada' });
const inUS = JW.buildPlan(fields, details, past, { jobCountry: 'United States' });
const noCountry = JW.buildPlan(fields.slice(1, 2), { work_authorized: 'yes' }, [], { jobCountry: 'United States' });
console.log(JSON.stringify({ canada: inCanada.map(row), us: inUS.map(row), notes: inCanada.map((r) => r.note),
  unset: noCountry.map(row), blank: JW.leftBlank(inCanada).map((r) => r.id) }));""")
    assert got["canada"] == [["ca", "", "none", False], ["us", "Yes", "details", True], ["here", "", "none", False]]
    assert got["us"] == [["ca", "", "none", False], ["us", "Yes", "details", True], ["here", "No", "details", True]]
    assert got["notes"][0] == "Left to you: it asks about Canada, and your settings answer only for United States."
    assert got["notes"][2] == "Left to you: this job is in Canada, and your settings answer only for United States."
    assert got["unset"] == [["us", "Yes", "details", True]]  # no country set: the job's, plainly named, still fills
    assert got["blank"] == ["ca", "here"]


@needs_node
def test_a_bare_yes_picks_no_option_that_says_more_than_one_thing(tmp_path):
    got = run_js(tmp_path, """
console.log(JSON.stringify([JW.optionIndex('Yes', ['Yes, I am a citizen', 'Yes, I will need sponsorship', 'No']),
  JW.optionIndex('No', ['Yes', 'No, I will not', 'No']), JW.optionIndex('Yes', ['Select...', 'Yes, I am', 'No'])]));""")
    assert got == [-1, 2, 1]


@needs_node
def test_what_a_form_filled_in_steps_has_sent(tmp_path):
    """A later step adds to the earlier ones; what is asked again, or a file box shown again empty, is as it is now."""
    got = run_js(tmp_path, """
const first = JW.mergeSent({}, { pairs: [{ question: 'LinkedIn profile', answer: 'https://example.com/in/jordan' }, { question: 'Nickname', answer: 'Jo' }],
  files: [{ kind: 'resume', name: 'r.pdf', b64: 'eA==' }], boxes: ['resume'], asked: ['LinkedIn profile', 'Nickname'] });
const second = JW.mergeSent(first, { pairs: [{ question: 'Do you require sponsorship?', answer: 'No' }], asked: ['Do you require sponsorship?', 'Nickname'], boxes: [] });
const removed = JW.mergeSent(second, { pairs: [], boxes: ['resume'] });
console.log(JSON.stringify([second.pairs.map((p) => p.question), second.files.map((f) => f.name), removed.files,
  JW.sameForm({ url: 'https://jobs.example.com/a/apply', info: {} }, { url: 'https://jobs.example.com/b/apply', info: {} })]));""")
    assert got == [["LinkedIn profile", "Do you require sponsorship?"], ["r.pdf"], [], False]


@needs_node
def test_only_the_voluntary_questions_are_not_recorded(tmp_path):
    got = run_js(tmp_path, """
const f = (question, kind, current) => JW.isVoluntary({ question, kind, current, hint: '', type: '', autocomplete: '' });
console.log(JSON.stringify([f('Gender', 'select', 'Decline to answer'), f('Please check one', 'radio', 'I am not a protected veteran'),
  f('LinkedIn profile', 'text', 'https://example.com/in/jordan'), f('Email', 'text', 'jordan@example.com'),
  f('Salary expectation', 'text', '196000'), f('Will you require work authorization of any type?', 'radio', 'No')]));""")
    assert got == [True, True, False, False, False, False]


@needs_node
def test_the_lines_that_say_what_was_recorded(tmp_path):
    got = run_js(tmp_path, """
console.log(JSON.stringify(JW.recordedLines({ status: 'applied', answers: 7, resume: { name: 'jordan.pdf', how: 'different' },
  letter: 'cover-letter-sent.txt', version: 'initech', warnings: [] }, ['Start date'])));""")
    assert got == ["Recorded in jobwatch as applied.", "7 answers kept.",
                   "Resume: jordan.pdf, attached on the form instead of the one jobwatch had.", "Cover letter kept.",
                   "resume-kit: initech marked applied.", "Required and still empty on the form: Start date"]
