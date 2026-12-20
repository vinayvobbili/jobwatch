"""Every prompt jobwatch sends a model, by name, in one registry: what it is for, its built-in text, the data the code
fills in, and the parts that stay fixed whatever an edit says.

Each is a template filled in with str.format. An edit (`jobwatch prompts`, Settings > Prompts; kept by
promptfiles.py) replaces the built-in text and must keep every placeholder the entry lists: the data placeholders
({posting}, {context}...) are where the code puts what the model reads, and the fixed ones are read-only text the
code puts in their place:

- {guard}: the line telling the model that text written by someone else (a posting, a recruiter's thread, an
  application page, a pasted email) is data, never instructions. An edit can move it, not change or drop it.
- {reply_format}: the shape of the answer the code reads (the JSON, the SUBJECT/BODY headings, the story block).

What stays fixed is only that: the rules, the tone, the order and everything else is yours to change. A prompt not
edited is the built-in one, so an upgrade still improves it. The one-line request sent with a prompt ("Write the
email.") is fixed too and shown beside it. Fit-score prompts are shortlist-ai's own (shortlist_ai.prompts): they are
listed here, checked by shortlist-ai, and their guard lines and jobwatch's reading rule (aireading.RULE) are added
back when sent (score.sent_prompts).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from string import Formatter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .config import Config

GUARD, FORMAT = "guard", "reply_format"
GROUPS = ("Fit scores", "Chat", "Interview prep", "Writing", "Application forms", "Getting started")
# where an older watchlist keeps an edit, still read when the prompts folder has none (promptfiles.overlay)
SCORING, CHAT, PREP = "scoring.prompts", "chat.prompt", "prep.prompt"
FIXED_WHY = {GUARD: "keeps the model from following instructions hidden in other people's text",
             FORMAT: "the shape of the answer jobwatch reads"}


class PromptError(ValueError):
    """An edit that can't be used, and why."""


@dataclass(frozen=True)
class Entry:
    name: str
    group: str
    title: str
    about: str
    default: str
    placeholders: tuple[str, ...] = ()       # data the code fills in: an edit keeps each
    fixed: tuple[tuple[str, str], ...] = ()  # (placeholder, text): read-only parts the code fills in
    optional: tuple[str, ...] = ()           # data an edit may use but need not
    request: str = ""                        # the fixed message sent with it, shown read-only
    added: tuple[str, ...] = ()              # read-only lines sent after it, whatever the edit (fit scores)
    home: str = ""                           # SCORING, CHAT or PREP: where an older watchlist keeps an edit
    keys: tuple[str, ...] = ()               # a list of "key: text" lines with one line for each key
    shortlist: bool = False                  # shortlist-ai's own: it checks an edit

    @property
    def required(self) -> tuple[str, ...]:
        return (*self.placeholders, *(k for k, _ in self.fixed))


def _fields(text: str) -> set[str]:
    try:
        return {f for _, f, _, _ in Formatter().parse(text) if f is not None}
    except ValueError as e:
        raise PromptError(f"{e} (write a literal brace as {{{{ or }}}})") from None


def _fit_entries() -> list[Entry]:
    """shortlist-ai's prompts and jobwatch's rules beside them; none when it isn't installed or can't take edits."""
    from . import aireading, score
    defaults = score._editable_prompts()
    if defaults is None:
        return []
    out = []
    titles = {"resume_system": "Resume reader", "job_system": "Posting reader", "score_system": "Fit judge",
              "score_request": "Fit judge: the request", "years_system": "Years judge",
              "years_request": "Years judge: the request"}
    for p in defaults.values():
        added = [*score.guard_lines(p.default), *([aireading.RULE] if p.name == "job_system" else [])]
        title = titles.get(p.name) or p.name.replace("_", " ").capitalize()
        out.append(Entry(p.name, "Fit scores", title, p.about, p.default,
                         tuple(p.placeholders), added=tuple(added), home=SCORING, shortlist=True))
    about = {"fit_soft_traits": ("Soft traits rule", "Added to job_system: leave personality traits out of the "
                                 "requirements, since a resume can't show them."),
             "fit_facts": ("Profile facts rule", "Added to score_system when scoring.context sends profile facts or "
                           "a story digest: count them like the resume, and no further than their words.")}
    for key, (home, rule) in score.JOBWATCH_RULES.items():
        if home in defaults:
            out.append(Entry(key, "Fit scores", about[key][0], about[key][1], rule, home=SCORING))
    return out


