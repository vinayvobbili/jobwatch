"""Settings' "Open in reader" (GET /api/watchlist/file): the watchlist's own text only, secret-looking values hidden."""

from jobwatch.web import App


def test_the_reader_serves_only_the_watchlist_and_hides_secret_values(tmp_path):
    path = tmp_path / "jobwatch.yaml"
    path.write_text("companies:\n  - greenhouse:acme\nchat:\n  max_tokens: 1500\n  api_key: sk-demo-123\n"
                    "extra: {app_password: hunter2, name: Globex}\n# token: in a comment\n")
    (tmp_path / "other.yaml").write_text("secret: no\n")
    got = App(path).get_watchlist_file({"path": [str(tmp_path / "other.yaml")]})
    assert got["path"] == str(path) and got["hidden"] == 2
    assert "greenhouse:acme" in got["text"] and "max_tokens: 1500" in got["text"] and "name: Globex" in got["text"]
    assert "sk-demo-123" not in got["text"] and "hunter2" not in got["text"] and "api_key: ••••" in got["text"]
    assert "secret: no" not in got["text"]
