/* Copied from chrome-extension/page-combo.js by scripts/try_demo.py build: don't edit here. */
/** page.js's part: the fields a scan reads, their help text, and the lists of combo boxes and menus. */
(function () {
  'use strict';
  const P = globalThis.JWPageParts;
  if (!P) return; // a live copy of page.js is already on this page (page-see.js)
  const JW = globalThis.JW;
  const { textOf, wait, waitFor, visible } = P; // page-see.js
  const { onScreen, comboStandIn, questionOf, groupQuestion, sectionsOf, hintOf } = P; // page-labels.js

  const FIELDS = 'input:not([type=hidden]), textarea, select, [role=combobox], [role=radio], [role=checkbox]';
  const WD_DROPDOWN = '[data-automation-id^="formField"] button[aria-haspopup="listbox"]';
  const WD_DATE_INPUT = 'input[data-automation-id^="dateSection"]';

  /** A question's help text ("Please write this in your own words"): what its aria-describedby names, and the text of
   * the widest box around it that holds no other field. Read only to see what the question asks of the person. */
  function helpOf(els) {
    const out = [];
    for (const id of (els[0].getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean)) {
      const d = document.getElementById(id);
      if (d) out.push(d.textContent);
    }
    let best = null;
    for (let box = els[0].parentElement, i = 0; box && box !== document.body && i < 5; box = box.parentElement, i++) {
      if ([...box.querySelectorAll(FIELDS)].some((c) => !els.includes(c))) break; // reached another field
      best = box;
    }
    if (best) out.push(best.innerText || best.textContent || '');
    return out.join(' ').replace(/\s+/g, ' ').trim().slice(0, 800);
  }

  function comboControl(el) {
    if (el.tagName === 'BUTTON') return el; // Workday's dropdown is the button itself
    return el.closest('[class*="control" i]') || el.closest('[class*="select" i]') || el.parentElement;
  }

  function comboValue(el) {
    // the chosen option's text, a few levels up: react-select draws it beside its input's own box, not inside it
    for (let box = el.parentElement, i = 0; box && i < 4; i++, box = box.parentElement) {
      if (i && [...box.querySelectorAll('input, select, textarea')].some((n) => n !== el && n.type !== 'hidden' && !comboStandIn(n) && onScreen(n))) break;
      const v = box.querySelector('[class*="single-value" i], [class*="singleValue" i], [class*="selected" i]');
      if (v && textOf(v)) return textOf(v);
    }
    return el.tagName === 'INPUT' ? el.value : textOf(el);
  }

  const MENUS = '[role="listbox"], [class*="menu" i]';
  // the dropdown menus on screen: a site's own navigation "menu" holds no options, so it isn't one, nor is the list a
  // search box shows its chosen entry in (a listbox always on the page): read as the nearest menu, a School's
  // chosen pill was the Degree dropdown's one "option" below it, and no degree was ever picked (seen live)
  const PICKED_LIST = '[data-automation-id="selectedItemList"]';
  const menusShown = () => [...document.querySelectorAll(MENUS)].filter((m) => visible(m) && !m.matches(PICKED_LIST) &&
    (m.getAttribute('role') === 'listbox' || m.querySelector('[role="option"], [class*="option" i]')));
  const opened = new WeakMap(); // combobox -> the menu that appeared when it was opened

  /** The id of the list a dropdown says is its own: on the box typed into, or (Paylocity) on the box around it. */
  function namedList(el) {
    const owner = el.hasAttribute('aria-controls') || el.hasAttribute('aria-owns') ? el : el.closest('[aria-haspopup="listbox"][aria-owns]');
    return owner ? owner.getAttribute('aria-controls') || owner.getAttribute('aria-owns') : '';
  }

  /** Paylocity's own list (role="list" of role="listitem" rows), which keeps only the rows in view on the page. */
  function windowed(el) {
    const box = comboListbox(el);
    return !!box && box.id === namedList(el) && !box.querySelector('[role="option"]') && !!box.querySelector('[role="listitem"]');
  }

  /** Scrolls such a list from its top, handing `visit` the rows in view until it returns true or the list ends. */
  async function walkList(el, visit) {
    const box = comboListbox(el);
    const scroller = [box, ...box.querySelectorAll('*')].find((n) => n.scrollHeight > n.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(n).overflowY));
    if (scroller) scroller.scrollTop = 0;
    for (let turn = 0; turn < 100; turn++) {
      await wait(40); // the page draws the next rows on its scroll event
      if (visit(comboOptions(el))) return;
      if (!scroller || scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 1) return;
      scroller.scrollTop += Math.max(1, Math.floor(scroller.clientHeight * 0.8));
    }
  }

  /** What every choice of an open dropdown says. */
  async function optionTexts(el) {
    if (!windowed(el)) return comboOptions(el).map(textOf);
    const texts = [];
    await walkList(el, (opts) => { texts.push(...opts.map(textOf)); });
    return texts;
  }

  /** A dropdown's own menu: the one it names (aria-controls), else the one that appeared when it was opened, else, for
   * one that says it is open, the menu nearest it. Never just the first menu on the page: a menu another dropdown left
   * open (Rippling's) would give this one its options. */
  function comboListbox(el) {
    const id = namedList(el);
    const box = id && document.getElementById(id);
    if (box && box.isConnected) return box;
    const mine = opened.get(el);
    if (mine && mine.isConnected && visible(mine)) return mine;
    const shown = menusShown().filter((m) => !m.parentElement || !m.parentElement.closest(MENUS));
    if (!shown.length) return null;
    if (el.getAttribute('aria-expanded') === 'false') return null;
    const depth = (m) => { // how deep the box holding both the menu and the dropdown sits: the nearest menu shares the deepest
      let a = m;
      while (a && !a.contains(el)) a = a.parentElement;
      let d = 0;
      for (; a; a = a.parentElement) d++;
      return d;
    };
    return shown.map((m) => [depth(m), m]).sort((a, b) => b[0] - a[0])[0][1];
  }

  function comboOptions(el) {
    const box = comboListbox(el);
    if (!box) return [];
    let o = [...box.querySelectorAll('[role="option"]')];
    if (!o.length && box.id === namedList(el)) o = [...box.querySelectorAll('[role="listitem"]')];
    return o.length ? o : [...box.querySelectorAll('[class*="option" i]')];
  }

  const key = (el, type, init) => el.dispatchEvent(new KeyboardEvent(type, { key: init, code: init, bubbles: true, cancelable: true }));

  async function openCombo(el) {
    if (el.getAttribute('aria-expanded') === 'true' && comboOptions(el).length) return;
    if (menusShown().length) await clickAway(); // a menu another dropdown left open would be read as this one's
    const before = new Set(menusShown());
    const note = () => { // the menu that appeared for this dropdown is its own
      const fresh = menusShown().filter((m) => !before.has(m) && (m.querySelector('[role="option"], [class*="option" i]')));
      if (fresh.length && !opened.has(el)) opened.set(el, fresh[fresh.length - 1]);
      return comboOptions(el).length;
    };
    opened.delete(el);
    const seen = new MutationObserver(note);
    seen.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class', 'aria-expanded'] });
    try {
      await openComboNow(el, note);
    } finally {
      seen.disconnect();
    }
  }

  async function openComboNow(el, note) {
    el.focus();
    const c = comboControl(el);
    const mouse = (t) => c.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, button: 0, view: window }));
    mouse('mousedown');
    if (!(await waitFor(note, 150))) {
      mouse('mouseup');
      mouse('click');
    }
    if (!(await waitFor(note, 150))) key(el, 'keydown', 'ArrowDown');
    await waitFor(note, 800);
  }

  /** A press on the page's empty margin, which closes a menu that ignores Escape (Rippling's), then a wait for it to go. */
  async function clickAway() {
    const at = { bubbles: true, cancelable: true, button: 0, view: window, clientX: 1, clientY: 1 };
    for (const t of ['mousedown', 'mouseup', 'click']) document.body.dispatchEvent(new MouseEvent(t, at));
    await waitFor(() => !menusShown().length, 300);
  }

  async function closeCombo(el) {
    key(el, 'keydown', 'Escape');
    el.blur();
    el.dispatchEvent(new Event('blur'));
    el.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
    const mine = opened.get(el);
    const named = document.getElementById(namedList(el) || '');
    if ((mine && mine.isConnected && visible(mine)) || (named && visible(named) && named.getAttribute('role') === 'list')) await clickAway();
  }

  /** A password, one-time code, social security or card field (JW.isSecretField), told without looking at its value:
   * it is left out of every scan, so nothing of it is read, kept or filled. A box with no label of its own (one of the
   * three of a social security number) goes by the heading over it. */
  function secretControl(el, type) {
    const label = type === 'radio' || type === 'checkbox' ? groupQuestion(el) : questionOf(el) || el.getAttribute('placeholder') || '';
    if (JW.isSecretField({ question: label, type, autocomplete: el.getAttribute('autocomplete'), hint: hintOf(el) })) return true;
    if (label && !JW.GENERIC.test(JW.normalize(label))) return false;
    return JW.isSecretField({ question: sectionsOf(el)[0] || '' });
  }

  // a date format or an invitation to pick a date, as a box's placeholder
  const DATE_PLACEHOLDER = /\b(mm|dd|yyyy|yy)\b|\bmmm\b|\b(pick|select|choose|enter) (a |the )?date\b/i;
  const CALENDAR = /calendar|date-?picker|pick-?date|choose-?date|open-?date|datepick/i;

  /** Whether a text box is a date picker: it opens a calendar, not a list (never a dropdown, so no list is read from it
   * and no option is searched for). Told by what the page says of the box itself: it names a dialog or grid as its
   * popup, its placeholder is a date format, or a calendar button sits beside it with no other field between. A box
   * that only has the word "date" in its label is not one. A native date input is left to its own handling. */
  function datePicker(el) {
    if (el.tagName !== 'INPUT' || ['date', 'datetime-local', 'month', 'week', 'time'].includes((el.type || '').toLowerCase())) return false;
    if (/^(dialog|grid)$/i.test(el.getAttribute('aria-haspopup') || '')) return true;
    if (DATE_PLACEHOLDER.test(el.getAttribute('placeholder') || '')) return true;
    for (let box = el.parentElement, i = 0; box && i < 2; box = box.parentElement, i++) {
      if ([...box.querySelectorAll('input, select, textarea')].some((n) => n !== el && n.type !== 'hidden')) break; // reached another field
      const named = (n) => CALENDAR.test(`${n.getAttribute('aria-label') || ''} ${n.getAttribute('title') || ''} ${typeof n.className === 'string' ? n.className : n.className && n.className.baseVal || ''}`);
      if ([...box.querySelectorAll('button, [role="button"], svg, i, span, img')].some(named)) return true;
    }
    return false;
  }

  /** A box that searches the site or its job list, or sorts it, asks nothing of an application: iCIMS shows its search
   * form where a closed posting was. A form that takes a file or writing is never one. */
  function siteSearch(el) {
    if (el.tagName === 'SELECT' && /sort/i.test(`${el.id} ${el.name}`) && /^sort( by)?\b/i.test(questionOf(el))) return true;
    const form = el.closest('form, [role="search"]');
    if (!form || form.querySelector('input[type="file"], textarea')) return false;
    const path = (form.getAttribute('action') || '').split(/[?#]/)[0];
    return form.getAttribute('role') === 'search' || /^(job)?search(form)?$/i.test(form.id || form.getAttribute('name') || '') || /\/search(\.\w+)?\/?$/i.test(path);
  }

  Object.assign(P, { FIELDS, WD_DROPDOWN, WD_DATE_INPUT, helpOf, comboControl, comboValue, windowed, walkList, optionTexts,
    comboListbox, comboOptions, openCombo, closeCombo, secretControl, siteSearch, datePicker });
})();