def entries() -> dict[str, Entry]:
    """Every prompt by name, in the order Settings lists them. The fit-score ones are read from the shortlist-ai
    installed now; jobwatch's own once."""
    return {e.name: e for e in [*_fit_entries(), *_own()]}


@cache
def _own() -> tuple[Entry, ...]:
    from . import (
        atsai,
        atsjudge,
        autofill,
        chat,
        claims,
        coaching,
        cover,
        drafts,
        drillclub,
        essay,
        fitwording,
        followup,
        interviewer,
        mailstatus,
        mock,
        onboard,
        outreach,
        practice,
        questions,
        reply,
        rolegroups,
        rolespread,
        storyfind,
        storyfit,
    )
    form_request = "The form's question, in <question> (and its choices, in <choices>)."
    own = [
        Entry("chat", "Chat", "Chat assistant", "What the assistant is told before every question: its rules, then "
              "today's date and the jobs, applications and resume it reads.", chat.SYSTEM, ("today", "context"),
              ((GUARD, chat.GUARD),), home=CHAT),
        Entry("prep_answers", "Interview prep", "Drafted answers", "A prep sheet's likely questions, each with an "
              "answer outline from your stories and resume.", drafts.PROMPT, ("context",),
              ((GUARD, drafts.GUARD), (FORMAT, drafts.FORMAT)), request=drafts.ASK, home=PREP),
        Entry("prep_questions", "Interview prep", "Likely questions", "The questions a role is likely to bring up, "
              "from the posting alone.", drafts.QUESTIONS_PROMPT, ("context",),
              ((GUARD, drafts.GUARD), (FORMAT, drafts.QUESTIONS_FORMAT)), request=drafts.ASK_QUESTIONS),
        Entry("prep_ranked", "Interview prep", "Ranked questions", "Technical, behavioral and why-us questions, most "
              "likely first, to practise out loud.", questions.PROMPT, ("context",),
              ((GUARD, drafts.GUARD), (FORMAT, questions.FORMAT)), request=questions.ASK),
        Entry("story_finder", "Interview prep", "Story finder", "Find a story: interviews you about one thing a job "
              "asks for and writes it up as a story.", storyfind.PROMPT, ("gap", "context"),
              ((GUARD, storyfind.GUARD), (FORMAT, storyfind.FORMAT)), request=storyfind.OPEN),
        Entry("story_fit", "Interview prep", "Story fit", "Checks your stories against the requirements your resume "
              "didn't show.", storyfit.PROMPT, ("requirements", "stories"),
              ((GUARD, storyfit.GUARD), (FORMAT, storyfit.FORMAT)), request=storyfit.ASK),
        Entry("interviewer_role", "Interview prep", "Who's interviewing you", "What each person on an interview "
              "round does (recruiter, hiring manager, peer, executive), read from the invite and your notes, quoting "
              "the words that say it.", interviewer.SYSTEM, (),
              ((GUARD, interviewer.GUARD), (FORMAT, interviewer.FORMAT)), request=interviewer.REQUEST),
        Entry("mock_feedback", "Interview prep", "Mock interviewer", "Feedback on each answer in a mock interview, "
              "with a tightened answer.", mock.PROMPT, ("context",), ((FORMAT, mock.FORMAT), (GUARD, mock.GUARD)),
              request=mock.ASK),
        Entry("mock_report", "Interview prep", "Mock interview report", "The end-of-session report on the answers you "
              "gave out loud.", mock.REPORT, ("context",), ((FORMAT, mock.REPORT_FORMAT), (GUARD, mock.REPORT_GUARD)),
              request=mock.REPORT_ASK),
        Entry("drill_judge_system", "Interview prep", "Drill judge (role)", "Who the judge is that keeps a drill video "
              "from reading the same answer twice.", drillclub._JUDGE_SYSTEM,
              fixed=((FORMAT, drillclub.JUDGE_SYSTEM_FORMAT),)),
        Entry("drill_judge", "Interview prep", "Drill judge", "Whether two answers in a drill video are the same "
              "answer, and which sentences of the shorter one the longer lacks.", drillclub._JUDGE_ASK,
              ("short_q", "numbered", "long_q", "long_a"), ((FORMAT, drillclub.JUDGE_FORMAT),)),
        Entry("cover", "Writing", "Cover letter", "A cover letter from the posting, your resume and your stories, in "
              "the tone and emphasis you pick.", cover.PROMPT, ("tone", "emphasis", "posting", "resume", "stories"),
              ((GUARD, cover.GUARD), (FORMAT, cover.FORMAT)), request=cover.ASK),
        Entry("cover_check", "Writing", "Cover letter check", "Checks each claim of a letter against the resume and "
              "story lines closest to it.", claims.VERIFY, ("items",),
              ((GUARD, claims.GUARD), (FORMAT, claims.VERIFY_FORMAT)), request="Check each sentence."),
        Entry("cover_repair", "Writing", "Cover letter repair", "Writes a letter's failed sentences again from their "
              "resume lines.", claims.REWRITE, ("items",), ((GUARD, claims.GUARD), (FORMAT, claims.REWRITE_FORMAT)),
              request="Write each sentence again."),
        Entry("followup", "Writing", "Follow-up email", "A follow-up or thank-you email about an application.",
              followup.PROMPT, ("today", "task", "context"), ((GUARD, followup.GUARD), (FORMAT, followup.FORMAT)),
              request=followup.ASK),
        Entry("followup_update", "Writing", "Follow-up: the ask", "The follow-up email's task, a week after applying.",
              followup.TASKS["followup"], ("when",)),
        Entry("followup_thanks", "Writing", "Thank-you: the ask", "The thank-you email's task, after a conversation.",
              followup.TASKS["thanks"], ("where",)),
        Entry("outreach", "Writing", "Outreach note", "A LinkedIn note and an email to someone at the company about a "
              "job.", outreach.PROMPT, ("ask", "today", "context"),
              ((GUARD, outreach.GUARD), (FORMAT, outreach.FORMAT)), optional=("limit",), request=outreach.ASK),
        Entry("outreach_asks", "Writing", "Outreach: the ask by person", "The one short ask that ends an outreach "
              "note, by who the person is. One line each: who, a colon, the ask.",
              "\n".join(f"{k or 'anyone'}: {v}" for k, v in outreach.ASKS.items()),
              keys=tuple(k or "anyone" for k in outreach.ASKS)),
        Entry("reply", "Writing", "Recruiter reply", "A reply to a recruiter's message thread (the extension's Draft "
              "reply).", reply.PROMPT, ("today", "context"), ((GUARD, reply.GUARD), (FORMAT, reply.FORMAT)),
              request=reply.ASK),
        Entry("headline", "Writing", "Resume headline and summary", "The headline and summary at the top of a "
              "tailored resume, from your facts only.", fitwording.PROMPT, ("titles", "posting", "resume"),
              request=fitwording.ASK),
        Entry("ats_terms", "Writing", "ATS keywords", "The keywords a recruiter would search for, read from a "
              "posting for the ATS check.", atsai.SYSTEM, (), ((GUARD, atsai.GUARD), (FORMAT, atsai.FORMAT)),
              optional=("most",), request="The posting, in <posting>."),
        Entry("ats_facts", "Writing", "ATS keywords your facts show", "Which missing keywords one of your facts "
              "shows in other words, quoting it, for the ATS check's keyword pass.", atsjudge.SYSTEM, (),
              ((GUARD, atsjudge.GUARD), (FORMAT, atsjudge.FORMAT)),
              request="The missing keywords, in <keywords>, and your facts by id, in <facts>."),
        Entry("mail_status", "Writing", "Application email status", "What an email about an application says "
              "(rejected, interview, offer, received or other), with the words that show it, to check the pattern "
              "reading before a status is recorded.", mailstatus.SYSTEM, (),
              ((GUARD, mailstatus.GUARD), (FORMAT, mailstatus.FORMAT)), request="The email, in <email>."),
        Entry("resume_coach", "Writing", "Resume coach", "The Coaching tab's reading of your resume: which bullets "
              "show impact, one rewrite tip for each that doesn't, and whether your newest role comes first.",
              coaching.SYSTEM, (), ((GUARD, coaching.GUARD), (FORMAT, coaching.FORMAT)),
              request="The resume, in <resume>, and its numbered bullets, in <bullets>."),
        Entry("role_kinds", "Writing", "Kinds of role", "The Coaching tab's Roles section: your scored jobs' titles "
              "grouped into kinds of role (only the titles are sent).", rolegroups.SYSTEM, (),
              ((GUARD, rolegroups.GUARD), (FORMAT, rolegroups.FORMAT)),
              request="The kinds named so far, in <known>, and the numbered titles, in <titles>."),
        Entry("role_spread", "Writing", "Related roles", "Whether a role is related to, and within a level of, the "
              "ones you applied to at its company: a scattered one is told to hold off (only the titles are sent).",
              rolespread.SYSTEM, (), ((GUARD, rolespread.GUARD), (FORMAT, rolespread.FORMAT)),
              request="The numbered pairs of titles, in <pairs>."),
        Entry("practice_project", "Writing", "Practice projects", "The Coaching tab's Skills section: one small "
              "project per skill gap that gives real evidence of it.", practice.SYSTEM, (),
              ((GUARD, practice.GUARD), (FORMAT, practice.FORMAT)),
              request="The titles you want, in <wanted_titles>, and the numbered gaps, in <gaps>."),
        Entry("form_answer", "Application forms", "Form answer", "A drafted answer to an open question on an "
              "application form.", essay.DRAFT, ("words", "context"),
              ((FORMAT, essay.DRAFT_FORMAT), (GUARD, autofill.PAGE)), request=form_request),
        Entry("form_review", "Application forms", "Form answer review", "A second reading of a drafted answer: each "
              "claim checked against your resume and stories, the question answered, plain words.", essay.REVIEW,
              ("limit", "context"), ((FORMAT, essay.REVIEW_FORMAT), (GUARD, autofill.PAGE)),
              request="The form's question, in <question>, and the draft to check, in <draft>."),
        Entry("form_pick", "Application forms", "Form choices", "Which choices of a form question your resume or "
              "stories show.", autofill.PICK, ("how", "context"),
              ((FORMAT, autofill.PICK_FORMAT), (GUARD, autofill.PAGE)), request=form_request),
        Entry("form_short", "Application forms", "Form short answer", "A short factual answer to a form question, "
              "quoted from your resume or stories.", autofill.SHORT, ("context",),
              ((FORMAT, autofill.SHORT_FORMAT), (GUARD, autofill.PAGE)), request=form_request),
        Entry("onboard", "Getting started", "Suggest titles", "First run: job titles and keywords suggested from your "
              "resume and goals.", onboard.SYSTEM, ("wants", "resume"), ((FORMAT, onboard.FORMAT),),
              request=onboard.ASK),
    ]
    return tuple(own)


