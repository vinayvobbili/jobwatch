/* Copied from chrome-extension/page.js by scripts/try_demo.py build: don't edit here. */
/**
 * Content script, injected into every frame of the tab when the person clicks "Fill this application".
 * It reads the form (scan), puts values in it (fill), reads company and title off the page (info) and
 * watches for the person's own submit. It never clicks Submit, Next or any button that sends the form; the only
 * press the extension makes is Add Another, from add-entry.js (injected for that press, not part of this script).
 *
 * Field names to expect on Greenhouse and Lever (candidate-location, hispanic_ethnicity, urls[LinkedIn],
 * eeo[gender]) come from reading Autofill-Jobs; see THIRD_PARTY_NOTICES. It runs in the extension's isolated world,
 * so it never sees a page's own JavaScript (React's handlers on a node, for one): it fills through the DOM and events.
 *
 * Needs logic.js loaded first, then its own parts in this order (background.js PAGE_SCRIPTS): page-see.js,
 * page-sites.js, page-labels.js, page-combo.js, page-write.js, page-marks.js, page-submit.js. They share one object,
 * `P`, that page-see.js starts and this file takes off the global. The side panel (sidepanel.js) and the service worker
 * drive it through chrome.scripting.executeScript calls to `globalThis.JWPage`.
 */
