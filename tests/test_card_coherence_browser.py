"""One job card never says two things about the same fact. The Why row's icon and colour follow the sign of what it
says (a reason in favor is ticked, never the red cross of the skip it sits under; one to skip is crossed; ask first
and score first are amber and a gauge); a posting that lists no must-haves says so in words, not "must-haves 0/0", and
its ring is not called an excellent fit; Worth it says what it weighs, so 75 beside a fit of 100 is no puzzle.
Headless Chromium through Playwright; the jobs are made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_card_header_browser's do)

from .test_browser import browser, jobs, watchlist  # noqa: F401
from .test_card_header_browser import today  # noqa: F401

CHECK, CROSS = "M20 6 9 17l-5-5", "M18 6 6 18M6 6l12 12"

DRAW = """async () => {
  const d = await api("/api/digest?part=list"), base = d.jobs[0];
  const fit = { ...base.fit, score: 100, must_haves_met: 0, must_haves_total: 0, gaps: [],
    scored_by: "claude:claude-sonnet-5-5" };
  const advice = (action, reasons, though, rest) => ({ action, reasons, though, codes: [], line: "", link: null,
    rest: rest || { reasons, though } });
  const verdict = (call, text) => ({ call, text });
  const mk = (name, over) => ({ ...base, key: "x:" + name, company: "Initech", title: "Software Engineer, Agents",
    locations: ["United States (Remote)", "Canada (Remote)"], age_days: 9, fit, worth: { score: 75, parts: {
      pay: { score: 90, input: "$415K" }, fit: { score: 100, input: "100" } } }, ...over });
  const variants = {
    "favor only": mk("a", { advice: advice("skip", ["on-site in Austin, Texas, not Denver"],
        ["the posted pay goes up to $415K"], { reasons: [], though: ["the posted pay goes up to $415K"] }),
      verdict: verdict("stretch", "Queue it, but it's a stretch: on-site in Austin, Texas, not Denver.") }),
    "skip": mk("b", { advice: advice("skip", ["you applied to 2 roles at Globex this past week"], []),
      verdict: verdict("hold", "Hold off: you applied to 2 roles at Globex this past week.") }),
    "queue": mk("c", { advice: advice("queue", ["you know Pat Lee there: ask for a referral first"], []),
      verdict: verdict("apply", "Queue it: the posted pay goes up to $415K.") }),
    "ask": mk("d", { advice: advice("ask", ["Initech has an office near Denver: ask"], []),
      verdict: verdict("stretch", "Queue it, ask first: Initech has an office near Denver.") }),
    "score": mk("e", { fit: null, worth: null, advice: advice("score", ["the posted pay goes up to $415K"], []),
      verdict: verdict("score", "Score it first: the posted pay goes up to $415K.") }),
    "some must-haves": mk("f", { fit: { ...fit, score: 84, must_haves_met: 4, must_haves_total: 5 } }),
  };
  const host = document.querySelector(".card.job").parentElement;
  host.replaceChildren();
  for (const [name, job] of Object.entries(variants)) {
    const card = todayCard(job, false, 0);
    card.dataset.variant = name;
    host.append(card);
  }
  return Object.keys(variants);
}"""


def card(page, name):
    return page.locator(f'[data-variant="{name}"]')


def test_the_why_rows_icon_and_colour_agree_with_the_sign_of_what_it_says(today):
    today.evaluate(DRAW)
    sign = lambda name: card(today, name).locator(".advice").first  # noqa: E731
    path = lambda name: sign(name).locator("svg path").first.get_attribute("d")  # noqa: E731
    # "In its favor" under a skip: ticked and green, with the text that says so, never crossed red
    favor = sign("favor only")
    assert favor.get_attribute("data-sign") == "favor" and "queue" in favor.get_attribute("class")
    assert sign("favor only").inner_text().lower().startswith("in its favor: the posted pay")
    assert path("favor only") == CHECK
    # a reason to skip is crossed; one to queue ticked; ask first amber alert; score first a gauge
    assert path("skip") == CROSS and sign("skip").get_attribute("data-sign") == "skip"
    assert path("queue") == CHECK and sign("queue").get_attribute("data-sign") == "queue"
    assert sign("ask").get_attribute("data-sign") == "ask" and path("ask") not in (CHECK, CROSS)
    assert sign("score").get_attribute("data-sign") == "score" and path("score") not in (CHECK, CROSS)
    colour = lambda name: sign(name).locator("svg").first.evaluate("e => getComputedStyle(e).color")  # noqa: E731
    assert colour("favor only") == colour("queue") != colour("skip")


def test_a_posting_with_no_must_haves_says_so_and_its_ring_is_not_an_excellent_fit(today):
    today.evaluate(DRAW)
    shown = card(today, "favor only")
    stats = shown.locator(".fitstats small").first
    assert stats.inner_text() == "no must-haves found" and "must-haves 0/0" not in shown.inner_text()
    assert "lists no must-haves" in stats.get_attribute("title")
    ring = card(today, "favor only").locator(".fitbox.scored")
    assert ring.get_attribute("title").startswith("100/100 on nice-to-haves only")
    assert "Excellent" not in ring.get_attribute("title")
    assert card(today, "favor only").locator('.fitring [role="img"]').get_attribute("aria-label") == \
        "Fit 100 out of 100, No must-haves found"
    # a posting with must-haves reads as before
    assert card(today, "some must-haves").locator(".fitstats small").first.inner_text() == "must-haves 4/5"
    some = card(today, "some must-haves").locator(".fitbox.scored")
    assert some.get_attribute("title").startswith("Strong fit: 84/100")


def test_worth_it_says_what_it_weighs_so_75_beside_a_fit_of_100_is_no_puzzle(today):
    today.evaluate(DRAW)
    worth = card(today, "favor only").locator(".fitstats small.worth")
    assert worth.inner_text() == "worth it 75"
    tip = worth.get_attribute("title")
    assert "weighs the whole job" in tip and "ring is only how well your resume matches" in tip
    assert "pay 90" in tip  # and the parts it was made from are still listed
