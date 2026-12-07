// What a person sees asked on an application form, counted without the extension's own code (form_audit.py).
// One entry per question: a group of radio buttons or checkboxes is one question, so is a Yes/No button pair, a split
// date is counted per box (the census is the plain reading; the extension may join them). Evaluated in every frame.
// Returns [{question, kind, required, options, value}]: the choice questions first, then the boxes.
() => {
  const clean = (s) => String(s || '').replace(/\s+/g, ' ').trim();
  const shown = (el) => {
    if (!el || !el.isConnected || !el.getClientRects().length) return false;
    const s = getComputedStyle(el);
    return s.visibility !== 'hidden' && s.display !== 'none';
  };
  const byIds = (ids) => clean(String(ids || '').split(/\s+/).map((i) => document.getElementById(i)).filter(Boolean).map((n) => n.textContent).join(' '));
  const CONTROL = 'input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=image]):not([type=reset]), select, textarea';
  const textWithout = (el) => {
    const c = el.cloneNode(true);
    c.querySelectorAll(`${CONTROL}, [role=listbox], [role=option], ul, [hidden], [aria-hidden=true]`).forEach((x) => x.remove());
    return clean(c.textContent);
  };
  const labelOf = (el) => {
    if (el.getAttribute('aria-labelledby')) {
      const t = byIds(el.getAttribute('aria-labelledby'));
      if (t) return t;
    }
    for (const l of el.labels || []) if (textWithout(l)) return textWithout(l);
    const wrap = el.closest('label');
    if (wrap && textWithout(wrap)) return textWithout(wrap);
    if (el.getAttribute('aria-label')) return clean(el.getAttribute('aria-label'));
    // the nearest text before it, inside a box that holds no other question
    for (let box = el.parentElement, i = 0; box && i < 5; box = box.parentElement, i++) {
      const controls = [...box.querySelectorAll(CONTROL)].filter((n) => n !== el && (shown(n) || n.type === 'file'));
      if (controls.length) break;
      const t = textWithout(box);
      if (t) return t.slice(0, 300);
    }
    return clean(el.getAttribute('placeholder') || el.name || el.id);
  };
  const choiceLabel = (el) => {
    for (const l of el.labels || []) if (textWithout(l)) return textWithout(l);
    const wrap = el.closest('label');
    if (wrap && textWithout(wrap)) return textWithout(wrap);
    return clean(el.getAttribute('aria-label') || (el.nextSibling && el.nextSibling.textContent) || el.value);
  };
  const STAR = /[*✱]|\(required\)|\brequired\b/i;
  const markedRequired = (els, box, label) => els.some((e) => e.required || e.getAttribute('aria-required') === 'true') ||
    !!(box && (box.getAttribute('aria-required') === 'true' || box.closest('[aria-required=true]'))) || STAR.test(label);

  const out = [];
  const used = new Set();
  const add = (q) => out.push({ ...q, question: q.question.replace(/[*✱]/g, '').replace(/\s*\(?required\)?\s*$/i, '').trim().slice(0, 300) });

  // choices: a fieldset or role=group/radiogroup holding them, else the largest box above that holds only choices
  const choiceShown = (el) => shown(el) || [...(el.labels || [])].some(shown) || shown(el.closest('label')) ||
    shown(el.parentElement && el.parentElement.closest('[role=radio], [role=checkbox], [role=switch]'));
  const choices = [...document.querySelectorAll('input[type=radio], input[type=checkbox]')].filter((el) => !el.disabled && choiceShown(el));
  for (const el of choices) {
    if (used.has(el)) continue;
    let box = el.closest('fieldset, [role=group], [role=radiogroup]');
    if (!box) {
      for (let up = el.parentElement, i = 0; up && i < 6 && up !== document.body; up = up.parentElement, i++) {
        const inside = [...up.querySelectorAll(CONTROL)].filter((n) => shown(n) || choices.includes(n));
        if (inside.some((n) => !choices.includes(n) || n.type !== el.type)) break;
        box = up;
      }
    }
    let group = box ? choices.filter((n) => box.contains(n) && n.type === el.type && !used.has(n)) : [el];
    if (el.type === 'radio' && el.name) { // two radio groups in one box: keep to this one's name
      const named = group.filter((n) => n.name === el.name);
      if (named.length > 1) group = named;
    }
    group.forEach((n) => used.add(n));
    const options = group.map(choiceLabel);
    let question = '';
    if (box) {
      const legend = box.querySelector(':scope > legend');
      question = (legend && textWithout(legend)) || byIds(box.getAttribute('aria-labelledby')) || clean(box.getAttribute('aria-label') || '');
      if (!question && group.length > 1) { // the box's text that is not an option's
        let t = textWithout(box);
        for (const o of options) t = t.replace(o, ' ');
        question = clean(t);
      }
      if (!question) { // the text just before the box
        for (let up = box, i = 0; up && !question && i < 3; up = up.parentElement, i++) {
          for (let n = up.previousElementSibling; n && !question; n = n.previousElementSibling) {
            if (n.querySelector(CONTROL)) break;
            question = textWithout(n);
          }
        }
      }
    }
    if (group.length === 1) question = question && question !== options[0] ? `${question}: ${options[0]}` : options[0] || labelOf(el);
    add({ question: question || options.join(' / '), kind: group.length === 1 ? 'checkbox' : el.type === 'radio' ? 'radio' : 'checkboxes',
      required: markedRequired(group, box, question), options: group.length > 1 ? options : [],
      // a drawn box (Workable's role="radio") says what is chosen; its hidden input's own checked can lag behind
      value: group.filter((n) => {
        const drawn = n.parentElement && n.parentElement.closest('[role=radio], [role=checkbox]');
        return drawn ? drawn.getAttribute('aria-checked') === 'true' : n.checked;
      }).map(choiceLabel).join(', ') });
  }

  // radio groups and yes/no pairs drawn without inputs
  for (const g of document.querySelectorAll('[role=radiogroup]')) {
    if (g.querySelector('input[type=radio]')) continue;
    const radios = [...g.querySelectorAll('[role=radio]')].filter(shown);
    if (radios.length < 2) continue;
    radios.forEach((n) => used.add(n));
    const question = byIds(g.getAttribute('aria-labelledby')) || clean(g.getAttribute('aria-label') || '') || labelOf(radios[0]);
    const on = radios.find((n) => n.getAttribute('aria-checked') === 'true');
    add({ question, kind: 'buttons', required: markedRequired(radios, g, question), options: radios.map((n) => clean(n.textContent)), value: on ? clean(on.textContent) : '' });
  }
  const pairs = new Set();
  for (const b of document.querySelectorAll('button')) {
    const p = b.parentElement;
    if (!p || pairs.has(p) || !shown(b)) continue;
    const btns = [...p.children].filter((n) => n.tagName === 'BUTTON');
    const texts = btns.map((n) => clean(n.textContent).toLowerCase());
    if (btns.length !== 2 || !texts.includes('yes') || !texts.includes('no')) continue;
    pairs.add(p);
    let question = '';
    for (let up = p, i = 0; up && !question && i < 4; up = up.parentElement, i++) {
      for (let n = up.previousElementSibling; n && !question; n = n.previousElementSibling) question = textWithout(n);
    }
    const on = btns.find((n) => n.getAttribute('aria-pressed') === 'true' || /active|selected|checked/i.test(n.className));
    add({ question, kind: 'buttons', required: STAR.test(question), options: btns.map((n) => clean(n.textContent)), value: on ? clean(on.textContent) : '' });
  }

  // one box each: text, essays, dropdowns, typeaheads and files
  for (const el of document.querySelectorAll(`${CONTROL}, [role=combobox]`)) {
    if (used.has(el) || el.disabled || /^(radio|checkbox)$/.test(el.type)) continue;
    if (/captcha|honeypot|recaptcha/i.test(`${el.name} ${el.id} ${el.className}`)) continue;
    const file = el.type === 'file';
    if (file ? !(shown(el) || shown(el.parentElement) || shown(el.closest('label, [class*=upload i], [class*=drop i]'))) : !shown(el)) continue;
    const combo = el.getAttribute('role') === 'combobox';
    if (!combo && el.tagName === 'INPUT' && el.closest('[role=combobox]')) continue; // the search box of a typeahead
    // a stand-in a dropdown keeps for the browser's own required check (react-select's): nobody types in it
    if (!file && (el.getAttribute('aria-hidden') === 'true' || (el.tabIndex < 0 && Number(getComputedStyle(el).opacity) === 0))) continue;
    const question = labelOf(el);
    let value = el.value || '';
    let options = [];
    if (el.tagName === 'SELECT') {
      options = [...el.options].map((o) => clean(o.textContent));
      const sel = el.selectedOptions[0];
      value = sel && sel.value !== '' ? clean(sel.textContent) : '';
    } else if (combo) {
      let v = null; // the chosen option's text, a few levels up (react-select draws it beside its input's box)
      for (let up = el.parentElement, i = 0; up && !v && i < 5; up = up.parentElement, i++) {
        v = up.querySelector('[class*=single-value i], [class*=singleValue i], [class*=multi-value__label i]');
      }
      value = (v && clean(v.textContent)) || (el.tagName === 'INPUT' ? el.value : clean(el.textContent));
      if (/^(select|choose|start typing)\b/i.test(value)) value = '';
    } else if (file) {
      value = [...(el.files || [])].map((f) => f.name).join(', ');
    }
    const box = el.closest('fieldset, [class*=field i], [class*=question i]');
    const boxLabel = box ? box.querySelector('label, legend') : null;
    add({ question, kind: file ? 'file' : combo ? 'combobox' : el.tagName === 'SELECT' ? 'select' : el.tagName === 'TEXTAREA' ? 'textarea' : 'text',
      required: markedRequired([el], el, question) || (!!boxLabel && STAR.test(boxLabel.textContent || '') && box.querySelectorAll(CONTROL).length === 1),
      options, value: clean(value) });
  }
  return out;
}
