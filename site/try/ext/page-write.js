/* Copied from chrome-extension/page-write.js by scripts/try_demo.py build: don't edit here. */
/** page.js's part: putting values in fields (typing, choices, dates, combo boxes, files). */
(function () {
  'use strict';
  const P = globalThis.JWPageParts;
  if (!P) return; // a live copy of page.js is already on this page (page-see.js)
  const JW = globalThis.JW;
  const { clean, textOf, wait, waitFor, visible, deepAll } = P; // page-see.js
  const { onScreen, comboStandIn } = P; // page-labels.js
  const { WD_DATE_INPUT, comboControl, comboValue, windowed, walkList, comboListbox, comboOptions, openCombo, closeCombo } = P; // page-combo.js

  // --- filling -------------------------------------------------------------------------------

  function setNative(el, value) {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype
      : el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
  }

  function settle(el) {
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.blur();
    el.dispatchEvent(new Event('blur'));
    el.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
  }

  function typeInto(el, value) {
    el.focus();
    setNative(el, value);
    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: value }));
  }

  /** Type `text` into a box key by key, the way a person does: a date box that builds its own value from key presses
   * (Workday's, which takes the press and refuses a pasted value) gets each digit, and a plain box gets them as input. */
  function typeKeys(el, text) {
    el.focus();
    if (typeof el.select === 'function') el.select();
    setNative(el, '');
    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'deleteContentBackward' }));
    for (const ch of String(text)) {
      // keyCode and which too: a page's key handler may read the old fields, not `key`
      const init = { key: ch, code: /\d/.test(ch) ? `Digit${ch}` : '', keyCode: ch.charCodeAt(0), which: ch.charCodeAt(0), charCode: ch.charCodeAt(0), bubbles: true, cancelable: true };
      const down = el.dispatchEvent(new KeyboardEvent('keydown', init));
      el.dispatchEvent(new KeyboardEvent('keypress', init));
      if (down) { // the page didn't take the key itself
        setNative(el, el.value + ch);
        el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: ch }));
      }
      el.dispatchEvent(new KeyboardEvent('keyup', init));
    }
    if (el.value !== String(text) && !el.getAttribute('aria-valuenow')) setNative(el, String(text));
  }

  // Workday's boxes are typed as a keyboard does and read back from the page (fill-check.js); the second try, when the
  // page didn't keep the first, is the way they were filled before
  const fillWorkdayDate = (reg, want) => globalThis.JWType.date(reg.els, want, () => reg.els.forEach((el, i) => typeKeys(el, want[i])));
  function fillMonthBox(el, text) {
    const d = JW.parseDate(text);
    const want = d && d.month && d.year ? `${String(d.month).padStart(2, '0')}/${d.year}` : '';
    if (!want) return { ok: false, error: 'Not a month and year: use MM/YYYY' };
    return globalThis.JWType.monthBox(el, want, () => { typeKeys(el, want); settle(el); });
  }
  const fillWorkdayText = (el, text) => globalThis.JWType.text(el, text, () => { typeInto(el, text); settle(el); });

  /** A split date's boxes, each given its part of `value` ("04/2023"): { ok, picked } or { ok: false, error }. */
  async function fillDate(reg, value) {
    // a bare year (an education's From / To) fits a box that asks only for the year
    const d = JW.parseDate(value) || (/^(19|20)\d\d$/.test(String(value).trim()) ? { year: String(value).trim(), month: '', day: '' } : null);
    if (!d) return { ok: false, error: 'Not a date: use MM/YYYY' };
    const want = reg.parts.map((p) => d[p]);
    if (want.some((w) => !w)) return { ok: false, error: `Needs the ${reg.parts.filter((p, i) => !want[i]).join(' and ')} too` };
    if (reg.els.every((el) => el.matches(WD_DATE_INPUT))) return fillWorkdayDate(reg, want);
    reg.els.forEach((el, i) => {
      if (el.tagName === 'SELECT') {
        const opts = [...el.options].map((o) => clean(o.textContent));
        let j = opts.findIndex((o, k) => Number(el.options[k].value) === Number(want[i]) || Number(o) === Number(want[i]));
        if (j < 0 && reg.parts[i] === 'month') j = opts.findIndex((o) => o.slice(0, 3).toLowerCase() === ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'][Number(want[i]) - 1]);
        if (j >= 0) { setNative(el, el.options[j].value); el.dispatchEvent(new Event('input', { bubbles: true })); settle(el); }
        return;
      }
      typeKeys(el, want[i]);
      settle(el);
    });
    await wait(60);
    // what each box shows now: its value, or (Workday) the text of the display box drawn over it
    const display = (el) => { const d = el.parentElement && el.parentElement.querySelector('[data-automation-id$="-display"]'); return d ? textOf(d) : ''; };
    const shown = reg.els.map((el) => (el.tagName === 'SELECT' ? el.value : el.getAttribute('aria-valuetext') || el.value || el.getAttribute('aria-valuenow') || display(el)));
    // a box showing a number shows the one typed; a month list may show its name
    const missed = reg.parts.filter((p, i) => (reg.els[i].tagName !== 'SELECT' && /\d/.test(shown[i]) ?!globalThis.JWType.sameNumber(shown[i], want[i]) : !/[a-z]{3}/i.test(shown[i])));
    if (missed.length) return { ok: false, error: `The page didn't take the ${missed.join(' and ')}` };
    const err = globalThis.JWType.fieldError(reg.els[0]);
    if (err) return { ok: false, error: `The page says "${err}": type the date yourself` };
    return { ok: true, picked: want.join('/') };
  }

  /** A button written type="submit". A button with no type is one too by default, but Ashby's Yes and No are that and
   * only choose, so only the written word counts. */
  const submitsByName = (el) => el.tagName === 'BUTTON' && el.getAttribute('type') === 'submit';

  const press = (el) => {
    if (submitsByName(el)) throw new Error('refusing to click a submit button');
    ['mousedown', 'mouseup'].forEach((t) => el.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window })));
    el.click();
  };

  /** Whether a box still holds a value a moment after Fill left it. */
  async function stays(el) {
    await wait(150);
    return !!String(el.value || '').trim();
  }

  /** The list of places a typed-in box offers (Lever's "Current location"): the box is only filled once one of them is
   * picked, and the page empties it on leaving otherwise. null for an ordinary box. */
  function suggestBox(el) {
    const field = el.parentElement;
    return (field && field.querySelector(':scope > [class*="dropdown-container" i] [class*="dropdown-results" i]')) || null;
  }

  /** Type into a box that offers places, wait for its list and pick the entry that matches (else the first, the
   * site's best guess for what was typed), then check it held. */
  async function fillSuggested(el, value) {
    const list = suggestBox(el);
    const shown = () => [...list.children].filter(visible);
    typeKeys(el, value);
    if (!(await waitFor(() => shown().length, 4000))) {
      settle(el); // left as the page leaves an unpicked place (Lever empties it), never looking filled
      await stays(el);
      return { ok: false, error: 'The page offered no place for it: type and pick it yourself' };
    }
    const opts = shown();
    let i = JW.optionIndex(value, opts.map(textOf));
    if (i < 0) i = Math.max(0, JW.placeIndex(value, opts.map(textOf)));
    const picked = textOf(opts[i]);
    press(opts[i]);
    await wait(100);
    settle(el);
    if (!(await stays(el))) return { ok: false, error: 'The page emptied it again: type and pick it yourself' };
    return { ok: true, picked };
  }

  /** Whether a dropdown now shows `picked`: in its own box (up to the level that holds another field), or, unless it
   * was typed there to search, as the box's value. A row never says filled while the dropdown still shows nothing. */
  function showsChoice(el, picked, typed, was) {
    const want = JW.normalize(picked);
    if (!want) return true;
    // a dropdown that shows a short form of its choice (Greenhouse's phone country: "United States +1" shows "+1")
    const now = JW.normalize(comboValue(el));
    if (now && now !== JW.normalize(was) && !/^select/.test(now) && ` ${want} `.includes(` ${now} `)) return true;
    // the box's own value counts unless it is only what was typed into it to search
    if (JW.normalize(el.value || '').includes(want) && JW.normalize(el.value) !== JW.normalize(typed || '')) return true;
    for (let box = el.parentElement, i = 0; box && box !== document.body && i < 5; i++, box = box.parentElement) {
      if ([...box.querySelectorAll('input, select, textarea, [role="combobox"]')].some((n) => n !== el && n.type !== 'hidden' && !comboStandIn(n) && onScreen(n))) break;
      const menu = comboListbox(el);
      const text = menu && box.contains(menu) ? '' : box.innerText;
      if (JW.normalize(text).includes(want) || [...box.querySelectorAll('input')].some((n) => n !== el && JW.normalize(n.value).includes(want))) return true;
    }
    return false;
  }

  async function fillCombo(el, value) {
    const was = comboValue(el);
    await openCombo(el);
    let opts = comboOptions(el);
    let i = JW.degreeOption(value, opts.map(textOf)); // a Degree list: the one entry at that level
    if (i < 0) i = JW.optionIndex(value, opts.map(textOf));
    let typed = ''; // what was typed into the box to search its list
    const long = windowed(el);
    if (long) { // scroll to the row: it is only on the page while in view
      await walkList(el, (shown) => {
        opts = shown;
        i = JW.optionIndex(value, shown.map(textOf));
        return i >= 0;
      });
    }
    if (i < 0 && !long && el.tagName === 'INPUT') {
      typed = value;
      await typeAndWait(el, value, 700);
      opts = comboOptions(el);
      i = JW.optionIndex(value, opts.map(textOf));
      if (i < 0) i = JW.placeIndex(value, opts.map(textOf));
    }
    if (i < 0) {
      await closeCombo(el);
      return { ok: false, error: 'No matching option' };
    }
    const picked = textOf(opts[i]);
    press(opts[i]);
    await wait(60);
    if (comboOptions(el).length) await closeCombo(el);
    if (!(await waitFor(() => showsChoice(el, picked, typed, was), 400))) {
      return { ok: false, error: `The page didn't take "${picked}": pick it yourself` };
    }
    return { ok: true, picked };
  }

  const listText = (el) => comboOptions(el).map(textOf).join('\n');
  /** Whether a dropdown's menu says its search found nothing ("No options"), with no option in it. */
  const foundNone = (el) => {
    const around = comboControl(el).parentElement;
    const notice = around && around.querySelector('[class*="notice" i], [class*="no-options" i], [class*="menu" i]');
    return !comboOptions(el).length && !!notice && /^\s*no\b/i.test(notice.textContent || '');
  };
  const loading = (el) => {
    const around = comboControl(el).parentElement;
    return !!(around && around.querySelector('[class*="loading" i]'));
  };

  /** Type `text` into a dropdown's box and wait (up to `ms`) for the list to be the one for that search: changed from
   * the list shown before typing and done loading. A list opened before typing (the first page of a long one) is still
   * on screen while the site searches: read at once, it was taken for the search's answer. */
  async function typeAndWait(el, text, ms) {
    const before = listText(el);
    typeInto(el, text);
    await waitFor(() => !loading(el) && ((listText(el) && listText(el) !== before) || foundNone(el)), ms);
    await wait(80); // the rest of the rows are drawn with the first
  }

  /**
   * A School or Field of Study dropdown, whose list is a search (Greenhouse's School shows the first 100 schools from A
   * when opened, any other only for words typed): the entry that is `value` (JW.listedIndex: exactly, else the only one
   * starting with it or holding its words), from the list as opened, else from a search for the whole name, then for
   * its own longest words (a list that words the school its own way). With none, the box is emptied again and the
   * entries the searches listed go back as `choices` for a model to judge (pick.js); `exact` (that pick) searches for
   * the entry's own words only.
   */
  async function searchCombo(el, value, exact) {
    if (el.tagName !== 'INPUT') return fillCombo(el, value);
    const was = comboValue(el);
    await openCombo(el);
    const seen = new Map();
    let opts = comboOptions(el);
    let i = JW.listedIndex(opts.map(textOf), value);
    let typed = '';
    const W = globalThis.JWWorkday;
    const tries = exact ? [value] : [...new Set([value, ...(W ? W.keyWords(value) : [])])];
    for (const text of tries) {
      if (i >= 0) break;
      typed = text;
      await typeAndWait(el, text, 5000);
      opts = comboOptions(el);
      opts.forEach((o) => seen.size < 60 && textOf(o) && seen.set(JW.normalize(textOf(o)), textOf(o)));
      i = JW.listedIndex(opts.map(textOf), value);
    }
    if (i < 0) {
      if (typed) typeInto(el, '');
      await closeCombo(el);
      const choices = [...seen.values()];
      return { ok: false, choices, error: choices.length ? `No entry in the page's list is plainly "${value}": pick it yourself` : `The page's list has nothing for "${value}": pick it yourself` };
    }
    const picked = textOf(opts[i]);
    press(opts[i]);
    await wait(60);
    if (comboOptions(el).length) await closeCombo(el);
    if (!(await waitFor(() => showsChoice(el, picked, typed, was), 600))) return { ok: false, error: `The page didn't take "${picked}": pick it yourself` };
    return { ok: true, picked };
  }

  // The rows a page lists its uploaded files in (Workday's file-upload-item, "Successfully Uploaded!" and delete control;
  // others' chips): there the file is on the page though no input holds it.
  const UPLOAD_ROWS = '[data-automation-id^="file-upload-item"], [data-automation-id="file-upload-successful"], [class*="uploaded" i], [class*="file-chip" i], [class*="filename" i], [class*="file-name" i]';
  const sentNow = new Map(); // "name|size" -> when attached by this script: its row may not be drawn yet
  const certFiles = new Set(); // "name|size" of certificate files attached: never kept as the resume sent
  const mainFiles = new Set(); // "name|size" of the resume Fill attached: the resume, whatever else the box holds

  function leafTexts(row) {
    const out = [];
    const walk = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) if (clean(n.textContent)) out.push(clean(n.textContent));
    return out;
  }

  /** The files listed as uploaded in the box around an upload input: [{ name, size }]. The climb stops at a box holding
   * another upload, so one upload's rows are never taken for another's. */
  function listedFiles(el) {
    for (let box = el.parentElement, i = 0; box && box !== document.body && i < 6; box = box.parentElement, i++) {
      if ([...box.querySelectorAll('input[type="file"]')].some((n) => n !== el)) break;
      const found = JW.uploadedFiles([...box.querySelectorAll(UPLOAD_ROWS)].map(leafTexts));
      if (found.length) return found;
    }
    return [];
  }

  // What an upload box holds now. Its input alone can't say: a page's own remove button can take the file off the box
  // and leave it in the input, and a box jobwatch emptied can go on showing the old name.
  const shownName = new WeakMap(); // upload input -> the file name its box was seen showing
  const cleared = new WeakSet(); // inputs jobwatch took the file out of
  const OWN_CONTROL = '[aria-label*="remove" i], [aria-label*="delete" i], [title*="remove" i], [title*="delete" i]';
  const OTHER_FILE = /\S\.(pdf|docx?|rtf|odt)\b/i;

  /** The box around an upload input: the widest of its near ancestors that holds no other upload. */
  function boxOf(el) {
    let out = el.parentElement;
    for (let box = out, i = 0; box && box !== document.body && i < 4; box = box.parentElement, i++) {
      if ([...box.querySelectorAll('input[type="file"]')].some((n) => n !== el)) break;
      out = box;
    }
    return out;
  }

  /** Remember the name the box shows for the file it holds (`had`: the one it held, for a box that empties its input). */
  function noteBox(el, had) {
    const name = (el.files && el.files[0] && el.files[0].name) || had;
    const box = boxOf(el);
    if (name && box && box.innerText.includes(name)) shownName.set(el, name);
  }

  /** Whether the box showed a file's name and has since lost it, showing no other file and nothing to remove one with. */
  function boxEmptied(el) {
    const was = shownName.get(el);
    const box = boxOf(el);
    if (!was || !box || el.multiple || (el.files && el.files[0] && el.files[0].name !== was)) return false;
    const text = box.innerText;
    if (text.includes(was) || /uploading/i.test(text) || OTHER_FILE.test(text)) return false;
    return ![...box.querySelectorAll(`${OWN_CONTROL}, button`)].some((b) => visible(b) && (b.matches(OWN_CONTROL) || /^(remove|delete|replace)\b/i.test(clean(b.textContent))));
  }

  /** A box jobwatch emptied, still empty: whatever names it goes on showing are not files it holds. A list of uploads
   * (Workday's, or a box for several) is the page's own record, and stays believed. */
  const staleRows = (el) => cleared.has(el) && !(el.files && el.files.length) && !el.multiple && !el.matches('[data-automation-id^="file-upload"]');

  /** Take the file out of an upload input, and forget having put it there. */
  function clearBox(el) {
    el.value = '';
    el.files = new DataTransfer().files;
    cleared.add(el);
    shownName.delete(el);
    sentNow.clear();
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }

  /** The input a page put in place of one it redrew (the same id or name), with what was known of the old one; else
   * the input as it was. */
  function redrawn(el) {
    if (el.isConnected) return el;
    const next = deepAll('input[type="file"]').find((n) => (el.id && n.id === el.id) || (el.name && n.name === el.name));
    if (!next) return el;
    if (shownName.has(el)) shownName.set(next, shownName.get(el));
    return next;
  }

  /** The name the page already shows for this file (or one this script attached a moment ago), else ''. */
  function alreadyThere(el, file) {
    if (staleRows(el) || boxEmptied(el)) return '';
    const at = sentNow.get(`${file.name}|${file.size}`);
    if (at && Date.now() - at < 8000) return file.name; // attached just now, its row not yet drawn
    if (el.multiple && [...el.files].some((f) => f.name === file.name && f.size === file.size)) return file.name;
    return JW.uploadedAlready(listedFiles(el), file.name, file.size);
  }

  async function attachFile(el, file) {
    sentNow.set(`${file.name}|${file.size}`, Date.now());
    const dt = new DataTransfer();
    // a box for several files that keeps them in the input (no list of its own, no name shown): they stay, the new one
    // goes beside them, so a certificate never takes the resume's place
    for (const f of el.multiple ? el.files : []) {
      if (f.name !== file.name && !JW.uploadedAlready(listedFiles(el), f.name, f.size) && !document.body.innerText.includes(f.name)) dt.items.add(f);
    }
    dt.items.add(file);
    el.files = dt.files;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    const zone = el.closest('[class*="drop" i], [data-dropzone]') || (el.parentElement && el.parentElement.closest('[class*="drop" i]'));
    // a page that lists its uploads (Workday) takes the file from the input at once: a drop as well would add a second row
    const listsRows = el.matches('[data-automation-id^="file-upload"]') && (await waitFor(() => JW.uploadedAlready(listedFiles(el), file.name, file.size), 2000));
    if (zone && !listsRows) {
      const d = new DataTransfer();
      d.items.add(file);
      for (const t of ['dragenter', 'dragover', 'drop']) zone.dispatchEvent(new DragEvent(t, { bubbles: true, cancelable: true, dataTransfer: d }));
    }
  }

  Object.assign(P, { setNative, settle, typeInto, fillWorkdayText, fillMonthBox, fillDate, submitsByName, press, stays,
    suggestBox, fillSuggested, fillCombo, searchCombo, certFiles, mainFiles, listedFiles, alreadyThere, attachFile,
    noteBox, boxEmptied, staleRows, clearBox, redrawn });
})();
