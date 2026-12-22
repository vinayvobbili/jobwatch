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
  const PAREN = /\s*\(([A-Za-z0-9&+-]{2,12})\)\s*$/; // a name's own abbreviation at its end: "... Associate (GCA)"
  const abbrOf = (want) => (String(want).match(PAREN) || [])[1] || '';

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
    // the same name as the list may write it: without its own abbreviation ("Globex Cloud Associate"), or the
    // abbreviation alone ("GCA") of "Globex Cloud Associate (GCA)"
    const short = [norm(String(want).replace(PAREN, '')), norm(abbrOf(want))].filter((s) => s && s !== w);
    for (const test of [(t) => t === w, (t) => t.startsWith(`${w} `), (t) => short.includes(t)]) {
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

  /** Close the open list (Escape), the box keeping its text. */
  async function shut(el) {
    ['keydown', 'keyup'].forEach((t) => keyEvent(el, t, 'Escape', 'Escape', 27));
    await waitFor(() => !options().length, 600);
  }

  /** Take out a chosen entry that appeared in `box` during a search jobwatch then gave up on (the page's own pick of
   * its highlighted entry), with the pill's own remove button. "" when none is left, else the text of one that is. */
  async function unpick(box, before) {
    for (const pill of [...box.querySelectorAll(PILL)].filter((p) => !before.has(p))) {
      const x = pill.querySelector('[data-automation-id="DELETE_charm"], [aria-label*="delete" i], [aria-label*="remove" i]');
      if (x) press(x);
    }
    await waitFor(() => ![...box.querySelectorAll(PILL)].some((p) => !before.has(p) && p.isConnected), 800);
    const left = [...box.querySelectorAll(PILL)].find((p) => !before.has(p) && p.isConnected);
    return left ? textOf(left) : '';
  }

  /** The words a list may know the name by, after its whole self: its longest words first ("Springfield" of "Globex
   * University of Springfield"), never a word every school or certification shares. */
  const COMMON = /^(university|universit\w*|college|institute|school|of|the|and|for|technology|technological|science|sciences|state|national|certified|certification|certificate|professional|associate|international|engineering|bachelor|master|degree|in|at)$/i;
  const keyWords = (want) => [...new Set(String(want).split(/[^A-Za-z0-9&]+/).filter((w) => w.length >= 4 && !COMMON.test(w)))]
    .sort((a, b) => b.length - a.length).slice(0, 2);
  const MAX_CHOICES = 60;
  const textOf = (n) => String(n.textContent || '').replace(/\s+/g, ' ').trim();

  /**
   * Pick `want` in the search box `el`: { ok, picked } or { ok: false, error, choices }. First the first three letters
   * (a long list shows its best matches), then the whole name, then its own words (a list that names a school or a
   * certification its own way: "listed nothing" for the whole name was seen live on a School and a
   * Certification box). With no entry that is the name, `choices` holds every entry these searches listed, for the
   * model to judge (pick.js); the box is left empty meanwhile. `exact` (the model's pick) searches that entry's words
   * only.
   */
  async function search(el, want, exact = false) {
    const box = el.closest('[data-automation-id="multiSelectContainer"]') || el.parentElement;
    const before = new Set(options());
    const pillsBefore = new Set(box.querySelectorAll(PILL));
    const seen = new Map(); // every entry listed, by its words
    let rows = [];
    // a person's searches: the first letters, the whole name, its abbreviation ("GCA"), then its own words
    const tries = exact ? [want] : [...new Set([want.slice(0, FIRST), want, abbrOf(want), ...keyWords(want)].filter(Boolean))];
    for (const [k, text] of tries.entries()) {
      // the last search's list closed first: Enter in an open list picks its highlighted entry instead of searching
      // (seen live: a certification the list lacks went in as the list's highlighted one)
      if (k) await shut(el);
      type(el, text);
      enter(el);
      const added = () => [...box.querySelectorAll(PILL)].find((p) => !pillsBefore.has(p) && p.isConnected);
      await waitFor(() => options().some((n) => !before.has(n)) || added(), 5000);
      // a search only one entry answers is picked by the page itself, no list shown (seen live: a whole school or field
      // of study name): that pill is the answer when it is the name, else it comes out again
      const own = added();
      if (own) {
        const t = textOf(own);
        if (choose([t], want) >= 0) return { ok: true, picked: t };
        if (t && seen.size < MAX_CHOICES) seen.set(norm(t), t);
        await unpick(box, pillsBefore);
        continue;
      }
      await wait(150); // the rest of the list is drawn with the first row
      rows = options();
      rows.forEach((n) => seen.size < MAX_CHOICES && textOf(n) && seen.set(norm(textOf(n)), textOf(n)));
      if (choose(rows.map((n) => n.textContent), want) >= 0 || want.length <= FIRST) break;
      rows.forEach((n) => before.add(n));
    }
    const i = choose(rows.map((n) => n.textContent), want);
    if (i < 0) {
      await close(el);
      const stray = await unpick(box, pillsBefore);
      const choices = [...seen.values()].filter((t) => !/^no (items|results)/i.test(t));
      const error = choices.length ? `No entry in the page's list is plainly "${want}": pick it yourself` : `The page listed nothing for "${want}": pick it yourself`;
      return { ok: false, choices, tried: tries, error: stray ? `${error} (the page put in "${stray}" by itself, which jobwatch could not take out: remove it)` : error };
    }
    const picked = String(rows[i].textContent || '').replace(/\s+/g, ' ').trim();
    press(rows[i].matches(LEAF) ? rows[i] : rows[i].querySelector(LEAF) || rows[i]); // the entry's own box, as a person's click lands on it
    if (!(await waitFor(() => [...box.querySelectorAll(PILL)].some((p) => norm(p.textContent).includes(norm(picked))) || norm(el.value) === norm(picked), 1500))) {
      return { ok: false, error: `The page didn't take "${picked}": pick it yourself` };
    }
    return { ok: true, picked };
  }

  /** A box that takes many entries (Workday's Skills: formField-skills): each of `want`'s comma, semicolon or line
   * separated items searched and picked in turn, as a person adds them one by one. { ok, picked } when any went in,
   * the ones the list lacks said in `missed`; { ok: false, error } when none did. */
  async function searchMany(el, want) {
    const items = [...new Set(String(want).split(/[,;\n]+/).map((s) => s.trim()).filter(Boolean))].slice(0, 30);
    const picked = [];
    const missed = [];
    for (const item of items) {
      const got = await search(el, item, true);
      (got.ok ? picked : missed).push(got.ok ? got.picked : item);
    }
    if (!picked.length) return { ok: false, error: `The page's list has none of these: ${missed.join(', ')}: pick them yourself` };
    return { ok: true, picked: picked.join(', '), ...(missed.length ? { missed, note: `Not in the page's list: ${missed.join(', ')}` } : {}) };
  }

  /** Whether `el` is a search box that takes many entries: Workday names the field formField-skills. */
  const takesMany = (el) => !!el.closest('[data-automation-id="formField-skills"]');

  return { search, searchMany, takesMany, choose, keyWords };
})();
