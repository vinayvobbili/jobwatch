"""Every prompt editable, with versions (promptbook.py, promptfiles.py, promptcli.py, promptweb.py): an edit that
drops a placeholder it must keep is refused, every change is a version that can be compared and put back, the edit
is what the code sends, and an older watchlist's chat.prompt keeps working until the prompts folder takes over."""

import json

import pytest
import yaml

from jobwatch import chat, cli, config, cover, promptbook, promptfiles, promptweb
from jobwatch.web import App


def _data(e: promptbook.Entry) -> dict:
    return {f: f"<{f.upper()}>" for f in (*e.placeholders, *e.optional)}


def test_every_built_in_prompt_passes_its_own_check_and_fills_in():
    names = list(promptbook.entries())
    assert len(names) == len(set(names))
    assert {"chat", "cover", "reply", "outreach", "form_answer", "drill_judge"} <= set(names)
    for e in promptbook.entries().values():
        assert promptbook.check(e.name, e.default) == e.default.rstrip(), e.name
        if e.keys or e.home == promptbook.SCORING:
            continue
        text = promptbook.fill(e.name, e.default, **_data(e))
        for f in e.placeholders:
            assert f"<{f.upper()}>" in text, (e.name, f)
        for _, fixed in e.fixed:  # each fixed part in its place, once
            assert text.count(fixed.format(**_data(e))) == 1, e.name
        assert "{guard}" not in text and "{reply_format}" not in text, e.name


def test_an_edit_that_drops_what_it_must_keep_is_refused(watchlist):
    with pytest.raises(promptbook.PromptError, match=r"must keep \{guard\} \(fixed text"):
        promptfiles.save(watchlist, "cover", cover.PROMPT.replace("{guard}", ""))
    with pytest.raises(promptbook.PromptError, match=r"must keep \{posting\} \(where the data goes\)"):
        promptfiles.save(watchlist, "cover", cover.PROMPT.replace("{posting}", ""))
    with pytest.raises(promptbook.PromptError, match="unknown placeholder"):
        promptfiles.save(watchlist, "cover", cover.PROMPT + "\n{salary}")
    with pytest.raises(promptbook.PromptError, match=r"missing interviewer, .*anyone"):
        promptfiles.save(watchlist, "outreach_asks", "manager: a chat\nrecruiter: is it open")
    with pytest.raises(promptbook.PromptError, match="no prompt named"):
        promptfiles.save(watchlist, "nonsense", "Hello")
    assert not promptfiles.folder(watchlist).exists()  # nothing refused was kept


def test_every_change_is_a_version_to_compare_and_put_back(watchlist):
    mine = cover.PROMPT.replace("two to four short paragraphs", "three short paragraphs")
    assert promptfiles.save(watchlist, "cover", mine) == {"changed": True, "version": 1}
    assert promptfiles.save(watchlist, "cover", mine + "\n") == {"changed": False, "version": None}
    shorter = mine.replace("three short paragraphs", "two short paragraphs")
    assert promptfiles.save(watchlist, "cover", shorter)["version"] == 2
    diff = promptfiles.diff(watchlist, "cover", 1, "current")
    assert any(line.startswith("-") and "three short" in line for line in diff)
    assert any(line.startswith("+") and "two short" in line for line in diff)
    assert promptfiles.diff(watchlist, "cover", "default", "default") == []

    assert promptfiles.restore(watchlist, "cover", 1)["version"] == 3
    assert promptfiles.state(watchlist, "cover") == {"text": mine, "source": "edited", "problem": ""}
    assert promptfiles.reset(watchlist, "cover")["version"] == 4
    assert promptfiles.state(watchlist, "cover")["source"] == "default"
    assert [(v["v"], v["action"], v.get("from")) for v in promptfiles.history(watchlist, "cover")] == \
        [(1, "save", None), (2, "save", None), (3, "restore", 1), (4, "reset", None)]
    assert promptfiles.version_text(watchlist, "cover", 4) == cover.PROMPT  # a reset is the built-in text
    assert promptfiles.save(watchlist, "cover", cover.PROMPT) == {"changed": False, "version": None}  # already it


def test_the_edit_is_what_the_code_sends(watchlist):
    mine = cover.PROMPT.replace("You draft one cover letter", "You write one short cover letter")
    promptfiles.save(watchlist, "cover", mine)
    cfg = config.load(watchlist)
    assert cfg.prompt_edits == {"cover": mine}
    sent = promptbook.render(cfg, "cover", tone="Plain.", emphasis="", posting="<P>", resume="<R>", stories="None.")
    assert sent.startswith("You write one short cover letter") and cover.GUARD in sent and "<P>" in sent
    promptfiles.reset(watchlist, "cover")
    assert config.load(watchlist).prompt_edits == {}


def test_a_hand_edited_file_that_lost_its_guard_falls_back_and_says_why(watchlist):
    promptfiles.save(watchlist, "reply", promptbook.entry("reply").default.replace("Today is", "The date is"))
    path = promptfiles.folder(watchlist) / "reply.txt"
    path.write_text(path.read_text().replace("{guard}", ""))
    row = next(r for r in promptfiles.listing(watchlist) if r["name"] == "reply")
    assert row["source"] == "default" and "must keep {guard}" in row["problem"]
    assert "reply" not in config.load(watchlist).prompt_edits  # the built-in prompt is sent meanwhile


