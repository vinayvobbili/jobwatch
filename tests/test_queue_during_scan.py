"""While a check of the boards runs it shares the process, and building the Queue's answer takes many times as long:
the page is given the last answer at once, until something is changed through the page."""

from concurrent.futures import Future

from jobwatch import config
from jobwatch.store import Store
from jobwatch.web import App


def test_the_queue_gives_its_last_answer_during_a_check(watchlist, web):
    app = App(watchlist)
    app.post_fetch({})
    store = Store(config.load(watchlist).state)
    key = store.jobs(("new", "shown"))[0][0].key
    store.set_status([key], "queued")
    store.close()
    first = app.get_queue({"part": ["list"]})
    assert [c["key"] for c in first] == [key]
    app.refresher._current = Future()  # a check is running
    store = Store(config.load(watchlist).state)
    store.set_status([key], "shown")  # left the queue behind the page's back
    store.close()
    assert app.get_queue({"part": ["list"]}) is first  # at once, as it was
    app.posts += 1  # something was changed through the page
    assert app.get_queue({"part": ["list"]}) == []
