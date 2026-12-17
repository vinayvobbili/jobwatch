/* Copied from chrome-extension/fill-check.js by scripts/try_demo.py build: don't edit here. */
/**
 * Typing the way a keyboard does, and reading back what the page kept. Injected beside page.js (background.js
 * PAGE_SCRIPTS), which uses it for Workday's boxes: there a value set from script can show in the box while the page's
 * own state never takes it (a Role Description that reaches Review as "No Response", a date that shows 06/2014 under
 * "Error: Invalid Date: 06/"). So a box is filled only when the page's own signs agree: what it draws (a date's display
 * text, aria-valuetext), and no error or aria-invalid on the field after it is left.
 */
globalThis.JWType = (() => {
  const FIELD = '[data-automation-id^="formField"]';
  const ERRORS = '[data-automation-id="errorMessage"], [data-automation-id="inputAlert"], [role="alert"], [id^="error-"], [class*="error-message" i]';

  const shown = (n) => n.isConnected && n.getClientRects().length > 0 && getComputedStyle(n).visibility !== 'hidden';
  const text = (n) => String((n && (n.innerText || n.textContent)) || '').replace(/\s+/g, ' ').trim();

  function setNative(el, value) {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
  }

  /** The box a field's question, its error and its parts sit in: Workday's formField wrapper, else a fieldset, else the
   * parent. */
  const fieldOf = (el) => el.closest(FIELD) || el.closest('fieldset') || el.parentElement || el;

  /** What the page says is wrong with the field `el` is in, or '': its error text ("Error: Invalid Date: 06/"), or that
   * it marks a box invalid. Read after the field was left, when the page checks it. */
  function fieldError(el) {
    const box = fieldOf(el);
    for (const n of box.querySelectorAll(ERRORS)) if (shown(n) && text(n)) return text(n);
    const line = (box.innerText || '').split('\n').map((s) => s.trim()).find((s) => /^error\b|\binvalid date\b/i.test(s));
    if (line) return line;
    if ([box, ...box.querySelectorAll('[aria-invalid="true"]')].some((n) => n.getAttribute && n.getAttribute('aria-invalid') === 'true')) return 'The page marks it as not valid';
    return '';
  }

  /** Put `value` in a text box through the browser's own editing (what a paste or a keyboard does: beforeinput and
   * input, as trusted events), replacing what it holds. True when the box holds it after. */
  function insertText(el, value) {
    el.focus();
    if (typeof el.select === 'function') el.select();
    let done = false;
    try {
      done = value ? document.execCommand('insertText', false, value) : document.execCommand('delete', false);
    } catch {
      done = false;
    }
    return done && el.value === value;
  }

  const keyInit = (ch) => ({ key: ch, code: /\d/.test(ch) ? `Digit${ch}` : '', keyCode: ch.charCodeAt(0), which: ch.charCodeAt(0), charCode: ch.charCodeAt(0), bubbles: true, cancelable: true });

  /** One key, as a keyboard sends it to whatever has the focus now (a date that moves on from month to year by itself
   * gets the next digit in the year): keydown, keypress, then the character goes in unless the page took the key
   * itself, then keyup. `inside` limits where the focus may be; outside it, `fallback` gets the key. */
  function key(ch, fallback, inside) {
    const now = document.activeElement;
    const el = now && now !== document.body && (!inside || inside.contains(now)) && /^(INPUT|TEXTAREA)$/.test(now.tagName) ? now : fallback;
    if (el !== document.activeElement) el.focus();
    const init = keyInit(ch);
    const down = el.dispatchEvent(new KeyboardEvent('keydown', init));
    const press = down && el.dispatchEvent(new KeyboardEvent('keypress', init));
    if (down && press) {
      let put = false;
      try {
        put = document.execCommand('insertText', false, ch);
      } catch {
        put = false;
      }
      if (!put) {
        setNative(el, el.value + ch);
        el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: ch }));
      }
    }
    el.dispatchEvent(new KeyboardEvent('keyup', init));
    return el;
  }

  /** Type `chars` a key at a time from `first`, the focus moving as the page moves it. */
  function typeKeys(first, chars, inside) {
    first.focus();
    let at = first;
    for (const ch of String(chars)) at = key(ch, at, inside);
    return at;
  }

  /** Leave the field the way a person does (Tab away): the page checks it now. */
  function leave(el) {
    const now = document.activeElement && document.activeElement !== document.body ? document.activeElement : el;
    now.dispatchEvent(new Event('change', { bubbles: true }));
    now.blur();
    now.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
  }

  /** What a date part's box shows now: Workday draws the number in a display box over a see-through input, and says it
   * in aria-valuetext; both come from the page's own state, unlike the input's value, which a script can set. */
  function dateShown(el) {
    const display = el.parentElement && el.parentElement.querySelector('[data-automation-id$="-display"]');
    const said = el.getAttribute('aria-valuetext');
    if (display && text(display)) return text(display);
    if (said) return said;
    return el.getAttribute('aria-valuenow') || el.value || '';
  }

  /** Whether a date part shows `want` (as a number: "4" is "04"). */
  const sameNumber = (got, want) => /\d/.test(got) && Number(String(got).replace(/\D/g, '')) === Number(want);

  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const refused = (err, what) => ({ ok: false, error: `The page says "${err}": type ${what} yourself` });

  /** Workday's date: month and year boxes in one wrapper that build the date from key presses and move on from the month
   * to the year by themselves. Typed as a keyboard does (one focus, every digit to whatever has the focus, the field
   * left once at the end), then read from what the page draws and whether it says the date is invalid; when it didn't
   * take, `again()` once (the boxes one by one). { ok, picked } or { ok: false, error }. */
  async function date(els, want, again) {
    const wrap = els[0].closest('[data-automation-id="dateInputWrapper"]') || fieldOf(els[0]);
    const check = async () => {
      leave(els[els.length - 1]);
      await wait(250); // the page checks the date once it is left
      return { err: fieldError(els[0]), off: els.filter((el, i) => !sameNumber(dateShown(el), want[i])) };
    };
    for (const [i, el] of els.entries()) {
      if (document.activeElement !== el) { // the month moves the focus on to the year by itself; if it didn't, a person clicks there
        el.focus();
        if (typeof el.select === 'function') el.select();
      }
      typeKeys(el, want[i], wrap);
    }
    let got = await check();
    if (got.err || got.off.length) {
      again();
      got = await check();
    }
    if (got.err) return refused(got.err, 'the date');
    if (got.off.length) return { ok: false, error: `The page didn't keep the date (it shows ${els.map(dateShown).join('/') || 'nothing'}): type it yourself` };
    return { ok: true, picked: want.join('/') };
  }

  /** One MM/YYYY box that builds its value from key presses (the page puts in its own slash): the digits typed as a
   * keyboard does, then read back, and the page's error after leaving it; `again()` once when it didn't take.
   * `want` is "06/2014". { ok, picked } or { ok: false, error }. */
  async function monthBox(el, want, again) {
    const digits = want.replace(/\D/g, '');
    const check = async () => {
      leave(el);
      await wait(250);
      return { err: fieldError(el), same: el.value.replace(/\D/g, '') === digits };
    };
    insertText(el, ''); // empty first, as select-all and Delete do
    typeKeys(el, digits, fieldOf(el));
    let got = await check();
    if (got.err || !got.same) {
      again();
      got = await check();
    }
    // the box can show the whole date while the page kept only "06/": its error says so, the value doesn't
    if (got.err) return refused(got.err, 'the date');
    if (!got.same) return { ok: false, error: el.value ? `The page kept "${el.value}", not ${want}: type it yourself` : 'The page emptied it again: type it yourself' };
    return { ok: true, picked: want };
  }

  /** A Workday text box or Role Description: through the browser's own editing (a value set from script can show in the
   * box and never reach the page's state), read back after leaving it, with the page's error; `again()` once when it
   * didn't hold. { ok } or { ok: false, error }. */
  async function textBox(el, value, again) {
    const same = () => el.value.replace(/\r\n/g, '\n').trim() === value.replace(/\r\n/g, '\n').trim();
    insertText(el, value);
    leave(el);
    await wait(150);
    if (!same()) {
      again();
      await wait(150);
    }
    const err = fieldError(el);
    if (err) return refused(err, 'it');
    if (!same()) return { ok: false, error: el.value ? 'The page changed what went in: type it yourself' : 'The page emptied it again: type it yourself' };
    return { ok: true };
  }

  return { fieldError, insertText, typeKeys, leave, dateShown, sameNumber, fieldOf, date, monthBox, text: textBox };
})();
