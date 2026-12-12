"""jobwatch: watch company job boards and get a ranked digest of new matches."""

__version__ = "0.16.0"

# The local page's own name, so it doesn't read as just "localhost" beside other local apps. Every *.localhost
# name reaches this machine without setup (macOS resolves them, as do browsers), and never the web.
APP_HOST = "jobwatch.localhost"
# The dev page's name (`jobwatch dev`, on its own port and a copy of the data), so it never reads as the real one.
DEV_HOST = "jobwatch-dev.localhost"
# The rehearse pages' own name (web.py: _rehearse_site): a secure origin of their own, apart from the page's, so their
# mic and saved ratings work without a sheet ever reaching the page's origin. It answers nothing else.
REHEARSE_HOST = "jobwatch-rehearse.localhost"
# What scripts/demo/seed.py leaves in the folder of a demo watchlist (made-up data), so its page says it is one.
DEMO_MARK = ".jobwatch-demo"

# The guide (docs/guide in the repo): where messages send people for the details.
GUIDE = "https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide"
