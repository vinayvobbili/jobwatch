/**
 * Workday's search boxes (School or University, Field of Study): a text box that is not a dropdown. A person types the
 * first letters of the name, presses Enter, waits for the list and clicks the entry; typed text alone picks nothing.
 * This does the same for one box: the first three letters, Enter, the list, and the one entry that is the name wanted
 * (exactly, or the only one that starts with it). With no such entry nothing is picked and the box is emptied again:
 * the person chooses. Injected beside page.js (page.js's fillField calls it for a box the scan marked as a search box).
 *
 * The list's markup is Workday's: a row (role="option") holding the entry's own box (`promptLeafNode` or
 * `promptOption`), so each entry matches the selector twice; the chosen one sits in a `selectedItem` pill that holds a
 * `promptOption` too. An entry is its outermost row, once, never one inside a pill: counted twice, every entry read as
 * two and none was ever "the single one" (seen live: a profile's school against a list of two schools).
 */
globalThis.JWWorkday = (() => {
  const OPTION = '[data-automation-id="promptOption"], [data-automation-id="promptLeafNode"], [role="option"]';
  const LEAF = '[data-automation-id="promptLeafNode"], [data-automation-id="promptOption"]';
  const PILL = '[data-automation-id="selectedItem"]';
  const FIRST = 3; // letters typed before Enter, as the page's own instructions say

  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const norm = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const shown = (n) => n.isConnected && n.getClientRects().length > 0 && getComputedStyle(n).visibility !== 'hidden';
  /** The list's entries on screen: each one's outermost row, none inside a chosen pill. */
  const options = () => {
    const all = [...document.querySelectorAll(OPTION)].filter((n) => shown(n) && !n.closest(PILL));
    return all.filter((n) => !all.some((o) => o !== n && o.contains(n)));
  };

  async function waitFor(test, ms) {
    const end = Date.now() + ms;
    while (Date.now() < end) {
      if (test()) return true;
      await wait(40);
    }
    return !!test();
  }

  function setValue(el, text) {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, text);
    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: text ? 'insertText' : 'deleteContentBackward', data: text || null }));
  }

  const keyEvent = (el, type, key, code, which) =>
    el.dispatchEvent(new KeyboardEvent(type, { key, code, keyCode: which, which, bubbles: true, cancelable: true }));

  /** Type `text` a key at a time, as a person does, replacing what the box holds. */
  function type(el, text) {
    el.focus();
    setValue(el, '');
    let now = '';
    for (const ch of text) {
      const code = /[a-z]/i.test(ch) ? `Key${ch.toUpperCase()}` : /\d/.test(ch) ? `Digit${ch}` : ch === ' ' ? 'Space' : '';
      const which = ch.toUpperCase().charCodeAt(0);
      keyEvent(el, 'keydown', ch, code, which);
      now += ch;
      setValue(el, now);
      keyEvent(el, 'keyup', ch, code, which);
    }
  }

  const enter = (el) => ['keydown', 'keypress', 'keyup'].forEach((t) => keyEvent(el, t, 'Enter', 'Enter', 13));

  /** The index of the entry of `texts` that is `want`: the one that says it exactly, else the only one that starts with
   * it as whole words ("Globex State University at Springfield" for "Globex State University", never "Globex A&T State
   * University", nor "Globex Statewide"); -1 when none, or when several do (a list that can't be told apart is the
   * person's to choose from). */
  function choose(texts, want) {
    const w = norm(want);
    if (!w) return -1;
    const all = texts.map(norm);
    for (const test of [(t) => t === w, (t) => t.startsWith(`${w} `)]) {
      const hits = all.map((t, i) => (test(t) ? i : -1)).filter((i) => i >= 0);
      if (hits.length === 1) return hits[0];
      if (hits.length > 1) return -1;
    }
    return -1;
  }

  const press = (n) => {
    ['mousedown', 'mouseup'].forEach((t) => n.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window })));
    n.click();
  };

  /** Leave the box as it was before: emptied, its list closed (Escape, then a press outside it, as a person does), so a
   * box jobwatch didn't fill is never left with what it typed or a list hanging open. */
  async function close(el) {
    setValue(el, '');
    ['keydown', 'keyup'].forEach((t) => keyEvent(el, t, 'Escape', 'Escape', 27));
    if (!(await waitFor(() => !options().length, 300))) {
      el.blur();
      const at = { bubbles: true, cancelable: true, button: 0, view: window, clientX: 1, clientY: 1 };
      ['mousedown', 'mouseup', 'click'].forEach((t) => document.body.dispatchEvent(new MouseEvent(t, at)));
      await waitFor(() => !options().length, 700);
    }
    el.blur();
  }

  /** Pick `want` in the search box `el`: { ok, picked } or { ok: false, error }. */
  async function search(el, want) {
    const box = el.closest('[data-automation-id="multiSelectContainer"]') || el.parentElement;
    const before = new Set(options());
    let rows = [];
    // first the first three letters (a long list shows its best matches), then the whole name when that was not enough
    for (const text of [want.slice(0, FIRST), want]) {
      type(el, text);
      enter(el);
      await waitFor(() => options().some((n) => !before.has(n)), 5000);
      await wait(150); // the rest of the list is drawn with the first row
      rows = options();
      if (choose(rows.map((n) => n.textContent), want) >= 0 || want.length <= FIRST) break;
      rows.forEach((n) => before.add(n));
    }
    const i = choose(rows.map((n) => n.textContent), want);
    if (i < 0) {
      await close(el);
      return { ok: false, error: rows.length ? `No single entry in the list is "${want}": pick it yourself` : `The page listed nothing for "${want}": pick it yourself` };
    }
    const picked = String(rows[i].textContent || '').replace(/\s+/g, ' ').trim();
    press(rows[i].matches(LEAF) ? rows[i] : rows[i].querySelector(LEAF) || rows[i]); // the entry's own box, as a person's click lands on it
    if (!(await waitFor(() => [...box.querySelectorAll(PILL)].some((p) => norm(p.textContent).includes(norm(picked))) || norm(el.value) === norm(picked), 1500))) {
      return { ok: false, error: `The page didn't take "${picked}": pick it yourself` };
    }
    return { ok: true, picked };
  }

  return { search, choose };
})();
