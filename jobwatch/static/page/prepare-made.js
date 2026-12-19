"use strict";
// "How this was made" (preptrace.py, the `made` of GET /api/prepare): each model step of this job's Prepare, with the
// model that answered, the route (Claude API, agy, this computer), the effort sent, the tokens and what it cost by the
// spend ledger's prices, the total, and what is left of the Claude credit. Folded by default: one line says the total.
const MADE_ROUTE = { "Claude API": "cloud", agy: "sparkle", "this computer": "lock", "shortlist-ai": "gauge" };
function madeCall(c) {
  const tokens = c.tokens ? `${c.tokens.in.toLocaleString()} in / ${c.tokens.out.toLocaleString()} out` : "";
  return h("li", { class: "pm-call", "data-kind": c.failed ? "failed" : c.cached ? "cached" : "ran" },
    h("span", { class: "pm-ico", "aria-hidden": "true" }, icon(MADE_ROUTE[c.route] || "cloud", 13)),
    h("span", { class: "pm-what" }, c.what),
    h("span", { class: "pm-who" }, [c.model, c.route].filter(Boolean).join(" · ")),
    c.effort ? h("span", { class: "pm-tag", title: "The effort sent with the call" }, `effort ${c.effort}`) : null,
    tokens ? h("span", { class: "pm-tag" }, tokens) : null,
    h("span", { class: "pm-cost" }, c.cost),
    c.failed ? h("span", { class: "pm-note" }, `Didn't answer: ${c.failed}. The next model was tried.`) : null);
}
// `leave()`: shuts the dialog, so the Settings card the link opens isn't under it.
function madeSection(made, leave) {
  if (!made || !made.steps?.length) return null;
  const credit = (made.credit || [])[0];
  const total = made.usd ? `$${made.usd.toFixed(3)} on the Claude API` : "No Claude API cost";
  const left = credit ? ` · $${credit.left.toFixed(2)} of $${credit.cap.toFixed(2)} credit left` : "";
  return h("details", { class: "prep-made" },
    h("summary", {}, icon("layers", 14), h("b", {}, "How this was made"), h("span", { class: "pm-sum" }, total + left)),
    made.steps.map(s => h("div", { class: "pm-step" },
      h("div", { class: "pm-head" }, h("b", {}, s.label), s.usd ? h("span", { class: "pm-cost" }, `$${s.usd.toFixed(3)}`) : null,
        s.at ? h("span", { class: "muted small" }, madeAt(s.at) || "") : null),
      s.calls.length ? h("ul", { class: "pm-calls" }, s.calls.map(madeCall))
        : h("p", { class: "muted small" }, "No model was asked: every answer came from what was kept or from your files."))),
    h("p", { class: "small muted" }, "Prices are the ones the spend ledger uses. agy is covered by its subscription and " +
      "this computer's model costs nothing. ",
      h("a", { href: "#set-prepare", onclick: () => leave?.() },"Choose the model and effort in Settings → AI & fit scores → Prepare"), "."));
}
