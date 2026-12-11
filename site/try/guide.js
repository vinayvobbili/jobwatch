/**
 * The try page's guided story: a light on one thing at a time, a caption card beside it (what to click, why it
 * matters), Back and Next, a progress bar, Explore on my own, Restart. The steps are in guide-steps.js; the demo they
 * walk through is try.js's. Keys: right and left arrows step, Esc leaves the story. Nothing is stored or sent.
 */
(function () {
  'use strict';
  const STEPS = globalThis.TRY_GUIDE;
  const T = () => globalThis.JWTry;
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (id) => document.getElementById(id);

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (k in el && !k.includes('-')) el[k] = v;
      else el.setAttribute(k, v);
    }
    el.append(...kids.flat(Infinity).filter((k) => k != null && k !== false));
    return el;
  }

  // ---- the parts on screen -----------------------------------------------------------------------------------------

  const ring = h('div', { id: 'guide-ring', 'aria-hidden': 'true', hidden: true });
  const pipBox = h('div', { className: 'gpip' });
  const count = h('span', { id: 'guide-count', className: 'gcount' });
  const bar = h('i', {});
  const title = h('h2', { id: 'guide-title' });
  const body = h('div', { id: 'guide-body', className: 'gbody' });
  const back = h('button', { id: 'guide-back', className: 'ghost', textContent: '← Back', onclick: () => go(at - 1, true) });
  const next = h('button', { id: 'guide-next', className: 'go', onclick: () => onNext() });
  const card = h('section', { id: 'guide', className: 'guide', role: 'dialog', 'aria-modal': 'false', 'aria-labelledby': 'guide-title', hidden: true },
    h('div', { className: 'ghead' }, pipBox, h('div', { className: 'gprog' }, count, h('span', { className: 'gbar', 'aria-hidden': 'true' }, bar)),
      h('button', { id: 'guide-skip', className: 'link', title: 'Close the story and explore on your own (Esc)', textContent: 'Explore on my own ✕', onclick: () => close() })),
    h('div', { 'aria-live': 'polite' }, title, body),
    h('div', { className: 'gfoot' }, back,
      h('button', { id: 'guide-restart', className: 'link', title: 'Start the demo and the story again', textContent: '↺ Restart', onclick: () => restart() }), next));
  const resume = h('button', { id: 'guide-open', className: 'go guide-open', hidden: true, textContent: '🧭 Guided tour', onclick: () => open() });
  document.body.append(ring, card, resume);

  // ---- state -------------------------------------------------------------------------------------------------------

  let at = 0;
  let active = false;
  let since = 0;       // when Next pressed this step's action, for the seconds on the button
  let doneAtEntry = false;
  let shown = null;    // the element the entry scroll was done for
  let advancing = 0;
  let focusBack = false; // Next pressed the step's action from the card: focus comes back there

  const step = () => STEPS[at];
  const done = (st) => { try { return !!(st.done && st.done()); } catch { return false; } };
  const target = (st) => { try { return st.target() || null; } catch { return null; } };
  /** Whether Next can press the step's action now: its `ready`, else its target being there. */
  const ready = (st) => { try { return st.ready ? !!st.ready() : !!target(st); } catch { return false; } };

  function open() {
    active = true;
    card.hidden = false;
    resume.hidden = true;
    document.body.classList.add('guiding');
    go(at, true);
  }

  function close() {
    active = false;
    card.hidden = true;
    ring.hidden = true;
    resume.hidden = false;
    document.body.classList.remove('guiding');
    resume.focus();
  }

  function restart() {
    T().restart();
    at = 0;
    open();
  }

  function go(i, focus) {
    clearTimeout(advancing);
    at = Math.max(0, Math.min(STEPS.length - 1, i));
    since = 0;
    focusBack = false;
    shown = null;
    doneAtEntry = done(step());
    draw();
    place();
    if (focus) next.focus({ preventScroll: true });
  }

  function onNext() {
    const st = step();
    if (next.getAttribute('aria-disabled') === 'true') return;
    if (st.act && !done(st)) {
      if (!ready(st) || since) return;
      since = Date.now();
      focusBack = card.contains(document.activeElement); // the page or a frame may take focus as it acts
      st.act();
      draw();
      if (focusBack) next.focus({ preventScroll: true });
      return;
    }
    if (at === STEPS.length - 1) return close();
    go(at + 1, true);
  }

  // ---- the caption -------------------------------------------------------------------------------------------------

  function draw() {
    const st = step();
    const n = STEPS.length;
    const ok = done(st);
    card.dataset.step = st.id;
    card.dataset.done = String(ok);
    pipBox.replaceChildren(globalThis.JWPip.mascot(st.mood, 46));
    count.textContent = `Step ${at + 1} of ${n}`;
    bar.style.width = `${((at + 1) / n) * 100}%`;
    title.textContent = st.title;
    const lines = [];
    if (st.text) lines.push(h('p', { textContent: st.text }));
    if (st.click) {
      lines.push(h('p', { className: `gdo${ok ? ' ok' : ''}` }, ok ? '✓ Done: ' : '👉 Click ', h('b', { textContent: st.click }), ok ? '' : ` ${st.where}`,
        ok ? '' : h('span', { className: 'gor', textContent: st.own ? '. This one is yours to press.' : ', or press Next.' })));
    } else if (st.act) {
      lines.push(h('p', { className: `gdo${ok ? ' ok' : ''}` }, ok ? '✓ Done: the answer is yours now.' : h('span', {}, '👉 Edit the ', h('b', { textContent: 'years' }), ' answer, or press Next.')));
    }
    lines.push(h('p', { className: 'gwhy' }, h('span', { className: 'gwhy-ico', 'aria-hidden': 'true', textContent: '💡' }), h('span', {}, h('b', { textContent: 'Why it matters: ' }), st.why)));
    body.replaceChildren(...lines);
    back.disabled = at === 0;
    const pending = (st.act || st.own) && !ok;
    next.classList.toggle('busy', !!(pending && since));
    // aria-disabled, not disabled: a disabled button drops the keyboard's focus
    next.setAttribute('aria-disabled', String(!!(pending && (since || st.own || !ready(st)))));
    if (pending && since) {
      next.replaceChildren(h('span', { className: 'gspin', 'aria-hidden': 'true' }), h('span', { className: 'gsec', textContent: `${Math.floor((Date.now() - since) / 1000)}s` }));
      next.setAttribute('aria-label', 'Working');
    } else {
      next.removeAttribute('aria-label');
      next.textContent = at === STEPS.length - 1 ? 'Finish ✓' : pending ? (st.own ? 'Your click…' : ready(st) ? 'Do it for me →' : 'Getting it ready…') : 'Next →';
    }
  }

  // ---- the light and where the card goes -----------------------------------------------------------------------------

  /** The target's box in this page's coordinates, clipped to its frame when it sits in one. */
  function box(el) {
    let r = el.getBoundingClientRect();
    const view = el.ownerDocument.defaultView;
    if (view !== window && view.frameElement) {
      const f = view.frameElement.getBoundingClientRect();
      const left = Math.max(f.left, f.left + r.left), top = Math.max(f.top, f.top + r.top);
      const right = Math.min(f.right, f.left + r.right), bottom = Math.min(f.bottom, f.top + r.bottom);
      r = { left, top, right: Math.max(left, right), bottom: Math.max(top, bottom) };
    }
    return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.right - r.left, height: r.bottom - r.top };
  }

  /** Bring a target into view once, as the step opens: inside its own frame first, then the page around it. */
  function bringIn(el) {
    const view = el.ownerDocument.defaultView;
    const behavior = calm ? 'auto' : 'smooth';
    if (view !== window) {
      for (let p = el.parentElement; p; p = p.parentElement) {
        const st = view.getComputedStyle(p);
        if (/(auto|scroll)/.test(st.overflowY) && p.scrollHeight > p.clientHeight) {
          const r = el.getBoundingClientRect(), pr = p.getBoundingClientRect();
          if (r.top < pr.top || r.bottom > pr.bottom) p.scrollTo({ top: p.scrollTop + r.top - pr.top - (pr.height - r.height) / 2, behavior });
          break;
        }
      }
      el.scrollIntoView({ behavior }); // the form frame's stub.js scrolls only its own window
      const b = $('form-frame').closest('.browser').getBoundingClientRect();
      if (b.top < 60 || b.bottom > innerHeight) window.scrollTo({ top: scrollY + b.top - 64, behavior });
      return;
    }
    const r = el.getBoundingClientRect();
    if (r.top < 64 || r.bottom > innerHeight - 16) {
      const room = innerHeight - 80;
      window.scrollTo({ top: scrollY + r.top - (r.height < room ? 64 + (room - r.height) / 3 : 64), behavior });
    }
  }

  function place() {
    if (!active) return;
    const st = step();
    const el = target(st);
    const gap = 14, pad = 12, W = card.offsetWidth, H = card.offsetHeight;
    if (!el || (el.offsetParent === null && el.tagName !== 'BODY' && getComputedStyle(el).position !== 'fixed')) {
      ring.hidden = true;
      card.style.left = `${(innerWidth - W) / 2}px`;
      card.style.top = `${Math.max(70, innerHeight - H - 24)}px`;
      return;
    }
    if (shown !== el) { shown = el; bringIn(el); }
    const r = box(el);
    ring.hidden = r.width < 2 || r.height < 2;
    Object.assign(ring.style, { left: `${r.left - 6}px`, top: `${r.top - 6}px`, width: `${r.width + 12}px`, height: `${r.height + 12}px` });
    // beside the light where it fits whole: right, left, below, above; else the corner of the view farthest from it
    const fits = (x, y) => x >= pad && y >= 64 && x + W <= innerWidth - pad && y + H <= innerHeight - pad;
    const midY = Math.min(Math.max(64, r.top + r.height / 2 - H / 2), innerHeight - H - pad);
    const midX = Math.min(Math.max(pad, r.left + r.width / 2 - W / 2), innerWidth - W - pad);
    const sides = { right: [r.right + gap, midY], left: [r.left - gap - W, midY], below: [midX, r.bottom + gap], above: [midX, r.top - gap - H] };
    const spots = [sides[st.side], sides.right, sides.left, sides.below, sides.above].filter(Boolean); // a step's `side` first
    let spot = spots.find(([x, y]) => fits(x, y));
    if (!spot) {
      const cx = r.left + r.width / 2 > innerWidth / 2 ? pad : innerWidth - W - pad;
      const cy = r.top + r.height / 2 > innerHeight / 2 ? 72 : innerHeight - H - pad;
      spot = [cx, cy];
    }
    card.style.left = `${Math.round(spot[0])}px`;
    card.style.top = `${Math.round(spot[1])}px`;
  }

  // ---- watching the demo -------------------------------------------------------------------------------------------

  let lastDone = null;
  let lastSec = -1;
  let lastFound = null;
  function tick() {
    if (active) {
      const st = step();
      const ok = done(st);
      if (ok) since = 0;
      const sec = since ? Math.floor((Date.now() - since) / 1000) : -1;
      const found = ready(st);
      if (ok !== lastDone || sec !== lastSec || found !== lastFound) draw();
      lastSec = sec;
      lastFound = found;
      if (ok && !doneAtEntry && st.auto && !advancing) {
        const from = at;
        const keep = focusBack || card.contains(document.activeElement);
        advancing = setTimeout(() => { advancing = 0; if (active && at === from) go(at + 1, keep); }, calm ? 0 : 700);
      }
      lastDone = ok;
      place();
    }
    requestAnimationFrame(tick);
  }

  addEventListener('keydown', (e) => {
    if (!active || e.altKey || e.ctrlKey || e.metaKey) return;
    const tag = (document.activeElement && document.activeElement.tagName) || '';
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(tag) || (document.activeElement && document.activeElement.isContentEditable)) return;
    if (e.key === 'Escape') { e.preventDefault(); close(); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); onNext(); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); if (at > 0) go(at - 1, true); }
  });

  // the header's Replay restarts the story too, when it is open
  $('replay').addEventListener('click', () => { if (active) { at = 0; go(0, false); } });
  $('replay-end').addEventListener('click', () => { at = 0; open(); });

  globalThis.JWGuide = { open, close, restart, step: () => step().id };
  open();
  requestAnimationFrame(tick);
})();