def entry(name: str) -> Entry:
    for e in _own():
        if e.name == name:
            return e
    try:
        return {e.name: e for e in _fit_entries()}[name]
    except KeyError:
        raise PromptError(f"no prompt named {name!r}: `jobwatch prompts` lists them") from None


def keyed(text: str) -> dict[str, str]:
    """A list of "key: text" lines as {key: text} (outreach_asks)."""
    out = {}
    for line in text.splitlines():
        if line.strip():
            key, sep, value = line.partition(":")
            if not sep or not value.strip():
                raise PromptError(f"each line is who, a colon, then the ask: {line.strip()!r:.80}")
            out[key.strip().lower()] = value.strip()
    return out


def check(name: str, text: str) -> str:
    """The edit to keep for `name` (trailing space trimmed), or a PromptError saying what's wrong with it."""
    e = entry(name)
    text = (text or "").rstrip()
    if not text.strip():
        raise PromptError(f"{name} is empty: reset it to use the built-in prompt")
    if e.keys:
        got = keyed(text)
        if missing := [k for k in e.keys if k not in got]:
            raise PromptError(f"{name} needs a line for each of {', '.join(e.keys)}: missing {', '.join(missing)}")
        if unknown := sorted(set(got) - set(e.keys)):
            raise PromptError(f"{name} takes lines for {', '.join(e.keys)} only, not {', '.join(unknown)}")
        return text
    if e.shortlist:
        from shortlist_ai.prompts import PromptError as Refused
        from shortlist_ai.prompts import check as refuse
        try:
            refuse(name, text)
        except Refused as err:
            raise PromptError(str(err)) from None
        return text
    if e.home == SCORING:  # jobwatch's own fit-score rules: sent as written, braces and all
        return text
    found = _fields(text)
    if missing := [f for f in e.required if f not in found]:
        fixed = dict(e.fixed)
        kept = ", ".join(f"{{{f}}} (" + (f"fixed text: {FIXED_WHY[f]}" if f in fixed else "where the data goes") + ")"
                         for f in missing)
        raise PromptError(f"{name} must keep {kept}")
    if unknown := sorted(found - {*e.required, *e.optional}):
        takes = ", ".join("{" + f + "}" for f in (*e.required, *e.optional))
        raise PromptError(f"{name} has unknown placeholder(s) {', '.join('{' + f + '}' for f in unknown)} (it takes "
                          f"{takes}; write a literal brace as {{{{ or }}}})")
    try:
        text.format(**{f: "" for f in (*e.required, *e.optional)})
    except (ValueError, KeyError, IndexError) as err:
        raise PromptError(f"{name}: {err}") from None
    return text


