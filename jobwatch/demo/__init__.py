"""Demo mode: jobwatch on a throwaway folder of made-up jobs, applications, rounds, comps, stories and interview prep,
with a guided tour. `jobwatch ui --demo` runs it; the first-run page's "Try it with sample data" starts it beside the
real page. seed.py makes the data, session.py runs the page on it, guard.py keeps it off the network, off models and
off the real data, and launch.py is how the real page starts it."""

# The page the demo prefers (a free one is taken when it is busy): the same address each time, so the browser keeps
# what the tour remembered (localStorage belongs to the address).
DEMO_PORT = 8797
