"use strict";
// "Hide older postings" (filters.max_age_days): the input, its plain-words help and its inline error. The same field is
// in Settings and in the Filters dialog; filters.age_limit (filters.py) checks the same bounds when it's saved.
const AGE_LIMIT_MAX = 365;
const AGE_LIMIT_LABEL = "Hide postings older than (days)";
const AGE_LIMIT_HINT = "blank: no limit";
const AGE_LIMIT_HELP = "Only hides jobs jobwatch can't confirm are still open (from job alerts like LinkedIn, Indeed, " +
  "Ladders or Built In emails, added by hand, from Hacker News or from VC portfolio boards) once the posting is more " +
  "than this many days old, counted from today. Never roles read from a company's own job board. Nothing is deleted: " +
  "raise it or clear it and they come back. A job with no posting date counts from the day jobwatch first saw it. " +
  `Whole days from 1 to ${AGE_LIMIT_MAX}; blank means no limit.`;

// The typed days as {value, error}: value is a whole number, or null for blank (no limit).
function ageLimitCheck(text) {
  const t = String(text ?? "").trim();
  if (!t) return { value: null, error: "" };
  const n = Number(t);
  if (!Number.isInteger(n) || n < 1 || n > AGE_LIMIT_MAX)
    return { value: null, error: `Use a whole number of days from 1 to ${AGE_LIMIT_MAX}, or leave it blank for no limit.` };
  return { value: n, error: "" };
}

// The number box, and under it a line that says what's wrong as you type (the same words a save would give).
// => {input, el, check()}: put `el` on the page; check() shows the error and says whether the box is fine.
function ageLimitField(value) {
  const input = h("input", { type: "number", min: 1, max: AGE_LIMIT_MAX, step: 1, placeholder: "e.g. 30",
    "aria-label": AGE_LIMIT_LABEL });
  input.value = value ?? "";
  const err = h("div", { class: "small error", role: "alert" });
  const check = () => {
    const { error } = ageLimitCheck(input.value);
    err.textContent = error;
    input.setAttribute("aria-invalid", error ? "true" : "false");
    return !error;
  };
  input.addEventListener("input", check);
  return { input, el: h("div", { class: "agelim" }, input, err), check };
}
