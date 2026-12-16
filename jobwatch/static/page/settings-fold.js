"use strict";
// Long Settings cards fold (Companies you watch has hundreds of tiles). The card's title becomes a real button, like the
// Job titles card's (title-rules.js): a chevron, the title and its count ("Companies you watch, 487"), aria-expanded,
// Enter and Space for free. A long card starts folded, a short one open; the browser remembers the last choice per card.
// Everything stays in the page while folded (just hidden), so Save still reads it.

const FOLD_AFTER = 12;  // a card with more than this many items starts folded

// Whether a card starts folded: what this browser chose ("1" folded, "0" open), else folded when long.
function foldStartsFolded(saved, count) {
  return saved === "1" ? true : saved === "0" ? false : count > FOLD_AFTER;
}

// => update(): redraw the count after the list changed. `count()` is the number of items now.
function foldSettingsCard(card, id, count) {
  const title = card.querySelector(".set-head h3");
  if (!title) return () => {};
  const key = `settings.fold.${id}`;
  const name = title.textContent.trim();
  const chip = h("span", { class: "tr-count" });
  const btn = h("button", { class: "tr-head set-fold", type: "button" }, icon("chevron", 15),
    h("span", { class: "tr-title" }, name), chip);
  title.replaceChildren(btn);
  const set = folded => { card.classList.toggle("folded", folded); btn.setAttribute("aria-expanded", String(!folded)); };
  btn.addEventListener("click", () => {
    const f = !card.classList.contains("folded");
    set(f); remember(key, f ? "1" : "0");
  });
  const update = () => {
    const n = count();
    chip.textContent = n.toLocaleString();
    btn.setAttribute("aria-label", `${name}, ${n.toLocaleString()}`);
  };
  update();
  set(foldStartsFolded(remembered(key, ""), count()));
  return update;
}
