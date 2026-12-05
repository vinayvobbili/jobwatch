"""A page started on a watchlist that doesn't exist yet read and wrote the default database, which held another
watchlist's data: that one had no state: line, and neither did the new file once the page saved it."""

from jobwatch import cli, config
from jobwatch.store import Store
from jobwatch.web import serve


def test_a_new_watchlist_never_attaches_to_a_default_database_that_holds_data(tmp_path, capsys):
    config.DEFAULT_STATE.parent.mkdir(parents=True)  # conftest points it into tmp_path
    Store(config.DEFAULT_STATE).close()  # someone's search is already there
    theirs = config.DEFAULT_STATE.read_bytes()
    new = tmp_path / "trial" / "jobwatch.yaml"
    own = tmp_path / "trial" / "jobwatch-data" / "state.db"

    server = serve(new, port=0, open_browser=False, token="t", background=False)
    try:
        app = server.app
        assert f"database: {own}" in capsys.readouterr().err
        assert app.get_settings({})["database"] == str(own)
        app.ext_token()  # asked before there is any watchlist
        app.post_settings({"filters": {"titles": ["engineer"]}})
        app.post_settings({"filters": {"titles": ["developer"]}})  # a later save keeps the lines
        app._with_store(lambda cfg, store: store.log("deploy", "made-up line"))
    finally:
        server.server_close()  # never served: nothing to shut down
    assert config.load(new).state == own and own.is_file()
    assert config.load(new).cache == own.parent / "cache"
    assert config.DEFAULT_STATE.read_bytes() == theirs
    assert [p.name for p in config.DEFAULT_STATE.parent.iterdir()] == [config.DEFAULT_STATE.name]

    # `init` writes the same lines, `init --force` keeps them, and --share-data is how to share on purpose
    other = tmp_path / "other" / "watch.yaml"
    cli.main(["init", str(other)])
    cli.main(["init", str(other), "--force"])
    assert config.load(other).state == other.parent / "watch-data" / "state.db"
    cli.main(["init", str(other), "--force", "--share-data"])
    assert config.load(other).state == config.DEFAULT_STATE

    # as before: the watchlist a run without -c creates, and one that exists without a state: line
    usual = config.DEFAULT_PATHS[1]
    assert config.add_board(usual, "lever:globex").state == config.DEFAULT_STATE
    old = tmp_path / "old.yaml"
    old.write_text("companies: [lever:globex]\n")
    assert config.add_board(old, "lever:initech").state == config.DEFAULT_STATE
    assert "state:" not in old.read_text() + usual.read_text()
