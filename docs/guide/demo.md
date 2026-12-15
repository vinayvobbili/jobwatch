# Try it with sample data

See every part of jobwatch before you give it anything of yours.

- On the first screen, press **Try it with sample data**. Or, in a terminal: `jobwatch ui --demo`.
- A page opens with made-up jobs from five pretend companies (Acme, Globex, Initech, Umbrella, Hooli), applications
  at every stage, interview rounds, pay notes, contacts, stories, prep sheets and four months of history for Insights.
- **Pip's tour** sits at the bottom left and lists what to try on each tab. Tick steps off, press **Show me** to be
  taken to the thing, and **Next** to move to the following tab. The minus button folds it away; **Hide the tour for
  good** removes it. The info button explains what is made up and what is switched off.
- Press **Exit demo** in the amber strip at the top to go back to your own page. The sample folder is deleted.

## What it never does

- It never opens your own watchlist, store, resume or files. It runs from a temporary folder, as a second jobwatch on
  its own address (`jobwatch.localhost:8797`; another port when that one is busy), so your saved settings stay apart.
- It never calls a model. Fit scores and the chat's answer are fixed samples.
- It reaches nothing outside the page: no job board, no website, no mail. Check for new jobs is hidden.
- It sends nothing and shows no notification.

Everything you change in the demo is thrown away when it ends. With `jobwatch ui --demo --port 9000` the page uses that
port. The strip is the same one that marks a test copy or a dev page (see [Prod and dev](prod-and-dev.md)).

## For developers

The data is `jobwatch/demo/seed.py` (also run by `scripts/demo/seed.py`, which the videos and screenshots use); the
page is `jobwatch/demo/session.py`, kept off the network and the models by `guard.py`; `launch.py` is how the real page
starts it. The tour is `static/page/tour.js`, its words `tour-steps.js`.
