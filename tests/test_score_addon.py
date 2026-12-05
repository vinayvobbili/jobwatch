"""A plain install, without the scoring add-on: blank fit scores say how to add it, and nothing fails over it."""

import yaml

from jobwatch import ai, cli, config, report, watch
from jobwatch.store import Store
from jobwatch.web import App


def test_plain_install_says_how_to_add_scoring(watchlist, web, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("jobwatch.score.installed", lambda: False)
    (watchlist.parent / "cv.md").write_text("Python, LLMs, RAG")
    raw = yaml.safe_load(watchlist.read_text())
    watchlist.write_text(yaml.safe_dump({**raw, "resume": "cv.md", "scoring": {"top": 5}}))
    cfg = config.load(watchlist)
    store = Store(cfg.state)
    watch.fetch_all(cfg, store)

    # a digest that asked for scores is still made (it used to stop with only the error)
    digest = watch.build_digest(cfg, store)
    assert digest.entries and "pip install 'jobwatch[score]'" in report.to_markdown(digest)
    assert {w["code"] for w in watch.unscored_reasons(cfg, store).values()} == {"no_addon"}
    # the command for this install (uv, pipx, pip)
    assert ai.INSTALL_SCORE in App(str(watchlist)).get_scoring({})["hint"]

    cli.main(["init", str(tmp_path / "new.yaml")])
    assert "jobwatch[score]" in capsys.readouterr().out