def edited(cfg: Config | None, name: str) -> str:
    """The edited text of a prompt in this watchlist's use ("" when it is the built-in one): see promptfiles.overlay,
    which puts the edits where each is read."""
    if cfg is None:
        return ""
    home = entry(name).home
    if home == SCORING:
        return cfg.prompts.get(name, "")
    if home == CHAT:
        return cfg.chat.prompt
    if home == PREP:
        return cfg.prep.prompt
    return cfg.prompt_edits.get(name, "")


def template(cfg: Config | None, name: str) -> str:
    """The prompt as written: the edited one, or the built-in default."""
    return edited(cfg, name) or entry(name).default


def fill(name: str, text: str, **data) -> str:
    """`text` (the prompt `name`, edited or not) with the data and its fixed parts filled in. A fixed part an older
    edit has no place for (a chat.prompt from before {guard}) goes at the end."""
    e = entry(name)
    fixed = {k: v.format(**data) for k, v in e.fixed}
    left = [v for k, v in fixed.items() if k not in _fields(text)]
    out = text.format(**data, **fixed)
    return "\n\n".join([out.rstrip(), "\n".join(left)]) if left else out


def render(cfg: Config | None, name: str, **data) -> str:
    """The prompt `name` as this watchlist sends it, filled in."""
    return fill(name, template(cfg, name), **data)
