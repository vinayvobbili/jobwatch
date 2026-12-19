/* Copied from chrome-extension/page-marks.js by scripts/try_demo.py build: don't edit here. */
/** page.js's part: suggested answers, marked on the page with a tag of their own. */
(function () {
  'use strict';
  const P = globalThis.JWPageParts;
  if (!P) return; // a live copy of page.js is already on this page (page-see.js)
  const { alive, registry, SMALLEST } = P; // page-see.js
  const { drawnAs } = P; // page-labels.js
  const { comboControl, comboValue } = P; // page-combo.js
  const { setNative, settle, typeInto } = P; // page-write.js
  const tell = (message) => P.tell(message); // page.js, which loads after this file

  // --- suggested answers, marked on the page --------------------------------------------------------------
  // A suggestion (an answer jobwatch drafted) goes into the form like any other, and the field is marked on the page
  // itself: an outline and a small tag beside it, "From you" in green (solid outline) when something of the person's own
  // backs the answer and "Check" in orange (dashed) when nothing quoted does (logic.js markTone), with the quoted fact,
  // Looks right, Undo, and Draft again for an essay on hover. The mark lives outside the form (a shadow root on <body>, buttons that never
  // submit) and only sets the field's outline, so it changes neither its value nor what is sent, nor the layout. It
  // goes once the person edits the field or confirms it.

  const marks = new Map(); // field id -> { target, outline, host, els, off }

  /** Whether a field already holds an answer: a suggestion never goes over what the person typed or picked. */
  function holds(reg, kind) {
    const els = reg.els;
    if (kind === 'radio' || kind === 'checkboxes') return els.some((n) => (drawnAs(n) ? drawnAs(n).getAttribute('aria-checked') === 'true' : n.checked));
    if (kind === 'buttons') return els.some((n) => n.getAttribute('aria-checked') === 'true' || n.getAttribute('aria-pressed') === 'true' || /active|selected|checked/i.test(n.className));
    if (kind === 'checkbox') return els[0].checked;
    if (kind === 'combobox') { const v = comboValue(els[0]); return !!v && !/^(select|choose|start typing)/i.test(v); }
    if (kind === 'select') return !!(els[0].selectedOptions[0] && els[0].selectedOptions[0].value);
    return !!String(els[0].value || '').trim();
  }

  /** The box to outline: the field, a dropdown's control, or the box that holds a group's choices. */
  function markTarget(els, kind) {
    if (kind === 'combobox') return comboControl(els[0]);
    if (els.length === 1) return drawnAs(els[0]) || els[0];
    let box = els[0].parentElement;
    while (box && !els.every((n) => box.contains(n))) box = box.parentElement;
    return box || els[0];
  }

  // The two tones (see logic.js markTone): the field's outline, and the tag's words.
  const TONES = {
    green: { line: '2px solid #1a7f37', words: '✓ From you', flash: 'rgba(26,127,55,.45)' },
    amber: { line: '2px dashed #b7791f', words: '! Check', flash: 'rgba(183,121,31,.45)' },
  };

  const CITED = { resume: 'Your resume', story: 'Your story', answer: 'Your earlier answer', details: 'Your details' };

  // The tag is only its words; what it says and its buttons open on hover or focus (the pop's padding bridges the gap,
  // so the pointer can reach them). --s is the text size chosen in Settings (1, 1.15 or 1.3). Nothing in it can be
  // selected: the page reads a selection's text (getSelection), closed root or not.
  const MARK_CSS = `:host{all:initial}.tag{--s:1;--c1:#1a7f37;--c2:#2da44e;position:absolute;z-index:2147483646;user-select:none;-webkit-user-select:none;
width:max-content;box-sizing:border-box;white-space:nowrap;cursor:pointer;font:700 calc(12px*var(--s))/1.25 system-ui,-apple-system,sans-serif;color:#fff;
background:linear-gradient(180deg,rgba(255,255,255,.22),rgba(255,255,255,0) 55%),linear-gradient(135deg,var(--c1),var(--c2));padding:3px 9px;border-radius:999px;
box-shadow:inset 0 1px 0 rgba(255,255,255,.4),0 2px 8px rgba(20,30,60,.3);pointer-events:auto;outline:none}
.tag.amber{--c1:#8a5300;--c2:#b7791f}.tag:hover,.tag:focus-within{z-index:2147483647}.tag:focus-visible{box-shadow:0 0 0 3px rgba(9,105,218,.55)}
.pop{display:none;position:absolute;top:100%;right:0;padding-top:6px;cursor:default;white-space:normal;text-align:left}
.card{width:max-content;max-width:min(340px,calc(100vw - 16px));box-sizing:border-box;background:#fff;color:#1b2030;
font:500 calc(13.5px*var(--s))/1.45 system-ui,-apple-system,sans-serif;padding:9px 11px;border-radius:12px;border:2px solid var(--c2);box-shadow:0 14px 34px rgba(15,25,60,.32)}
.head{font-weight:800;color:var(--c1)}.why{margin-top:4px;overflow-wrap:anywhere}.acts{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
button{all:unset;cursor:pointer;font:700 calc(12.5px*var(--s))/1 system-ui,-apple-system,sans-serif;white-space:nowrap;border-radius:999px;padding:6px 10px;
border:1px solid #c9d1e3;color:#1b2030;background:linear-gradient(180deg,#fff,#eef1f8)}button:hover{border-color:var(--c2)}
button:focus-visible{outline:2px solid #0969da;outline-offset:1px}button.ok{color:#fff;border-color:transparent;background:#1a7f37}
.tag.up .pop{top:auto;bottom:100%;padding:0 0 6px}.tag.left .pop{right:auto;left:0}.tag:hover .pop,.tag:focus-within .pop{display:block}
@media (prefers-color-scheme:dark){.card{background:#161b22;color:#e6edf3}.head{color:var(--c2)}button{background:#222936;color:#e6edf3;border-color:#3d4656}}`;

  // Settings > Appearance > Text size, for the tags too
  const SCALE = { default: 1, large: 1.15, larger: 1.3 };
  let scale = 1;
  const rescale = (size) => {
    scale = SCALE[size] || 1;
    for (const m of marks.values()) m.tag.style.setProperty('--s', String(scale));
    placeAll();
  };
  try {
    const storage = alive() && globalThis.chrome.storage;
    if (storage) {
      storage.local.get('textSize').then((s) => rescale(s.textSize), () => {});
      storage.onChanged.addListener((c, area) => { if (area === 'local' && c.textSize) rescale(c.textSize.newValue); });
    }
  } catch { /* not in the extension (a test page): the default size */ }

  /** What a tag must not cover: the drawn text (labels, help, choices: as wide as its glyphs, not its block) and the
   * controls of a field's form. */
  function inTheWay(root) {
    const rects = [];
    const range = document.createRange();
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (!n.nodeValue.trim() || /^(STYLE|SCRIPT|OPTION|TEXTAREA|NOSCRIPT)$/.test(n.parentElement.tagName)) continue;
      range.selectNodeContents(n);
      rects.push(...range.getClientRects());
    }
    for (const n of root.querySelectorAll('input, textarea, select, button, img, [role="combobox"], [role="radio"], [role="checkbox"], [contenteditable="true"]')) {
      rects.push(n.getBoundingClientRect());
    }
    return rects.filter((r) => r.width >= SMALLEST && r.height >= SMALLEST);
  }

  const covered = (box, rects) => rects.reduce((sum, r) => sum + Math.max(0, Math.min(box.right, r.right) - Math.max(box.left, r.left))
    * Math.max(0, Math.min(box.bottom, r.bottom) - Math.max(box.top, r.top)), 0);

  const LIP = 3; // px a tag may lap over a field's border

  /** Put a field's tag where it covers nothing: beside the field, level with its top; else on its top border at the
   * right (or further left), in a group's own empty corner, or on its bottom border. With no clear spot at all, it goes
   * where it covers least. `rects` gains the tag, so the next one avoids it. */
  function placeTag(m, rects) {
    const r = m.target.getBoundingClientRect();
    const tag = m.tag; // not the shadow root's first child: that is its <style>
    tag.style.display = r.width || r.height ? 'block' : 'none';
    if (!r.width && !r.height) return;
    const width = document.documentElement.clientWidth;
    // a box's text is inside it; a group's box has empty room of its own, and its words are among `rects`
    const own = m.els.length === 1 ? [{ left: r.left + LIP, top: r.top + LIP, right: r.right - LIP, bottom: r.bottom - LIP }] : [];
    const itself = (q) => q.left === r.left && q.top === r.top && q.width === r.width && q.height === r.height;
    const avoid = [...rects.filter((q) => !itself(q)), ...own]; // the field's whole box is in `rects`: only its inside counts
    let best = null;
    const attempt = (x, y, w, h) => {
      if (x < 0 || x + w > width || y + window.scrollY < 0) return false;
      const over = covered({ left: x, top: y, right: x + w, bottom: y + h }, avoid);
      if (!best || over < best.over) best = { w, h, x, y, over };
      return !over;
    };
    Object.assign(tag.style, { top: '0px', left: '0px' });
    const [w, h] = [tag.offsetWidth, tag.offsetHeight];
    const xs = [0, 0.25, 0.5, 0.75].map((f) => r.right - w - f * Math.max(0, r.width - w));
    const fits = attempt(r.right + 8, r.top, w, h)
      || [r.top + LIP - h, r.top, r.bottom - LIP].some((y) => xs.some((x) => attempt(x, y, w, h)));
    if (!fits) attempt(r.right - w, r.top - h / 2, w, h); // packed all round: also try half over the top border
    if (!best) best = { w, h, x: r.left, y: r.top }; // a field off the window's side
    // Measured from the host, which a positioned <body> moves off the page's own corner.
    const o = m.host.getBoundingClientRect();
    tag.style.left = `${best.x - o.left}px`;
    tag.style.top = `${best.y - o.top}px`;
    // the popover grows into the window: from the tag's left edge in its left half, upward from a tag above its field
    tag.classList.toggle('left', best.x + best.w / 2 < width / 2);
    tag.classList.toggle('up', best.x < r.right && best.y < r.top && r.top > 180);
    rects.push({ left: best.x, top: best.y, right: best.x + best.w, bottom: best.y + best.h });
  }

  const placeMarks = () => {
    const seen = new Map(); // one reading of each form, shared by its tags
    for (const m of marks.values()) {
      const root = m.target.closest('form') || document.body;
      if (!seen.has(root)) seen.set(root, inTheWay(root));
      placeTag(m, seen.get(root));
    }
  };

  let placing = 0;
  const placeAll = () => {
    if (placing) return;
    placing = requestAnimationFrame(() => { placing = 0; placeMarks(); });
  };

  /** Take a mark off (the field keeps its value) and tell the panel why: 'edited', 'confirmed', 'undone' or 'gone'. */
  function unmark(id, how) {
    const m = marks.get(id);
    if (!m) return;
    marks.delete(id);
    m.target.style.outline = m.outline[0];
    m.target.style.outlineOffset = m.outline[1];
    m.host.remove();
    m.off();
    if (!marks.size) { window.removeEventListener('scroll', placeAll, true); window.removeEventListener('resize', placeAll); }
    if (how) tell({ type: 'suggestion', id, how });
  }

  async function undo(id, reg, kind) {
    const els = reg.els;
    unmark(id); // first: a box's click counts as a real change, which would read as the person's own edit
    if (kind === 'checkboxes') {
      for (const n of els) if (drawnAs(n) ? drawnAs(n).getAttribute('aria-checked') === 'true' : n.checked) (drawnAs(n) ? (n.closest('label') || n) : n).click();
    } else if (kind === 'checkbox') { if (els[0].checked) els[0].click(); }
    else if (kind === 'radio') { // no click unpicks a radio: the choice jobwatch made is cleared as the page would see it
      const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'checked').set;
      for (const n of els) if (n.checked) { set.call(n, false); n.dispatchEvent(new Event('input', { bubbles: true })); n.dispatchEvent(new Event('change', { bubbles: true })); }
    } else if (kind === 'select') { setNative(els[0], ''); settle(els[0]); }
    else { typeInto(els[0], ''); settle(els[0]); }
    tell({ type: 'suggestion', id, how: 'undone' });
  }

  /** Mark a field Fill just gave a suggestion: { fact, essay, tone } (tone: logic.js markTone). */
  function mark(id, reg, kind, info) {
    unmark(id);
    const target = markTarget(reg.els, kind);
    const tone = info && info.tone === 'green' ? 'green' : 'amber';
    const m = { id, tone, target, els: reg.els, outline: [target.style.outline, target.style.outlineOffset] }; // id: a rescan renumbers it
    // a plain div: nothing the page can see (tag name, id, class, attribute, text) names the tool
    const host = document.createElement('div');
    host.style.cssText = 'position:absolute;top:0;left:0;width:0;height:0;';
    // closed: the page's own scripts (and a session recorder) can't read the tag, whose hover quotes the resume, a story
    // or an earlier answer. The host carries nothing but its position; only this script holds the root.
    const root = host.attachShadow({ mode: 'closed' });
    const btn = (text, title, on) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = text;
      b.title = title;
      b.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); on(); });
      return b;
    };
    const tag = document.createElement('div');
    tag.className = `tag ${tone}`;
    tag.setAttribute('role', 'note');
    tag.setAttribute('aria-label', 'Suggested by jobwatch: check this answer');
    tag.tabIndex = 0; // the keyboard opens its buttons and the why, as the pointer does
    tag.style.setProperty('--s', String(scale));
    const words = document.createElement('span');
    words.textContent = TONES[tone].words;
    // who suggested it and why, with the buttons, in a popover inside this closed root (not a title: slow to show, and
    // tiny, and the page could read one outside the root)
    const div = (className, text) => {
      const d = document.createElement('div');
      d.className = className;
      if (text) d.textContent = text;
      return d;
    };
    const pop = div('pop');
    const card = div('card');
    card.setAttribute('role', 'tooltip');
    const why = div('why', (info && info.why) || (info && info.fact ? `Based on: ${info.fact}` : 'Drafted by jobwatch from your resume and stories: read it before you submit.'));
    card.append(div('head', 'Suggested by jobwatch'), why);
    const style = document.createElement('style');
    style.textContent = MARK_CSS;
    // a drawn radio, a Yes/No pair or a dropdown can't be emptied again: change the pick on the page instead
    const undoable = ['text', 'textarea', 'checkbox', 'checkboxes', 'select'].includes(kind) || (kind === 'radio' && !reg.els.some(drawnAs));
    const acts = div('acts');
    const keep = btn('Looks right', 'Keep this answer and take the mark off', () => unmark(m.id, 'confirmed'));
    keep.className = 'ok';
    acts.append(...[keep,
      undoable ? btn('Undo', 'Empty the field again', () => undo(m.id, reg, kind)) : null,
      info && info.essay ? btn('Draft again', 'Ask jobwatch for another draft', () => tell({ type: 'suggestion', id: m.id, how: 'redraft' })) : null].filter(Boolean));
    // what a green one quotes, to read in jobwatch. The popover says only the kind; which one stays in this script's
    // memory and goes to the background, so no address or id is ever in the page's DOM.
    const cites = tone === 'green' ? ((info && info.cites) || []).filter((c) => CITED[c.kind]) : [];
    if (cites.length) {
      const links = div('acts');
      links.append(...cites.map((cite) => btn(`${CITED[cite.kind]} ↗`, 'Open it in jobwatch', () => tell({ type: 'openSource', cite }))));
      card.append(links);
    }
    card.append(acts);
    pop.append(card);
    tag.append(words, pop);
    root.append(style, tag);
    document.body.append(host);
    // the person's own change (not a click into the box to read it; a Yes/No button has only its click)
    const edited = (e) => { if (e.isTrusted) unmark(m.id, 'edited'); };
    const on = [...new Set([target, ...reg.els])];
    const types = kind === 'buttons' ? ['click'] : ['input', 'change'];
    for (const n of on) for (const t of types) n.addEventListener(t, edited, true);
    m.host = host;
    m.root = root;
    m.tag = tag;
    m.why = why;
    m.off =() => { for (const n of on) for (const t of types) n.removeEventListener(t, edited, true); };
    target.style.outline = TONES[tone].line;
    target.style.outlineOffset = '2px';
    marks.set(id, m);
    if (marks.size === 1) { window.addEventListener('scroll', placeAll, true); window.addEventListener('resize', placeAll); }
    placeMarks();
    placeAll(); // again once the page has settled (it may answer a fill by drawing more)
  }

  /** Bring a field into view and flash its outline, for the panel's jump links. */
  function reveal(id) {
    const reg = registry.get(String(id).split('~')[0]);
    if (!reg) return false;
    const target = markTarget(reg.els, reg.els.length > 1 ? 'radio' : '');
    target.scrollIntoView({ block: 'center', behavior: 'smooth' });
    const was = [target.style.boxShadow, target.style.transition];
    target.style.transition = 'box-shadow .3s';
    const marked = [...marks.values()].find((m) => m.target === target);
    target.style.boxShadow = `0 0 0 4px ${marked ? TONES[marked.tone].flash : 'rgba(124,92,255,.45)'}`;
    setTimeout(() => { target.style.boxShadow = was[0]; target.style.transition = was[1]; }, 1600);
    return true;
  }

  Object.assign(P, { marks, holds, unmark, mark, reveal });
})();
