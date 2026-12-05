"""drillclub: the questions of a drill that share an answer are found before rendering and said once."""

import pytest

from jobwatch import cli, drill, drillclub
from jobwatch.drill import Card

QUEUE = ("We split one queue into one per region. A slow region could no longer hold the others back. "
         "Late jobs went from 40 a day to 3.")
RETRIES = ("Every job carries an idempotency key. A retry that finds the key already written does nothing. "
           "The key is kept for a week, which covers any replay we run.")
TOPIC = ("The queue is watched by a dashboard that pages the on-call person when jobs wait too long. "
         "A slow region shows up there first, usually as a rising age on the oldest job.")


def clubbed(*pairs, judge=None):
    return drillclub.club([Card(q, a) for q, a in pairs], judge)


def test_identical_and_lightly_reworded_answers_are_asked_together_and_said_once():
    reworded = QUEUE.replace("could no longer hold the others back", "could no longer hold back the others")
    out = clubbed(("Why one queue per region?", QUEUE), ("How do retries work?", RETRIES),
                  ("What made you split the queue?", reworded), ("Why split it?", QUEUE))
    assert [c.question for c in out] == ["Why one queue per region?", "How do retries work?"]
    assert out[0].also == ("What made you split the queue?", "Why split it?") and out[0].answer == QUEUE
    assert all(drillclub.accounts_for(out[0], q, a) for q, a in out[0].members)


def test_answers_that_only_share_a_topic_stay_apart():
    assert len(clubbed(("Why one queue per region?", QUEUE), ("How do you watch the queue?", TOPIC))) == 2


@pytest.mark.parametrize("changed", [("from 40 a day to 3", "from 40 a day to 9"),
                                     ("could no longer hold", "could still hold")])
def test_a_sentence_with_another_figure_or_negation_is_kept_never_dropped(changed):
    other = QUEUE.replace(*changed)
    out = clubbed(("Why one queue per region?", QUEUE), ("What did the split change?", other))
    (card,) = out
    kept = [s for _, s in card.extras]
    assert len(kept) == 1 and kept[0] in card.answer and changed[1] in card.answer and changed[0] in card.answer
    assert f"review, a sentence kept from \"What did the split change?\": {kept[0]}" in "\n".join(drillclub.report(out))


def test_an_answer_inside_a_longer_one_joins_it_and_its_one_extra_sentence_is_put_where_it_stood():
    short = ("We split one queue into one per region. I wrote the migration over a weekend. "
             "A slow region could no longer hold the others back.")
    long = QUEUE + " We rolled it out one region at a time, with the old queue kept as a fallback."
    (card,) = clubbed(("The short version?", short), ("Walk me through the queue split.", long))
    assert card.question == "The short version?" and card.also == ("Walk me through the queue split.",)
    assert card.answer.index("per region.") < card.answer.index("over a weekend") < card.answer.index("A slow region")
    assert card.answer.endswith("kept as a fallback.")
    assert drillclub.seconds_saved(card) > 5


def test_a_near_copy_that_adds_a_claim_keeps_it_whatever_the_judge_says():
    base = "We moved the shop's orders onto the new queue in the spring, with the old one kept as a spare. " + QUEUE
    other = "We moved the shop's orders onto the new queue in the spring, and the bakery counter liked it. " + QUEUE
    (card,) = clubbed(("One?", base + " " + RETRIES), ("Two?", other), judge=lambda s, long: frozenset())
    assert "the bakery counter liked it" in card.answer


def test_a_sentence_two_other_answers_each_tell_is_put_in_once():
    first = QUEUE + " The bakery orders now wait in their own line and the counter staff see them much sooner."
    second = QUEUE + " Bakery orders wait in a line of their own, so the counter staff see them sooner."
    (card,) = clubbed(("Long?", QUEUE + " " + RETRIES), ("First?", first), ("Second?", second))
    assert card.answer.lower().count("bakery orders") == 1
    assert all(drillclub.accounts_for(card, q, a) for q, a in card.members)


def test_two_sentences_the_other_lacks_keep_the_cards_apart():
    other = QUEUE + " I wrote the migration over a weekend. The old queue stayed on as a fallback for a month."
    longer = QUEUE + " " + RETRIES
    assert len(clubbed(("One?", other), ("Two?", longer))) == 2


RETOLD = ("Regions used to wait on each other because they all drew from a single queue of work. "
          "Giving each region its own queue meant a sluggish region stopped delaying others, and late jobs went "
          "down.")
LONG = QUEUE + " Each region drains its own queue of work, so a sluggish region delays only itself and nobody waits."


def test_a_judge_decides_reworded_answers_and_code_overrules_it_on_a_figure_or_unrelated_words():
    pair = (("Why were regions waiting?", RETOLD), ("Why one queue per region?", LONG))
    assert len(clubbed(*pair)) == 2  # plain code leaves a retelling alone
    assert len(clubbed(*pair, judge=lambda s, long: None)) == 2
    (card,) = clubbed(*pair, judge=lambda s, long: frozenset())
    assert card.reworded and all(drillclub.accounts_for(card, q, a) for q, a in card.members)
    figures = (("Why were regions waiting?", RETOLD + " It saved 12 hours a week. It cost 3 days."), pair[1])
    assert len(clubbed(*figures, judge=lambda s, long: frozenset())) == 2


def test_only_a_clear_yes_from_the_local_model_counts():
    assert drillclub.read_verdict('{"same": true, "missing": [2]}') == frozenset({1})
    for reply in ('{"same": false, "missing": []}', "they are the same", '{"same": "yes", "missing": []}',
                  '{"same": true}'):
        assert drillclub.read_verdict(reply) is None


def test_the_judge_never_asks_a_server_that_is_not_on_this_computer(monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_URL", "https://api.example.com/v1")
    with pytest.raises(drillclub.JudgeUnavailable, match="this computer"):
        drillclub.local_judge()(("Q?", RETOLD), ("R?", LONG))


def test_a_clubbed_question_slide_shows_and_says_every_way_it_is_asked():
    cards = clubbed(("Why one queue per region?", QUEUE), ("What made you split it?", QUEUE), ("Retries?", RETRIES))
    segs = drillclub.segments(cards, "Initech", pause=30)
    assert segs[1].line == "Why one queue per region? Or asked as: What made you split it?"
    assert "What made you split it?" in segs[1].html and segs[2].hold == 30
    assert len(segs) == len(drill.segments(cards, "Initech", pause=30))
    assert sum(s.line.count("We split one queue") for s in segs) == 1


def test_cli_drill_puts_repeats_together_unless_told_not_to(watchlist, tmp_path, monkeypatch, capsys):
    page = tmp_path / "sheet.html"
    page.write_text("<table><tr><th>Question</th><th>Answer</th></tr>"
                    f"<tr><td>Why one queue per region?</td><td>{QUEUE}</td></tr>"
                    f"<tr><td>What made you split it?</td><td>{QUEUE}</td></tr></table>")
    got = {}
    monkeypatch.setattr(drill, "render", lambda segs, out: got.update(segs=segs) or out)
    run = ["--config", str(watchlist), "prep", str(page), "--drill", str(tmp_path / "d.mp4"), "--no-pause"]
    cli.main(run)
    assert len(got["segs"]) == 3 and "Clubbed 1 repeated answer" in capsys.readouterr().err
    cli.main([*run, "--no-club"])
    assert len(got["segs"]) == 5
