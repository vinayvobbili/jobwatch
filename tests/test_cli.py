import os
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from jobwatch import cli, config, suggest
from jobwatch.store import Store


def run(capsys, *argv):
    cli.main(list(argv))
    return capsys.readouterr()


def test_init_writes_a_loadable_example_where_the_page_looks(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("JOBWATCH_CONFIG", raising=False)
    here, home = tmp_path / "jobwatch.yaml", tmp_path / "home" / "config.yaml"
    monkeypatch.setattr(config, "DEFAULT_PATHS", (here, home))
    monkeypatch.chdir(tmp_path)
    run(capsys, "init")
    assert config.find_config() == config.locate() == home and not here.exists()
    cfg = config.load(home)
    assert cfg.boards and not cfg.filters.locations
    with pytest.raises(SystemExit, match="exists"):
        cli.main(["init"])
    here.write_text(home.read_text())  # a watchlist already in this folder stays the one used: no second one
    home.unlink()
    with pytest.raises(SystemExit, match="exists"):
        cli.main(["init"])
    assert not home.exists()


def test_example_config_is_valid_yaml():
    assert yaml.safe_load(config.EXAMPLE)["companies"]


def test_find(web, capsys):
    out = run(capsys, "find", "Globex", "Nobody").out
    assert ("Globex: lever:globex  (2 open roles)  https://jobs.lever.co/globex\n"
            "    e.g. Machine Learning Engineer") in out
    assert "Acme: greenhouse:acme  (2 open roles, Acme)" in run(capsys, "find", "Acme").out
    assert "Nobody: no Greenhouse, Lever, Ashby, Workable, Workday, Eightfold, Rippling, SmartRecruiters, Avature, " \
        "iCIMS, Jobvite, Taleo, Gem or Recruitee board found, nor one linked from a careers page on their site. Give" \
        in out


def test_find_add_watches_the_one_board_found(web, watchlist, capsys):
    out = run(capsys, "-c", str(watchlist), "find", "Globex", "--add").out
    assert "    Watching lever:globex as Globex (" in out
    assert any(b.entry == "lever:globex" and b.name == "Globex" for b in config.load(watchlist).boards)
    out = run(capsys, "-c", str(watchlist), "find", "Nobody", "--add").out
    assert "Not added: no board with open roles found for 'Nobody'" in out


def test_find_add_takes_a_source_board_entry_as_exactly_that_board(web, watchlist, capsys):
    # the command `vc-gap` prints: the entry once came out as the ATS vendor's own board, guessed from "greenhouse"
    api = "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"
    web.responses[api.format("hooli")] = web.responses[api.format("greenhouse")] = web.responses[api.format("acme")]
    run(capsys, "-c", str(watchlist), "find", "greenhouse:hooli", "--add", "--name", "Hooli")
    boards = {b.entry: b.name for b in config.load(watchlist).boards}
    assert boards["greenhouse:hooli"] == "Hooli" and "greenhouse:greenhouse" not in boards
    assert web.calls == [api.format("hooli")]
    web.calls.clear()
    run(capsys, "find", "Greenhouse Umbrella")  # nor is the vendor's board guessed from a name that starts so
    assert api.format("greenhouse") not in web.calls


def test_find_add_knows_a_watched_board_in_another_letter_case(web, watchlist, capsys):
    """Ashby and Greenhouse read a board's name in any case: the same board must not be added a second time, or take
    the name it was looked up by. Lever tells the cases apart."""
    api = "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"
    web.responses[api.format("ACME")] = web.responses[api.format("acme")]
    before = watchlist.read_text()
    out = run(capsys, "-c", str(watchlist), "find", "greenhouse:ACME", "--add", "--name", "Hooli").out
    assert "Already watched as" in out and "(greenhouse:acme): nothing changed" in out
    assert watchlist.read_text() == before
    cfg = config.add_board(watchlist, "greenhouse:Acme", "Hooli")  # nor through add_board (the page, MCP)
    assert [b.entry for b in cfg.boards].count("greenhouse:acme") == 1
    assert not any(b.name == "Hooli" or b.entry == "greenhouse:Acme" for b in cfg.boards)
    assert suggest.watched(cfg.boards, "Hooli", "greenhouse:ACME")
    assert not suggest.watched(config.add_board(watchlist, "lever:globex").boards, "Hooli", "lever:GLOBEX")


def test_hidden_says_what_the_filters_hide(web, watchlist, capsys):
    run(capsys, "-c", str(watchlist), "fetch")
    assert run(capsys, "-c", str(watchlist), "hidden").out.startswith("2 job(s) hidden: excluded 1, place 1")
    out = run(capsys, "-c", str(watchlist), "hidden", "place").out
    assert "  Acme: Account Executive  (location)  `greenhouse:acme:" in out
    out = run(capsys, "-c", str(watchlist), "hidden", "excluded", "--limit", "0").out
    assert out.endswith("...and 1 more (--limit)\n")


def test_find_a_board_with_no_roles_listed(capsys, monkeypatch):
    # a link names its board even when the site lists nothing, e.g. one that sends visitors to another careers site
    monkeypatch.setattr(cli.sources, "probe",
                        lambda q, limited=None, untested=None: [("icims", "jobs-initech.icims.com", [])])
    out = run(capsys, "find", "https://jobs-initech.icims.com/jobs/search").out
    assert "icims:jobs-initech.icims.com  (no open roles listed)  https://jobs-initech.icims.com/jobs/search" in out
    assert "e.g." not in out and "careers page" in out


def test_run_then_digest_shows_only_new_jobs(web, watchlist, capsys):
    out = run(capsys, "-c", str(watchlist), "run")
    assert "Checked 3 board(s): 5 open roles, 5 new." in out.err
    assert "3 matching job(s)." in out.out
    # Shown jobs don't come back unless asked for.
    assert "0 matching job(s)." in run(capsys, "-c", str(watchlist), "digest").out
    assert "3 matching job(s)." in run(capsys, "-c", str(watchlist), "digest", "--all").out


def test_peek_leaves_jobs_new(web, watchlist, capsys):
    run(capsys, "-c", str(watchlist), "fetch")
    run(capsys, "-c", str(watchlist), "digest", "--peek")
    assert "3 matching job(s)." in run(capsys, "-c", str(watchlist), "digest").out


def test_mark_list_show(web, watchlist, capsys):
    run(capsys, "-c", str(watchlist), "fetch")
    assert "lever:globex:aaaa-1111: applied" in run(capsys, "-c", str(watchlist), "mark", "applied", "aaaa-1111",
                                                     "--note", "referral").out
    listed = run(capsys, "-c", str(watchlist), "list", "--status", "applied").out
    assert "Machine Learning Engineer" in listed and "(referral)" in listed
    shown = run(capsys, "-c", str(watchlist), "show", "aaaa-1111").out
    assert shown.startswith("# Machine Learning Engineer") and "applied (referral)" in shown


def test_show_posting_leaves_out_the_tracking_lines(web, watchlist, capsys, tmp_path):
    run(capsys, "-c", str(watchlist), "fetch")
    posting = run(capsys, "-c", str(watchlist), "show", "aaaa-1111", "--posting").out
    assert posting.startswith("# Machine Learning Engineer") and "first seen" not in posting
    saved = tmp_path / "posting.md"
    run(capsys, "-c", str(watchlist), "show", "aaaa-1111", "--posting", str(saved))
    assert saved.read_text() == posting


def test_show_says_which_filter_hides_a_job(web, watchlist, capsys):
    run(capsys, "-c", str(watchlist), "fetch")
    assert "Hidden from Today" not in run(capsys, "-c", str(watchlist), "show", "aaaa-1111").out
    watchlist.write_text(watchlist.read_text().replace("exclude_titles: [contract]", "exclude_titles: [machine]"))
    shown = run(capsys, "-c", str(watchlist), "show", "aaaa-1111").out
    assert "Hidden from Today by your excluded filter: title matches 'machine'" in shown


def test_errors_are_one_line(web, watchlist, tmp_path):
    with pytest.raises(SystemExit, match="jobwatch: no job matches 'nope'"):
        cli.main(["-c", str(watchlist), "show", "nope"])
    with pytest.raises(SystemExit, match="no config found"):
        cli.main(["-c", str(tmp_path / "missing.yaml"), "fetch"])


def test_config_validation(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("companies: [monster:acme, lever:a]\n")
    cfg = config.load(p)  # a source this version doesn't know is set aside, not fatal
    assert [b.board for b in cfg.boards] == ["a"]
    assert [(b.source, b.board) for b in cfg.unknown] == [("monster", "acme")]
    p.write_text("companies: [lever:a, lever:a]\n")
    with pytest.raises(config.ConfigError, match="listed twice"):
        config.load(p)
    p.write_text("companies: [lever:a]\nfilters: {min_pay: 1}\n")
    with pytest.raises(config.ConfigError, match="min_pay"):
        config.load(p)


def test_mcp_server_imports():
    pytest.importorskip("mcp")
    from jobwatch import mcp_server

    assert mcp_server.server


def test_add_mark_and_list_applications(watchlist, capsys):
    c = ("-c", str(watchlist))
    applied = (date.today() - timedelta(days=10)).isoformat()  # recent: not gone quiet yet
    assert run(capsys, *c, "add", "Umbrella", "Principal Engineer", "--on", applied, "--next", "call Ana",
               "--follow-up", "2000-01-02").out == ("manual:umbrella:principal-engineer: applied\n"
                                                    "  Watch Umbrella for new roles? jobwatch suggest --add Umbrella "
                                                    "(or --dismiss Umbrella, and it isn't asked again)\n")
    store = Store(config.load(watchlist).state)  # a recruiter call on record: without one it is cold, never due
    store.add_round("manual:umbrella:principal-engineer", kind="recruiter_screen", state="done", day=applied)
    store.close()
    run(capsys, *c, "add", "Globex", "Staff Engineer", "--url", "https://globex.example/1")
    run(capsys, *c, "mark", "screening", "staff-engineer", "--note", "recruiter screen done")
    out = run(capsys, *c, "apps").out
    assert "2 applied" not in out and "1 applied, 1 screening. **1 to follow up on now.**" in out
    head = f"### Umbrella: Principal Engineer\n**applied** · applied {applied}\n"
    assert head + "**Due:** call Ana · follow up 2000-01-02" in out
    assert "### Globex: [Staff Engineer](https://globex.example/1)" in out and "Note: recruiter screen done" in out
    assert "Globex" not in run(capsys, *c, "applications", "--due").out
    with pytest.raises(SystemExit, match="isn't a date"):
        cli.main([*c, "add", "X", "Y", "--follow-up", "someday"])


def test_mark_without_a_status_keeps_it(watchlist, capsys):
    """News on an application (the recruiter replied) shouldn't need its stage looked up and said again."""
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Umbrella", "Principal Engineer", "--on", "2026-09-01")
    run(capsys, *c, "mark", "screening", "principal-engineer")
    assert run(capsys, *c, "mark", "principal-engineer", "--add-note", "screen moved to Friday", "--next",
               "screen Friday").out == "manual:umbrella:principal-engineer: screening\n"
    out = run(capsys, *c, "apps").out
    assert "**screening** · applied 2026-09-01" in out and ": screen moved to Friday" in out
    run(capsys, *c, "mark", "principal-engineer", "--add-note", "2026-09-30: recruiter called")  # recorded late
    assert "screen moved to Friday 2026-09-30: recruiter called" in run(capsys, *c, "apps").out
    with pytest.raises(SystemExit, match="which job"):
        cli.main([*c, "mark", "applied"])
    with pytest.raises(SystemExit, match="no job"):
        cli.main([*c, "mark", "nothing-like-this", "--add-note", "x"])


def test_mark_with_an_empty_note_keeps_the_note(watchlist, capsys):
    """`--note "$(...)"` whose command failed hands mark an empty note; that mustn't erase the one there."""
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Umbrella", "Principal Engineer", "--note", "met Ana at the meetup")
    with pytest.raises(SystemExit, match="would erase the note"):
        cli.main([*c, "mark", "principal-engineer", "--note", " ", "--next", "call Ana"])
    out = run(capsys, *c, "apps").out
    assert "met Ana at the meetup" in out and "call Ana" not in out


def test_mark_by_company_name_with_the_status_after(watchlist, capsys):
    """The company is enough when you've applied there once; when it names more, nothing changes."""
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Umbrella", "Principal Engineer")
    run(capsys, *c, "add", "Hooli", "Staff Engineer")
    run(capsys, *c, "add", "Hooli", "Platform Engineer")
    assert run(capsys, *c, "mark", "umbrella", "interviewing", "--next", "panel Thursday").out == \
        "manual:umbrella:principal-engineer: interviewing\n"
    assert "**interviewing**" in run(capsys, *c, "apps").out and "panel Thursday" in run(capsys, *c, "apps").out
    assert run(capsys, *c, "show", "UMBRELLA").out.startswith("# Principal Engineer")
    with pytest.raises(SystemExit) as e:
        cli.main([*c, "mark", "hooli", "screening"])
    assert str(e.value).startswith("jobwatch: 'hooli' matches 2 jobs; give the key of one:")
    assert "  manual:hooli:platform-engineer  Hooli: Platform Engineer (applied)" in str(e.value)
    assert "screening" not in run(capsys, *c, "list").out  # neither changed
    assert run(capsys, *c, "mark", "screening", "manual:hooli:staff-engineer").out == \
        "manual:hooli:staff-engineer: screening\n"

def test_mark_text_gives_a_hand_added_job_its_posting(watchlist, web, tmp_path, capsys):
    """The posting found later (or a copy, once it's gone): scored, prepped and kept with the application."""
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Umbrella", "Principal Engineer")
    posting = tmp_path / "posting.txt"
    posting.write_text("Build LLM agents and RAG in Python. The base pay range is 180,000 - 220,000 USD.")
    run(capsys, *c, "mark", "principal-engineer", "--text", str(posting))
    shown = run(capsys, *c, "show", "principal-engineer").out
    assert "Build LLM agents and RAG in Python." in shown and "applied" in shown
    assert "· $180K–$220K" in run(capsys, *c, "apps").out
    kept = run(capsys, *c, "package", "principal-engineer").out.split("Posting as it read on ")[1].split(": ", 1)[1]
    assert "Build LLM agents" in Path(kept.splitlines()[0]).read_text()
    run(capsys, *c, "fetch")
    with pytest.raises(SystemExit, match="comes from its board"):
        cli.main([*c, "mark", "aaaa-1111", "--text", str(posting)])


def test_mark_on_corrects_the_day_applied(watchlist, capsys):
    """A referral recorded late: `mark applied --on` fixes the day; marking again without it keeps that day."""
    c = ("-c", str(watchlist))
    run(capsys, *c, "add", "Umbrella", "Principal Engineer", "--status", "queued")
    run(capsys, *c, "mark", "applied", "principal-engineer")
    run(capsys, *c, "mark", "applied", "principal-engineer", "--on", "2026-09-01")
    assert "applied 2026-09-01" in run(capsys, *c, "apps").out
    run(capsys, *c, "mark", "screening", "principal-engineer")
    assert "applied 2026-09-01" in run(capsys, *c, "apps").out


def test_mcp_runs_the_server_with_the_watchlist_given(watchlist, monkeypatch):
    pytest.importorskip("mcp")
    from jobwatch import mcp_server

    seen = []
    monkeypatch.delenv("JOBWATCH_CONFIG", raising=False)
    monkeypatch.setattr(mcp_server, "main", lambda: seen.append(os.environ["JOBWATCH_CONFIG"]))
    cli.main(["-c", str(watchlist), "mcp"])
    assert seen == [str(watchlist)]


def test_mcp_without_the_mcp_package_says_how_to_get_it(monkeypatch):
    import jobwatch

    monkeypatch.delitem(sys.modules, "jobwatch.mcp_server", raising=False)
    monkeypatch.delattr(jobwatch, "mcp_server", raising=False)
    for name in [m for m in sys.modules if m == "mcp" or m.startswith("mcp.")] or ["mcp"]:
        monkeypatch.setitem(sys.modules, name, None)
    with pytest.raises(SystemExit, match=r"pip install --upgrade 'jobwatch\[mcp\]'"):
        cli.main(["mcp"])


def test_registry_entry_matches_the_release():
    """The MCP Registry lists the version in server.json and checks the README on PyPI names the server."""
    import json

    from jobwatch import __version__

    root = Path(__file__).parent.parent
    entry = json.loads((root / "server.json").read_text())
    assert entry["version"] == entry["packages"][0]["version"] == __version__
    assert f"mcp-name: {entry['name']}" in (root / "README.md").read_text()


def test_python_dash_m_runs_the_command_line(tmp_path, capsys, monkeypatch):
    import runpy
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["jobwatch", "init", "mine.yaml"])
    runpy.run_module("jobwatch", run_name="__main__")
    assert (tmp_path / "mine.yaml").is_file()
    with pytest.raises(SystemExit, match="exists"):  # errors end the same way as the console script
        runpy.run_module("jobwatch", run_name="__main__")


def test_bare_jobwatch_starts_the_page_like_ui(monkeypatch):
    started = []
    monkeypatch.setattr("jobwatch.service.installed_port", lambda: None)
    monkeypatch.setattr(cli, "ui_running", lambda port: False)
    monkeypatch.setattr(cli, "cmd_ui", lambda args: started.append((args.port, args.no_browser, args.config)))
    assert cli.build_parser().parse_args(["-c", "x.yaml"]).command is None
    cli.main(["-c", "x.yaml"])
    assert started == [(8765, False, "x.yaml")]


def test_bare_jobwatch_opens_the_running_page_without_a_second_server(monkeypatch, capsys):
    opened = []
    monkeypatch.setattr("jobwatch.service.installed_port", lambda: 9001)
    monkeypatch.setattr(cli, "ui_running", lambda port: port == 9001)
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    monkeypatch.setattr(cli, "cmd_ui", lambda args: pytest.fail("started a second server"))
    cli.main([])
    assert opened == ["http://jobwatch.localhost:9001/"]
    assert "already running" in capsys.readouterr().err


def test_ui_running_probe_sees_only_jobwatch():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Page(BaseHTTPRequestHandler):
        server_version = "jobwatch/9"

        def do_GET(self):
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    class Other(Page):
        server_version = "nginx/1"

    for handler, expected in ((Page, True), (Other, False)):
        srv = HTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            assert cli.ui_running(srv.server_address[1]) is expected
        finally:
            srv.shutdown()
            srv.server_close()
    assert cli.ui_running(1) is False


def test_help_mentions_bare_jobwatch_and_subcommands_are_unchanged(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0
    assert "alone" in capsys.readouterr().out
    args = cli.build_parser().parse_args(["ui", "--port", "9", "--no-browser"])
    assert args.func is cli.cmd_ui and args.port == 9 and args.no_browser
    assert cli.build_parser().parse_args(["list"]).func is cli.cmd_list