def test_an_older_watchlist_chat_prompt_counts_until_the_folder_takes_over(watchlist):
    raw = yaml.safe_load(watchlist.read_text())
    old = "You help Dana Acme. Today is {today}.\n\n{context}"
    watchlist.write_text(yaml.safe_dump({**raw, "chat": {"prompt": old}}))
    assert config.load(watchlist).chat.prompt == old
    assert promptfiles.state(watchlist, "chat")["source"] == "watchlist"
    assert chat.system_prompt("DATA", template=old).endswith(chat.GUARD)  # its guard is added, at the end

    promptfiles.reset(watchlist, "chat")  # the watchlist's edit is kept as version 1, then the built-in is back
    assert [(v["action"], v["text"]) for v in promptfiles.history(watchlist, "chat")] == \
        [("from the watchlist", old), ("reset", None)]
    assert config.load(watchlist).chat.prompt == ""  # the watchlist's line is no longer read
    assert yaml.safe_load(watchlist.read_text())["chat"] == {"prompt": old}  # ...nor changed
    promptfiles.restore(watchlist, "chat", 1)  # restored with a place for the guard, where it was sent anyway
    assert config.load(watchlist).chat.prompt == old + "\n\n{guard}"
    assert chat.system_prompt("DATA", template=old + "\n\n{guard}") == chat.system_prompt("DATA", template=old)


def test_the_page_lists_saves_and_refuses(watchlist):
    app = App(watchlist)
    listed = promptweb.get_prompts(app, {})
    row = next(p for p in listed["prompts"] if p["name"] == "followup")
    assert row["group"] == "Writing" and not row["edited"]
    assert [f["name"] for f in row["fixed"]] == ["guard", "reply_format"]
    with pytest.raises(ValueError, match=r"must keep \{reply_format\}"):
        promptweb.post_prompt_save(app, {"name": "followup", "text": row["default"].replace("{reply_format}", "")})
    brief = row["default"].replace("short email", "brief email")
    got = promptweb.post_prompt_save(app, {"name": "followup", "text": brief})
    assert got["changed"] and got["prompt"]["edited"] and got["prompt"]["versions"] == 1
    assert promptweb.get_prompt_diff(app, {"name": ["followup"]})["lines"]
    assert promptweb.post_prompt_reset(app, {"name": "followup"})["prompt"]["versions"] == 2


def test_the_prompts_command(watchlist, tmp_path, capsys):
    run = lambda *a: cli.main(["-c", str(watchlist), "prompts", *a])  # noqa: E731
    run()
    assert "Writing" in capsys.readouterr().out
    edit = tmp_path / "asks.txt"
    edit.write_text(promptbook.entry("outreach_asks").default.replace("ten minutes", "a few minutes"))
    run("set", "outreach_asks", str(edit))
    assert "saved as version 1" in capsys.readouterr().out
    run("diff", "outreach_asks")
    assert "+interviewer: whether they could spare a few minutes" in capsys.readouterr().out
    run("history", "outreach_asks", "--format", "json")
    assert [v["action"] for v in json.loads(capsys.readouterr().out)["versions"]] == ["save"]
    with pytest.raises(SystemExit, match="must keep"):
        edit.write_text("Write the email.")
        run("set", "followup", str(edit))


def test_a_version_can_be_removed_for_good_but_not_the_one_in_use(watchlist, capsys):
    secret = cover.PROMPT.replace("two to four short paragraphs", "a note for Initech's Jane Doe")
    for text in (secret, cover.PROMPT.replace("two to four", "three"), cover.PROMPT.replace("two to four", "five")):
        promptfiles.save(watchlist, "cover", text)
    log = promptfiles.folder(watchlist) / "history" / "cover.jsonl"
    with pytest.raises(promptbook.PromptError, match=r"in use.*Restore another"):
        promptfiles.forget(watchlist, "cover", 3)
    assert promptfiles.forget(watchlist, "cover", 1) == {"removed": [1], "kept": 2}
    assert "Jane Doe" not in log.read_text()  # gone from the file, not hidden
    assert not list(log.parent.glob("*.new"))
    assert [v["v"] for v in promptfiles.history(watchlist, "cover")] == [2, 3]
    with pytest.raises(promptbook.PromptError, match="no version 1"):
        promptfiles.version_text(watchlist, "cover", 1)
    assert "three" in promptfiles.version_text(watchlist, "cover", 2)
    assert promptfiles.diff(watchlist, "cover", 2, "current")  # a gap in the numbers is fine
    assert promptfiles.restore(watchlist, "cover", 2)["version"] == 4  # numbers are never reused
    promptfiles.save(watchlist, "cover", secret)  # a newest version that can't be removed until another is in use
    with pytest.raises(promptbook.PromptError, match="in use"):
        promptfiles.forget(watchlist, "cover", 5)
    assert promptfiles.restore(watchlist, "cover", 4)["version"] == 6
    assert promptfiles.forget(watchlist, "cover", 5)["removed"] == [5]

    app = App(watchlist)
    got = promptweb.post_prompt_forget(app, {"name": "cover", "old": True})
    assert got["removed"] == [2, 3, 4] and got["prompt"]["versions"] == 1
    assert [v["v"] for v in promptfiles.history(watchlist, "cover")] == [6]
    assert promptfiles.forget(watchlist, "cover", old=True)["removed"] == []
    cli.main(["-c", str(watchlist), "prompts", "forget", "cover", "--old"])
    assert "no old versions" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="in use"):
        cli.main(["-c", str(watchlist), "prompts", "forget", "cover", "6"])
