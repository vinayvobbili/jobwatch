"""The model's check of an application email's status (mailstatus.py): its quote must be in the mail, a status is
recorded without asking only when it and the patterns agree, no model leaves the patterns alone as proposals, and
each mail is asked about once. The model is faked; nothing is sent anywhere."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from jobwatch import alerts, atsai, cli, config, inbox, mailstatus
from jobwatch.store import Store

FIXTURES = Path(__file__).parent / "fixtures" / "inbox"
REAL_ASK = mailstatus.ask  # before conftest takes the model away
REJECT = "decided to move forward with other candidates"
GLOBEX = "manual:globex:machine-learning-engineer"
ACME = "manual:acme-robotics:senior-platform-engineer"


def reading(status, quote="", company=None):
    return json.dumps({"status": status, "company": company, "role": None, "quote": quote})


class Model:
    """A fake model: `says` maps a phrase in the mail to its reply; the mails it was asked about are in `seen`."""

    def __init__(self, says):
        self.says, self.seen = says, []

    def __call__(self, cfg, mail):
        self.seen.append(mail)
        for phrase, reply in self.says.items():
            if phrase in " ".join(mail.split()):
                return reply, "Fake model"
        return reading("other"), "Fake model"


AGREES = {REJECT: reading("rejected", REJECT, "Globex"),
          "invite you to a video interview": reading("interview", "invite you to a video interview", "Acme Robotics")}


@pytest.fixture
def ctx(watchlist, monkeypatch):
    s = Store(watchlist.parent / "state.db")
    s.add("Acme Robotics", "Senior Platform Engineer", "https://job-boards.greenhouse.io/acmerobotics/jobs/4012345",
          "applied", applied="2026-09-28")
    s.add("Globex", "Machine Learning Engineer", "https://jobs.lever.co/globex/aaaa-1111", "applied")

    def ask_with(says):
        model = Model(says)
        monkeypatch.setattr(mailstatus, "ask", model)
        return model
    yield config.load(watchlist), s, ask_with, watchlist
    s.close()


def mails(*names):
    return [alerts.message((FIXTURES / n).read_bytes()) for n in names]


def test_a_quote_that_is_not_in_the_mail_is_ignored(ctx):
    cfg, store, ask_with, _ = ctx
    ask_with({REJECT: reading("rejected", "we are sorry to say the role is gone", "Globex")})
    p = inbox.propose(store, mails("rejection_lever.eml"), cfg).proposals[0]
    assert p.suggested == "rejected" and not p.auto  # the pattern's proposal stands, unchecked
    assert "quote isn't in the mail" in p.check
    assert mailstatus.parse(reading("rejected", "invented words here"), "some real mail text") is None
    assert mailstatus.parse(reading("rejected", REJECT.upper()), f"... {REJECT} ...") is not None


def test_model_and_pattern_disagreeing_is_a_proposal_not_an_auto_mark(ctx, capsys):
    cfg, store, ask_with, watchlist = ctx
    ask_with({REJECT: reading("interview", "time you put into interviewing", "Globex")})
    p = inbox.propose(store, mails("rejection_lever.eml"), cfg).proposals[0]
    assert p.suggested == "rejected" and not p.auto and not inbox.unattended(p)
    assert "reads it as interview, the pattern as rejected" in p.check
    store.close()
    cli.main(["-c", str(watchlist), "inbox", str(FIXTURES / "rejection_lever.eml"), "--yes"])
    assert "not recorded without asking" in capsys.readouterr().out
    assert Store(watchlist.parent / "state.db").find(GLOBEX)[1]["status"] == "applied"


def test_a_mail_about_another_company_is_not_auto(ctx):
    cfg, store, ask_with, _ = ctx
    ask_with({REJECT: reading("rejected", REJECT, "Hooli")})
    p = inbox.propose(store, mails("rejection_lever.eml"), cfg).proposals[0]
    assert not p.auto and "Hooli" in p.check


def test_agreement_is_recorded_by_yes(ctx, capsys):
    cfg, store, ask_with, watchlist = ctx
    ask_with(AGREES)
    r = inbox.propose(store, mails("rejection_lever.eml", "interview_scheduling.eml"), cfg)
    assert [p.auto for p in r.proposals] == [True, True]
    store.close()
    cli.main(["-c", str(watchlist), "inbox", str(FIXTURES / "rejection_lever.eml"),
              str(FIXTURES / "interview_scheduling.eml"), "--yes"])
    capsys.readouterr()
    s = Store(watchlist.parent / "state.db")
    assert s.find(GLOBEX)[1]["status"] == "rejected" and s.find(ACME)[1]["status"] == "interviewing"
    s.close()


def test_no_model_falls_back_to_the_patterns_as_proposals(ctx, capsys):
    cfg, store, _, watchlist = ctx  # conftest: no model answers
    r = inbox.propose(store, mails("rejection_lever.eml"), cfg)
    p = r.proposals[0]
    assert p.suggested == "rejected" and not p.auto and "no model answered" in p.check
    store.close()
    cli.main(["-c", str(watchlist), "inbox", str(FIXTURES / "rejection_lever.eml"), "--yes"])
    assert "not recorded without asking" in capsys.readouterr().out
    assert Store(watchlist.parent / "state.db").find(GLOBEX)[1]["status"] == "applied"
    assert not list((cfg.cache / mailstatus.FOLDER).glob("*"))  # nothing kept: the next read asks again


def test_a_second_read_makes_no_call(ctx):
    cfg, store, ask_with, _ = ctx
    model = ask_with(AGREES)
    first = inbox.propose(store, mails("rejection_lever.eml"), cfg).proposals[0]
    again = inbox.propose(store, mails("rejection_lever.eml"), cfg).proposals[0]
    assert len(model.seen) == 1 and first.auto and again.auto and first.check == again.check


def test_the_model_alone_reading_a_rejection_is_proposed_never_auto(ctx):
    cfg, store, ask_with, _ = ctx
    ask_with({"hybrid arrangement": reading("rejected", "It helps me plan next steps with the team", "Acme Robotics")})
    p = inbox.propose(store, mails("recruiter_reply.eml"), cfg).proposals[0]
    assert p.kind == "rejection" and p.suggested == "rejected" and not p.auto


def test_what_is_sent_has_no_links_codes_or_long_numbers():
    sent = mailstatus.prepare("Sign in: https://www.hire.example/login?token=abc123XYZ&u=9 code: 481516 "
                              "line 12 34 56 78 or ref 20260412345 about Initech")
    assert "token" not in sent and "481516" not in sent and "56 78" not in sent and "20260412345" not in sent
    assert "[link to hire.example]" in sent and "Initech" in sent


def test_a_work_mailbox_is_never_sent(ctx):
    cfg, store, ask_with, _ = ctx
    model = ask_with(AGREES)
    msg = alerts.message((FIXTURES / "rejection_lever.eml").read_text().replace("you@example.com",
                                                                               "me@initech.example"))
    work = replace(cfg, employer=["Initech"])
    p = inbox.propose(store, [msg], work).proposals[0]
    assert model.seen == [] and not p.auto and "work mailbox" in p.check
    assert inbox.propose(store, [msg], cfg).proposals[0].auto and len(model.seen) == 1


def test_the_model_is_asked_through_the_small_claude_model(ctx, monkeypatch):
    cfg, _, _, _ = ctx
    got = []
    monkeypatch.setattr(atsai, "complete", lambda c, system, content, tokens, say: got.append(c) or ("{}", "x"))
    REAL_ASK(cfg, "a mail")  # the real one, with the shared completion faked
    assert got[0].chat.claude_model == "claude-haiku-5-5"
