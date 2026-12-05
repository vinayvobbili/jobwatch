"""One job card never says two things about the same fact. Each Why bullet's sign follows what it says (a point in
favor is a green dot, never a red cross; a reason to skip is crossed; ask first and score first have their own
icons); a posting that lists no must-haves says so in words, not "must-haves 0/0", and its ring is not called an
excellent fit; Worth it says what it weighs, so 75 beside a fit of 100 is no puzzle.
Headless Chromium through Playwright; the jobs are made up. Skipped where Playwright or its browser isn't installed."""
# ruff: noqa: F811  (the fixtures come from test_browser by name, as test_card_header_browser's do)

from .test_browser import browser, jobs, watchlist  # noqa: F401
from .test_card_header_browser import today  # noqa: F401

CHECK, CROSS = "M20 6 9 17l-5-5", "M18 6 6 18M6 6l12 12"

DRAW = """async () => {
  const d = await api("/api/digest?part=list"), base = d.jobs[0];
  const fit = { ...base.fit, score: 100, must_haves_met: 0, must_haves_total: 0, gaps: [],
    scored_by: "claude:claude-sonnet-5-5" };
  const why = (sign, text) => ({ why_points: { beside: [{ sign, text }], alone: [{ sign, text }] } });
  const verdict = (call, text) => ({ call, text });
  const mk = (name, over) => ({ ...base, key: "x:" + name, company: "Initech", title: "Software Engineer, Agents",
    locations: ["United States (Remote)", "Canada (Remote)"], age_days: 9, fit, worth: { score: 75, parts: {
      pay: { score: 90, input: "$415K" }, fit: { score: 100, input: "100" } } }, ...over });
  const variants = {
    "favor": mk("a", why("favor", "The posted pay goes up to $415K")),
    "skip": mk("b", why("skip", "You applied to 2 roles at Globex this past week")),
    "ask": mk("d", why("ask", "Initech has an office near Denver: ask")),
    "score": mk("e", { fit: null, worth: null, ...why("score", "The posted pay goes up to $415K") }),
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
    point = lambda name: card(today, name).locator(".whylist li").first  # noqa: E731
    path = lambda name: point(name).locator("svg path").first.get_attribute("d")  # noqa: E731
    # a point in favor is a dot, never a cross; a reason to skip is crossed; ask first and score first have their own
    assert point("favor").get_attribute("class") == "why-favor" and point("favor").locator("svg").count() == 0
    assert path("skip") == CROSS
    assert path("ask") != CROSS and path("score") not in (CROSS, path("ask"))


def test_a_posting_with_no_must_haves_says_so_and_its_ring_is_not_an_excellent_fit(today):
    today.evaluate(DRAW)
    shown = card(today, "favor")
    stats = shown.locator(".fitstats small").first
    assert stats.inner_text() == "no must-haves found" and "must-haves 0/0" not in shown.inner_text()
    assert "lists no must-haves" in stats.get_attribute("title")
    ring = card(today, "favor").locator(".fitbox.scored")
    assert ring.get_attribute("title").startswith("100/100 on nice-to-haves only")
    assert "Excellent" not in ring.get_attribute("title")
    assert card(today, "favor").locator('.fitring [role="img"]').get_attribute("aria-label") == \
        "Fit 100 out of 100, No must-haves found"
    # a posting with must-haves reads as before
    assert card(today, "some must-haves").locator(".fitstats small").first.inner_text() == "must-haves 4/5"
    some = card(today, "some must-haves").locator(".fitbox.scored")
    assert some.get_attribute("title").startswith("Strong fit: 84/100")


def test_worth_it_says_what_it_weighs_so_75_beside_a_fit_of_100_is_no_puzzle(today):
    today.evaluate(DRAW)
    worth = card(today, "favor").locator(".fitstats small.worth")
    assert worth.inner_text() == "worth it 75"
    tip = worth.get_attribute("title")
    assert "weighs the whole job" in tip and "ring is only how well your resume matches" in tip
    assert "pay 90" in tip  # and the parts it was made from are still listed
