"""While a check of the boards runs it shares the process, and building the Queue's answer takes many times as long:
the page is given the last answer at once, until something is changed through the page, less any job that has left
the queue since by any way (the extension, MCP, the command line)."""

from concurrent.futures import Future

from jobwatch import config
from jobwatch.store import Store
from jobwatch.web import App


def test_the_queue_gives_its_last_answer_during_a_check_without_jobs_that_left(watchlist, web, monkeypatch):
    app = App(watchlist)
    app.post_fetch({})
    store = Store(config.load(watchlist).state)
    first, second = [j.key for j, _ in store.jobs(("new", "shown"))[:2]]
    store.set_status([first, second], "queued")
    store.close()
    assert {c["key"] for c in app.get_queue({"part": ["list"]})} == {first, second}
    app.refresher._current = Future()  # a check is running
    store = Store(config.load(watchlist).state)
    store.set_status([first], "applied")  # left the queue behind the page's back (the extension's Submit)
    store.close()
    monkeypatch.setattr("jobwatch.web.queue", lambda *a: (_ for _ in ()).throw(AssertionError("built again")))
    assert [c["key"] for c in app.get_queue({"part": ["list"]})] == [second]  # at once, without it
    monkeypatch.undo()
    app.posts += 1  # something was changed through the page
    assert [c["key"] for c in app.get_queue({"part": ["list"]})] == [second]