(function () {
  'use strict';
  // One copy per tab, for as long as its extension is there. A copy left behind when the extension was reloaded or
  // updated has nobody to talk to: it is stood down, and this one takes its place.
  const earlier = globalThis.JWPage;
  const P = globalThis.JWPageParts;
  globalThis.JWPageParts = null;
  if (earlier && earlier.alive && earlier.alive()) return;
  if (earlier && earlier.standDown) earlier.standDown();
  const JW = globalThis.JW;
  const { runtime, alive, registry } = P; // registry: field id -> {kind, els, ...} from the last scan
  const { clean, starred, textOf, wait, waitFor, visible, deepAll, concealed, inSight, fileInSight } = P; // page-see.js
  const { info } = P; // page-sites.js
  const { labelText, drawnAs, onScreen, choiceText, markedRequired, comboStandIn, nearby, questionOf, fileQuestion,
    fileRequired, groupQuestion, sectionsOf, dateGroup, dateLabel, optionLabel, hintOf } = P; // page-labels.js
  const { WD_DROPDOWN, WD_DATE_INPUT, helpOf, comboValue, optionTexts, openCombo, closeCombo, secretControl,
    siteSearch, datePicker } = P; // page-combo.js
  const { setNative, settle, typeInto, fillWorkdayText, fillMonthBox, fillDate, submitsByName, press, stays, suggestBox,
    fillSuggested, fillCombo, searchCombo, certFiles, mainFiles, listedFiles, alreadyThere, attachFile,
    noteBox, boxEmptied, staleRows, clearBox, redrawn } = P; // page-write.js
  const { marks, holds, unmark, mark, reveal } = P; // page-marks.js
  const { nameOf, sending, collect, watch, unwatch } = P; // page-submit.js

  /** Tell the extension something. Once it is gone, nothing is sent and this copy stands down. */
  function tell(message) {
    if (!alive()) return standDown();
    const sent = runtime.sendMessage(message);
    if (sent) sent.catch(() => {});
  }
  Object.assign(P, { tell, standDown, gather }); // for the parts, which run only once this file has loaded

  // Which frame is which: a frame's document can't tell whether its parent shows it (an iframe see-through, a dot or off
  // the page looks plain from inside), so each copy of this script tells its parent's copy a key of its own, and the
  // parent says, by that key, whether the frame element it came from is in sight (background.js reads both: JW.unseenFrames).
  // The message names nothing; the parent knows the frame by the window it came from, which a page can't fake.
  const frameKey = Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
  const kids = new Map(); // key -> the frame element its message came from
  const HELLO = 'fh', ASK = 'fh?';

  function tellParent() {
    if (window.parent !== window) window.parent.postMessage({ k: HELLO, n: frameKey }, '*');
  }

  function askKids() {
    for (const f of document.querySelectorAll('iframe, frame')) {
      try { f.contentWindow.postMessage({ k: ASK }, '*'); } catch { /* gone */ }
    }
  }

  function onFrameMessage(e) {
    const d = e.data;
    if (!d || typeof d !== 'object') return;
    if (d.k === ASK && e.source === window.parent) return tellParent();
    if (d.k !== HELLO || typeof d.n !== 'string') return;
    const el = [...document.querySelectorAll('iframe, frame')].find((f) => f.contentWindow === e.source);
    if (!el) return;
    const had = kids.get(d.n);
    kids.set(d.n, had && had !== el ? null : el); // one key from two frames (a page replaying it): neither is trusted
  }

  /** This frame's key, and each frame in it by its key: { key, frames: [{ key, hidden }] }. A frame that hasn't told
   * its key yet is asked again, for a moment. */
  async function framesHere() {
    const count = () => document.querySelectorAll('iframe, frame').length;
    if (kids.size < count()) {
      askKids();
      await waitFor(() => kids.size >= count(), 300);
    }
    return { key: frameKey, top: window.parent === window, blocked: blockedFrames(),
      frames: [...kids].map(([key, el]) => ({ key, hidden: !el || !el.isConnected || !visible(el) || concealed(el) })) };
  }

  const FRAME_MIN = { width: 240, height: 120 }; // px: smaller is a button, a badge or an ad, not a form

  /** The sites of frames the person sees that jobwatch could not read (no copy of this script answered from them):
   * another site's frame, which Chrome opens to the extension only with the person's OK for that site. */
  function blockedFrames() {
    const answered = new Set(kids.values());
    const out = new Set();
    for (const f of document.querySelectorAll('iframe')) {
      if (answered.has(f) || !visible(f) || concealed(f)) continue;
      const r = f.getBoundingClientRect();
      if (r.width < FRAME_MIN.width || r.height < FRAME_MIN.height) continue;
      try {
        const u = new URL(f.src, location.href);
        if (/^https?:$/.test(u.protocol) && u.origin !== location.origin) out.add(u.origin);
      } catch { /* no address */ }
    }
    return [...out];
  }

  window.addEventListener('message', onFrameMessage);
  tellParent();
  askKids();

  /** Every fillable field on the page (but the secret ones), with what it says now. Sync, so a submit handler can use
   * it. `sent`: for what the person is sending, so read-only boxes (a date picker's) count too, and the rows of the
   * last scan are left as they are. */
  function gather({ sent = false } = {}) {
    const into = sent ? new Map() : registry;
    into.clear();
    let counter = 0;
    const fields = [];
    const seen = new Set();
    const add = (f, reg) => {
      f.id = `f${++counter}`;
      Object.defineProperty(f, 'els', { value: reg.els }); // not enumerable: a field is sent as a message, an element can't be
      reg.kind = f.kind;
      into.set(f.id, reg);
      fields.push(f);
    };
    // the page's fields, and those of its web components (open shadow roots) where they sit
    for (const el of deepAll(`input, textarea, select, [role="combobox"], ${WD_DROPDOWN}`)) {
      if (seen.has(el)) continue;
      const wdDropdown = el.matches(WD_DROPDOWN); // Workday's dropdown: a button that opens a list, with no role of its own
      const type = wdDropdown ? '' : (el.type || '').toLowerCase();
      const tag = el.tagName;
      if (tag === 'INPUT' && ['hidden', 'submit', 'button', 'image', 'reset', 'search', 'range', 'color'].includes(type)) continue;
      if (el.disabled || /captcha|honeypot/i.test(`${el.name} ${el.id} ${el.className}`)) continue;
      if (siteSearch(el)) continue;
      // Paylocity's dropdowns are a text box inside a box that opens a list, with no role of their own
      // a calendar box that calls itself a combobox is a date, never a dropdown: no list is read from it (the calendar's
      // days would be its "options") and no option is searched for
      const picker = !wdDropdown && datePicker(el);
      const combo = !picker && (wdDropdown || el.getAttribute('role') === 'combobox' || (el.getAttribute('aria-autocomplete') === 'list' && !!el.closest('[aria-haspopup="listbox"]')));
      // Workday's search box shrinks away once its choice sits beside it as a pill: the box around both is the field
      const prompt = tag === 'INPUT' && el.closest('[data-automation-id="multiSelectContainer"]');
      const pills = prompt ? [...prompt.querySelectorAll('[data-automation-id="selectedItem"]')].map(textOf).filter(Boolean) : [];
      // Workday draws a date's boxes under its own MM / YYYY text (the box may be see-through): the date's wrapper is what shows
      const wdWrap = el.matches(WD_DATE_INPUT) ? el.closest('[data-automation-id="dateInputWrapper"]') : null;
      if (pills.length ? concealed(prompt) : type === 'file' ? !fileInSight(el) : wdWrap ? !onScreen(wdWrap) || concealed(wdWrap) : !onScreen(el) || !inSight(el)) continue;
      if (tag === 'INPUT' && el.readOnly && !combo && !picker && !sent) continue; // a picker's box is read-only: still asked of the person
      if (!combo && !picker && type !== 'file' && comboStandIn(el)) continue;
      if (type !== 'file' && secretControl(el, type)) continue;
      const base = { type, autocomplete: el.getAttribute('autocomplete') || '', hint: hintOf(el),
        // Workday's dropdown button says it in its own name ("Degree Select One Required"), with no label pointing at it
        required: el.required || el.getAttribute('aria-required') === 'true' || (wdDropdown && /\brequired\s*$/i.test(el.getAttribute('aria-label') || '')) ||
          (type !== 'radio' && ([...(el.labels || [])].some(starred) || !!el.closest('.form-group.form-required'))),
        sections: sectionsOf(el), typeahead: !!prompt && !pills.length };

      // A split date (Workday's From: MM / YYYY) is one field, named by its group, never a "Month" and a "Year".
      const partOf = (n) => ((n.tagName === 'INPUT' && !['radio', 'checkbox', 'file'].includes((n.type || '').toLowerCase())) || n.tagName === 'SELECT'
        ? JW.datePart(n.getAttribute('aria-label') || [...(n.labels || [])].map(labelText).join(' ') || n.getAttribute('placeholder') || '', hintOf(n)) : null);
      if (partOf(el)) {
        const group = dateGroup(el, partOf);
        if (group) {
          group.els.forEach((n) => seen.add(n));
          const values = group.els.map((n) => (n.tagName === 'SELECT' ? (n.selectedOptions[0] && n.selectedOptions[0].value ? clean(n.selectedOptions[0].textContent) : '') : n.value.trim()));
          add({ ...base, kind: 'date', question: dateLabel(group.box, group.els), options: [], parts: group.parts,
            hint: group.els.map(hintOf).join(' '), required: group.els.some((n) => n.required || n.getAttribute('aria-required') === 'true'),
            filled: values.every((v) => v && /\d|[a-z]{3}/i.test(v) && !/^(mm|dd|yyyy|yy)$/i.test(v)), current: values.join('/'),
            sections: sectionsOf(group.box) }, { els: group.els, parts: group.parts });
          continue;
        }
      }

      if (type === 'radio' || type === 'checkbox') {
        // Ashby names each box of a "select all that apply" after its own choice: its fieldset is the group
        const set = el.closest('.ashby-application-form-input-checkbox-group, .ashby-application-form-input-radio-group');
        const same = set ? [...set.querySelectorAll(`input[type="${type}"]`)].filter((n) => onScreen(n) && inSight(n))
          : el.name ? [...el.getRootNode().querySelectorAll(`input[type="${type}"]`)].filter((n) => n.name === el.name && onScreen(n) && inSight(n)) : [el];
        same.forEach((n) => seen.add(n));
        if (type === 'checkbox' && same.length === 1) {
          add({ ...base, kind: 'checkbox', question: optionLabel(el) || questionOf(el), options: [], filled: false, current: el.checked ? 'Yes' : '' }, { els: [el] });
          continue;
        }
        const labels = same.map(optionLabel);
        const checked = same.filter((n) => n.checked).map(optionLabel);
        add({ ...base, kind: type === 'radio' ? 'radio' : 'checkboxes', question: groupQuestion(same[0], same), options: labels,
          // a group's own mark is on its heading; a choice's label marks only that choice
          required: el.required || !!el.closest('[aria-required="true"]') || starred((el.closest('fieldset') || el).querySelector('legend')) ||!!(set && set.querySelector('.ashby-application-form-question-title[class*="required" i]')),
          filled: checked.length > 0, current: checked.join(', '), hint: hintOf(same[0]) }, { els: same });
        continue;
      }
      if (type === 'file') {
        // the page's own "Autofill from resume" drop zone (Ashby's) asks nothing of the form: no row for it
        if (el.closest('[class*="autofill" i]') && !questionOf(el)) continue;
        const gone = boxEmptied(el); // taken off with the page's own remove, though the input still holds it
        if (!gone) noteBox(el);
        const files = gone ? [] : [...(el.files || [])];
        add({ ...base, kind: 'file', question: fileQuestion(el) || hintOf(el), required: fileRequired(el), options: [], filled: !!files.length,
          current: files[0] ? files[0].name : '', listed: gone || staleRows(el) ? [] : listedFiles(el), multiple: !!el.multiple, held: files.map((x) => x.name) }, { els: [el] });
        continue;
      }
      if (pills.length) { // chosen already: shown as it is, its list never opened
        add({ ...base, kind: 'combobox', question: questionOf(el), options: [], filled: true, current: pills.join(', ') }, { els: [el], chosen: true });
        continue;
      }
      if (combo) {
        const cur = comboValue(el);
        add({ ...base, kind: 'combobox', question: questionOf(el), options: [], filled: !!cur && !/^select/i.test(cur), current: cur }, { els: [el] });
        continue;
      }
      if (tag === 'SELECT') {
        const opts = [...el.options].map((o) => clean(o.textContent));
        const sel = el.selectedOptions[0];
        const filled = !!(sel && sel.value !== '' && !/^(select|choose|please)/i.test(clean(sel.textContent)));
        add({ ...base, kind: 'select', question: questionOf(el), options: opts, filled, current: filled ? clean(sel.textContent) : '' }, { els: [el] });
        continue;
      }
      // a text box that is a date picker (Ashby's "Pick date..."): it takes a date, never words like "2 weeks"
      // one text box for a month and year (placeholder "MM/YYYY"): it builds its own value from key presses
      const monthbox = tag === 'INPUT' && /^\s*mm\s*[/-]\s*yyyy\s*$/i.test(el.getAttribute('placeholder') || el.getAttribute('aria-label') || '');
      const datebox = !monthbox && tag === 'INPUT' && (picker || /\bdate\b|datepicker|mm\s*\/\s*dd/i.test(`${el.className} ${el.getAttribute('placeholder') || ''}`) || !!el.closest('[class*="datepicker" i]'));
      add({ ...base, kind: tag === 'TEXTAREA' ? 'textarea' : 'text', question: questionOf(el), options: [], filled: !!el.value.trim(), current: el.value,
        // the box's own format, from its placeholder ("DD MMM YYYY"), so a date it is given is written the way it reads
        ...(datebox ? { datebox: true, dateFormat: el.getAttribute('placeholder') || '' } : {}), ...(monthbox ? { monthbox: true } : {}) }, { els: [el], search: !!base.typeahead, monthbox });
    }
    const done = new Set();
    // a radio group drawn with no input at all (role="radio" boxes): its choices are pressed like buttons
    for (const g of deepAll('[role="radiogroup"]')) {
      if (g.querySelector('input[type="radio"]')) continue;
      const radios = [...g.querySelectorAll('[role="radio"]')].filter((n) => visible(n) && !concealed(n));
      if (radios.length < 2 || radios.some((n) => submitsByName(n) && n.form)) continue;
      radios.forEach((n) => done.add(n.parentElement));
      const on = radios.find((n) => n.getAttribute('aria-checked') === 'true');
      add({ kind: 'buttons', type: '', autocomplete: '', hint: '', required: markedRequired(radios[0]), question: groupQuestion(radios[0], radios),
        sections: sectionsOf(g), options: radios.map(choiceText), filled: !!on, current: on ? choiceText(on) : '' }, { els: radios });
    }
    // yes/no button pairs (Ashby's): two plain buttons reading Yes and No inside one wrapper
    for (const b of deepAll('button')) {
      const p = b.parentElement;
      if (!p || done.has(p)) continue;
      const btns = [...p.children].filter((n) => n.tagName === 'BUTTON');
      const texts = btns.map((n) => JW.normalize(n.textContent));
      if (btns.length !== 2 || !(texts.includes('yes') && texts.includes('no')) || btns.some(submitsByName) || btns.some(concealed)) continue;
      done.add(p);
      const on = btns.find((n) => n.getAttribute('aria-pressed') === 'true' || /active|selected|checked/i.test(n.className));
      add({ kind: 'buttons', type: '', autocomplete: '', hint: '', required: markedRequired(btns[0]), question: nearby(btns[0]) || groupQuestion(btns[0]),
        sections: sectionsOf(btns[0]), options: btns.map(textOf), filled: !!on, current: on ? textOf(on) : '' }, { els: btns });
    }
    return fields;
  }

  /** gather(), plus the choices of each custom dropdown, read by opening it and closing it again. */
  async function scan() {
    const fields = gather();
    // a field still marked keeps its mark under the id this scan gave it; one gone from the page loses it
    const kept = [...marks];
    marks.clear();
    for (const [old, m] of kept) {
      const now = [...registry].find(([, reg]) => reg.els.includes(m.els[0]));
      if (now) { m.id = now[0]; marks.set(now[0], m); }
      else { marks.set(old, m); unmark(old); }
    }
    for (const f of fields) f.suggested = marks.has(f.id);
    const noAi = aiNotice(fields);
    for (const f of fields) {
      if (f.kind !== 'combobox' || registry.get(f.id).chosen) continue;
      const el = registry.get(f.id).els[0];
      try {
        await openCombo(el);
        f.options = [...new Set(await optionTexts(el))].slice(0, 300);
        await closeCombo(el);
      } catch {
        f.options = [];
      }
    }
    for (const f of fields) f.weak = !f.question;
    for (const f of fields) f.question = f.question || clean(registry.get(f.id).els[0].getAttribute('placeholder') || f.hint);
    if (fields.length) trackForm();
    // the sections with their own Add button (add-entry.js, injected beside this): a certifications section with no entry yet
    const addable = globalThis.JWAdd ? ['work', 'education', 'cert', 'language', 'website'].filter((k) => globalThis.JWAdd.find(k)) : [];
    // the empty sections it may add nothing to (Projects): named in the panel as passed over
    const passed = globalThis.JWAdd && globalThis.JWAdd.others ? globalThis.JWAdd.others() : [];
    return { info: info(), fields, noAi, addable, passed, next: nextButton(), frame: location.href, ...(await framesHere()) };
  }

  /** The label of the page's own button that moves the form on, so the panel can name it. Read only, never pressed. */
  function nextButton() {
    const buttons = deepAll('button, input[type="submit"], [role="button"]').filter(visible);
    return JW.stepButton(buttons.map((b) => clean(b.textContent || b.value)));
  }

  /** Gives each field its help text, and says whether the page forbids AI for the whole application. */
  function aiNotice(fields) {
    for (const f of fields) {
      if (['text', 'textarea', 'radio', 'checkboxes', 'buttons', 'select', 'combobox', 'file'].includes(f.kind)) f.help = helpOf(registry.get(f.id).els);
    }
    return JW.formNoAi(document.body ? document.body.innerText : '', fields.map((f) => `${f.question} ${f.help || ''}`));
  }

  /** fillField, but a suggestion (`item.suggest`: { fact, essay, replace }) never goes over an answer already there
   * (unless it replaces jobwatch's own suggestion, still marked), and is marked on the page once it is in. */
  async function fillOne(item) {
    // a row of its own for one of several files going into the same upload box ("f12~cert~ica"): the box is f12
    if (String(item.id).includes('~')) return { ...(await fillOne({ ...item, id: String(item.id).split('~')[0] })), id: item.id };
    const reg = registry.get(item.id);
    if (item.suggest && reg && holds(reg, item.kind) && !(item.suggest.replace && marks.has(item.id))) {
      return { id: item.id, ok: false, kept: true, error: 'Answered on the page already: left as it is' };
    }
    const r = await fillField(item);
    if (r.ok && item.suggest) mark(item.id, reg, item.kind, item.suggest);
    return r;
  }

  async function fillField(item) {
    const reg = registry.get(item.id);
    if (!reg) return { id: item.id, ok: false, error: 'The page changed; scan again' };
    if (reg.chosen) return { id: item.id, ok: false, kept: true, error: 'Chosen on the page already: change it there' };
    if (item.kind === 'file') reg.els = [redrawn(reg.els[0])]; // a page may draw a new box after a remove
    const els = reg.els;
    const value = String(item.value == null ? '' : item.value);
    // read in sight, then moved out of it (or its frame hidden) before Fill: nothing goes where the person can't see
    if (!item.clear && !(item.kind === 'file' ? fileInSight(els[0]) : els.some(inSight))) return { id: item.id, ok: false, error: "Out of sight on the page: jobwatch fills only what you can see" };
    try {
      if (item.kind === 'file' && item.clear) {
        clearBox(els[0]);
        reg.had = '';
        return { id: item.id, ok: true, picked: 'Removed' };
      }
      if (item.kind === 'file') {
        if (!item.resume) return { id: item.id, ok: false, error: 'No file to attach' };
        const bytes = Uint8Array.from(atob(item.resume.b64), (c) => c.charCodeAt(0));
        // listed on the page already (a Rescan, a second press of Fill): never a second copy, and none is taken off
        const had = alreadyThere(els[0], { name: item.resume.name, size: bytes.length });
        if (had) return { id: item.id, ok: true, picked: had, already: true };
        if (item.cert) certFiles.add(`${item.resume.name}|${bytes.length}`);
        if (item.main) mainFiles.add(`${item.resume.name}|${bytes.length}`);
        await attachFile(els[0], new File([bytes], item.resume.name, { type: item.resume.type || 'application/octet-stream' }));
        return { id: item.id, ok: true, picked: item.resume.name };
      }
      if (item.kind === 'select') {
        const el = els[0];
        const i = JW.optionIndex(value, [...el.options].map((o) => clean(o.textContent)));
        if (i < 0) return { id: item.id, ok: false, error: 'No matching option' };
        el.focus();
        setNative(el, el.options[i].value);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        settle(el);
        return { id: item.id, ok: true, picked: clean(el.options[i].textContent) };
      }
      if (item.kind === 'radio' || item.kind === 'checkboxes' || item.kind === 'buttons') {
        const label = item.kind === 'buttons' ? choiceText : optionLabel;
        const picks = JW.pickedOptions(value, els.map(label), item.kind === 'checkboxes').map((i) => els[i]);
        if (!picks.length) return { id: item.id, ok: false, error: 'No matching option' };
        if (!picks.every((el) => (item.kind === 'buttons' ? !concealed(el) : inSight(el)))) return { id: item.id, ok: false, error: "Out of sight on the page: jobwatch fills only what you can see" };
        for (const el of picks) {
          // Workable's: the input is hidden inside a drawn role="radio" box, which says what is chosen (aria-checked); its
          // label takes the press the way a person's click does, and the input's own checked can lag behind
          const drawn = item.kind !== 'buttons' && drawnAs(el);
          if (item.kind === 'buttons') press(el);
          else if (drawn && drawn.getAttribute('aria-checked') !== 'true') (el.closest('label') || el).click();
          else if (!drawn && !el.checked) el.click();
          await wait(60); // a page that redraws the choice itself may put the old one back
          if (drawn) await waitFor(() => drawn.getAttribute('aria-checked') === 'true', 300);
          const took = drawn ? drawn.getAttribute('aria-checked') === 'true'
            : item.kind !== 'buttons' ? el.checked : el.getAttribute('role') !== 'radio' || el.getAttribute('aria-checked') === 'true';
          if (!took) return { id: item.id, ok: false, error: "The page didn't take the choice: click it yourself" };
        }
        return { id: item.id, ok: true, picked: picks.map(label).join(', ') };
      }
      if (item.kind === 'date') return { id: item.id, ...(await fillDate(reg, value)) };
      if (item.kind === 'checkbox') {
        const want = /^(yes|true|checked)/i.test(value);
        if (!want && !/^(no|false)/i.test(value)) return { id: item.id, ok: false, error: 'A box takes only a yes or no: tick it yourself' };
        const drawn = drawnAs(els[0]);
        const isOn = () => (drawn ? drawn.getAttribute('aria-checked') === 'true' : els[0].checked);
        if (want !== isOn()) (drawn ? (els[0].closest('label') || els[0]) : els[0]).click();
        await wait(60);
        if (isOn() !== want) {
          return { id: item.id, ok: false, error: "The page didn't take it: tick it yourself" };
        }
        return { id: item.id, ok: true, picked: want ? 'Ticked' : 'Not ticked' };
      }
      // a School or Field of Study dropdown's list is a search: the name typed, and the entry that is it picked
      if (item.kind === 'combobox' && /^education\.(school|field)$/.test(item.key || '')) return { id: item.id, ...(await searchCombo(els[0], value, item.exact === true)) };
      if (item.kind === 'combobox') return { id: item.id, ...(await fillCombo(els[0], value)) };
      const text = els[0].tagName === 'INPUT' ? JW.oneLine(value) : value;
      if (reg.search && globalThis.JWWorkday.takesMany(els[0])) return { id: item.id, ...(await globalThis.JWWorkday.searchMany(els[0], value)) }; // Skills: one entry per item
      if (reg.search) return { id: item.id, ...(await globalThis.JWWorkday.search(els[0], text, item.exact === true)) }; // Workday's search box: three letters, Enter, the entry
      if (reg.monthbox) return { id: item.id, ...(await fillMonthBox(els[0], text)) }; // a MM/YYYY box takes key presses
      if (suggestBox(els[0])) return { id: item.id, ...(await fillSuggested(els[0], text)) };
      if (els[0].closest('[data-automation-id^="formField"]')) return { id: item.id, ...(await fillWorkdayText(els[0], text)) };
      typeInto(els[0], text);
      settle(els[0]);
      // a box the page empties again (a date picker given words, a place box nobody picked from) is not filled
      if (!(await stays(els[0]))) return { id: item.id, ok: false, error: "The page emptied it again: type or pick it yourself" };
      return { id: item.id, ok: true };
    } catch (e) {
      return { id: item.id, ok: false, error: String((e && e.message) || e) };
    }
  }

  async function fill(items) {
    const out = [];
    filling = true;
    try {
      for (const item of items) out.push(await fillOne(item));
    } finally {
      filling = false;
    }
    return out;
  }

  // --- the form being replaced in place -------------------------------------------------------------

  // Multi-step forms in a single-page app (Workday's Save and Continue) swap the step without a navigation, so the
  // side panel would keep rows for fields that are gone. After a scan, watch the page and tell the panel once when
  // most of the scanned fields have left it. Not while filling: that opens dropdowns and follow-up questions.
  let scanned = [];
  let filling = false;
  let observer = null;
  let checkTimer = 0;

  function stillThere(els) {
    return els.some((el) => el.isConnected && (el.type === 'file' || onScreen(el)));
  }

  /** A whole new entry on the step (the person pressed the page's "Add Another", or the page drew one by itself after the
   * scan): a heading with fields under it that the scan never saw. Three or more new boxes, so one follow-up question or
   * a menu's search box doesn't read the step again; or a numbered entry of a list section, however few its boxes
   * (Workday's "Websites 1" with its one URL box, drawn after the scan: the panel counted it as an entry to add). */
  const reported = new WeakSet(); // boxes already said to be new once: a box the scan never takes can't ask for a read again
  const ENTRY = /^(work|employment|education|school|degree|reference|project|language|certification|web ?site)/i;
  function entryAdded() {
    const known = new Set(scanned.flat());
    const fresh = deepAll('input:not([type=hidden]), textarea, select')
      .filter((n) => !known.has(n) && !reported.has(n) && n.type !== 'file' && onScreen(n));
    const heads = fresh.map((n) => sectionsOf(n)[0] || '');
    const numbered = heads.some((h) => ENTRY.test(h) && /\s\d+$/.test(h));
    if (!numbered && (fresh.length < 3 || !heads.some((h) => ENTRY.test(h)))) return false;
    fresh.forEach((n) => reported.add(n));
    return true;
  }

  function checkReplaced() {
    checkTimer = 0;
    if (!alive()) return standDown();
    if (filling) return;
    if (!JW.formReplaced(scanned.length, scanned.filter(stillThere).length) && !entryAdded()) return;
    stopTracking();
    tell({ type: 'formChanged' });
  }

  // The person answering on the page: after their own click or typing, say which of the scanned fields hold an answer
  // (yes or no, never the value), so the panel stops asking for it. A Yes/No button pair has no change event, and a
  // dropdown's list may hang outside the form, so every press on the page counts.
  const ANSWERING = ['click', 'input', 'change', 'keyup'];
  let answerTimer = 0;

  function onAnswer(e) {
    if (!e.isTrusted) return;
    if (!alive()) return standDown();
    // before the page handles the press: the names its upload boxes show now, so a remove is known by their going
    for (const reg of registry.values()) if (reg.kind === 'file') noteBox(reg.els[0], reg.had);
    clearTimeout(answerTimer);
    answerTimer = setTimeout(tellAnswers, 250); // once the page has drawn what was pressed
  }

  function answeredNow(reg) {
    if (reg.kind === 'date') return reg.els.every((n) => String(n.value || '').trim());
    if (reg.kind !== 'file') return holds(reg, reg.kind);
    // many upload boxes empty their input once they have the file: its name still on the page counts
    const [input] = reg.els;
    if (input.files && input.files[0]) reg.had = input.files[0].name;
    noteBox(input, reg.had);
    if (boxEmptied(input)) return false;
    return !!reg.had && (!!(input.files && input.files.length) || document.body.innerText.includes(reg.had));
  }

  /** Which of the scanned fields hold an answer now ({ f1: true }), never the value: after a Fill, so a box the page
   * emptied again later (a page that redraws a box from its own state) is not counted as filled. */
  function held() {
    const fields = {};
    for (const [id, reg] of registry) {
      if (reg.kind === 'file') reg.els = [redrawn(reg.els[0])];
      if (!reg.els.every((n) => n.isConnected)) continue;
      // Workday's search box empties itself once its choice sits beside it as a pill: the pill is the answer
      const box = reg.els[0].closest('[data-automation-id="multiSelectContainer"]');
      fields[id] = !!answeredNow(reg) || !!(box && box.querySelector('[data-automation-id="selectedItem"]'));
    }
    return fields;
  }

  function tellAnswers() {
    const fields = {};
    const emptied = {}; // upload boxes that showed a file and no longer do
    for (const [id, reg] of registry) {
      if (reg.kind === 'file') reg.els = [redrawn(reg.els[0])];
      if (!reg.els.every((n) => n.isConnected)) continue;
      fields[id] = !!answeredNow(reg);
      if (reg.kind === 'file' && boxEmptied(reg.els[0])) emptied[id] = true;
    }
    tell({ type: 'answered', fields, emptied });
  }

  function stopTracking() {
    for (const type of ANSWERING) document.removeEventListener(type, onAnswer, true);
    clearTimeout(answerTimer);
    if (observer) observer.disconnect();
    observer = null;
    clearTimeout(checkTimer);
    checkTimer = 0;
  }

  function trackForm() {
    scanned = [...registry.values()].map((reg) => reg.els);
    for (const type of ANSWERING) document.addEventListener(type, onAnswer, true); // the same one twice adds once
    if (observer) return;
    observer = new MutationObserver(() => {
      if (!alive()) return standDown();
      clearTimeout(checkTimer);
      checkTimer = setTimeout(checkReplaced, 400);
    });
    observer.observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class', 'hidden'] });
  }

  /** Stop watching the page: no listeners, no observer, no timer left behind. */
  function standDown() {
    unwatch();
    window.removeEventListener('message', onFrameMessage);
    stopTracking();
    for (const id of [...marks.keys()]) unmark(id); // a mark whose buttons nobody can hear goes too
  }

  // --- the job posting on screen (the side panel's "Save this posting to jobwatch"), on a company's page ---------

  /** The company page's title and company, and the text it shows (its main part, else the whole page). */
  function readPosting() {
    const main = document.querySelector('main, [role="main"], article');
    const root = main && main.innerText.length > 400 ? main : document.body;
    const { title, company } = info();
    return { title, company, text: JW.tidyText(root.innerText) };
  }

  const suggested = () => [...marks.keys()];
  // For tests, through the extension (this script's own world, which the page can't reach): each tag as drawn, and a
  // press of one of its buttons. The roots are closed, so nothing else can see inside them.
  const tags = () => [...marks.values()].map((m) => {
    const r = m.tag.getBoundingClientRect();
    return { id: m.id, top: r.top, bottom: r.bottom, left: r.left, right: r.right, why: m.why.textContent, tone: m.tone,
      buttons: [...m.tag.querySelectorAll('button')].map((b) => b.textContent), style: getComputedStyle(m.root.querySelector('style')).display,
      // where each button is drawn, for the videos' pointer (a hidden one has no box)
      boxes: Object.fromEntries([...m.tag.querySelectorAll('button')].map((b) => { const q = b.getBoundingClientRect(); return [b.textContent, q.width ? { x: q.left, y: q.top, width: q.width, height: q.height } : null]; })) };
  });
  const pressTag = (label, nth = 0) => {
    const b = [...marks.values()].flatMap((m) => [...m.tag.querySelectorAll('button')]).filter((x) => x.textContent === label)[nth];
    if (b) b.click();
    return !!b;
  };
  globalThis.JWPage = { scan, fill, held, info, collect, sending, watch, gather, aiNotice, readPosting, alive, standDown, nameOf, reveal, unmark, suggested, tags, pressTag };
})();
