/*
 * Behaviour the demo forms share, so they act like the real boards the extension meets: inputs that ignore a
 * plain `.value =` (React's value tracker), react-select style dropdowns, Yes/No buttons, drop zones, and a
 * submit that checks required fields and counts itself. window.__state / __submits are what the tests read.
 */
window.__state = {};
window.__submits = 0;

// Controlled inputs: a value set the plain way doesn't count, only a real input event does.
document.querySelectorAll('[data-controlled]').forEach((el) => {
  const proto = Object.getPrototypeOf(el);
  const native = Object.getOwnPropertyDescriptor(proto, 'value');
  let tracked = el.value;
  Object.defineProperty(el, 'value', {
    configurable: true,
    get: () => native.get.call(el),
    set: (v) => { tracked = String(v); native.set.call(el, v); },
  });
  el.addEventListener('input', () => {
    const now = native.get.call(el);
    if (now !== tracked) { tracked = now; window.__state[el.name || el.id] = now; }
  });
});

// react-select look-alike: the menu is built on mousedown or ArrowDown, an option is chosen on click. With
// data-search (Greenhouse's School): the list named there is searched as a server would, a moment after each key, the
// menu saying "Loading..." meanwhile; opened with nothing typed it shows only the first 100 entries.
document.querySelectorAll('.select__control').forEach((control) => {
  const input = control.querySelector('input');
  const search = input.dataset.search ? window[input.dataset.search] : null;
  const options = (input.dataset.options || '').split('|');
  const holder = control.querySelector('.select__value-container');
  let menu = null;
  const close = () => { if (menu) menu.remove(); menu = null; input.setAttribute('aria-expanded', 'false'); };
  const open = () => {
    if (menu) return;
    menu = document.createElement('div');
    menu.className = 'select__menu';
    menu.setAttribute('role', 'listbox');
    menu.id = `${input.id}-listbox`;
    input.setAttribute('aria-controls', menu.id);
    input.setAttribute('aria-expanded', 'true');
    let asked = 0;
    const notice = (kind, text) => {
      const n = document.createElement('div');
      n.className = `select__menu-notice select__menu-notice--${kind}`;
      n.textContent = text;
      menu.replaceChildren(n);
    };
    const draw = () => {
      const typed = input.value.toLowerCase();
      if (search) {
        const mine = ++asked;
        notice('loading', 'Loading...');
        setTimeout(() => {
          if (mine !== asked || !menu) return;
          const found = search.filter((o) => o.toLowerCase().includes(typed)).slice(0, 100);
          if (!found.length) return notice('no-options', 'No options');
          list(found);
        }, 250);
        return;
      }
      list(options.filter((o) => o.toLowerCase().includes(typed)));
    };
    const list = (shown) => {
      menu.innerHTML = '';
      shown.forEach((o) => {
        const opt = document.createElement('div');
        opt.className = 'select__option';
        opt.setAttribute('role', 'option');
        opt.textContent = o;
        opt.addEventListener('click', () => {
          holder.querySelectorAll('.select__placeholder, .select__single-value').forEach((n) => n.remove());
          const v = document.createElement('div');
          v.className = 'select__single-value';
          v.textContent = o;
          holder.prepend(v);
          window.__state[input.id] = o;
          const required = control.parentElement.querySelector('.select__required'); // react-select keeps it in step
          if (required) required.value = o;
          input.value = '';
          close();
        });
        menu.append(opt);
      });
    };
    draw();
    input.addEventListener('input', draw);
    control.after(menu);
  };
  control.addEventListener('mousedown', (e) => { e.preventDefault(); input.focus(); menu ? close() : open(); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') open();
    if (e.key === 'Escape') close();
  });
});

// Ashby's Yes/No buttons
document.querySelectorAll('._yesno_').forEach((box) => {
  // like Ashby's, they carry no type (so a form would submit them) and the page stops that itself
  box.querySelectorAll('button').forEach((b) => b.addEventListener('click', (e) => {
    e.preventDefault();
    box.querySelectorAll('button').forEach((n) => { n.classList.remove('_active_'); n.setAttribute('aria-pressed', 'false'); });
    b.classList.add('_active_');
    b.setAttribute('aria-pressed', 'true');
    window.__state[box.dataset.name] = b.textContent.trim();
  }));
});

// Resume drop zones
document.querySelectorAll('.drop-zone').forEach((zone) => {
  const input = zone.querySelector('input[type="file"]');
  const show = (f) => { zone.querySelector('.file-name').textContent = f.name; window.__state.resume = f.name; };
  input.addEventListener('change', () => input.files[0] && show(input.files[0]));
  zone.addEventListener('dragover', (e) => e.preventDefault());
  zone.addEventListener('drop', (e) => {
    e.preventDefault();
    window.__state.dropped = true;
    if (e.dataTransfer.files[0]) show(e.dataTransfer.files[0]);
  });
});

// Submit: required fields first, then a thank-you (inline, or a page of its own when data-thanks says).
document.addEventListener('submit', (e) => {
  e.preventDefault();
  const form = e.target;
  let bad = false;
  form.querySelectorAll('.field-error').forEach((n) => n.remove());
  form.querySelectorAll('[aria-invalid]').forEach((n) => n.removeAttribute('aria-invalid'));
  form.querySelectorAll('[required]').forEach((el) => {
    if (el.type === 'file' || el.type === 'checkbox') return;
    const empty = el.type === 'radio' ? !form.querySelector(`[name="${el.name}"]:checked`) : !el.value.trim();
    if (!empty) return;
    bad = true;
    el.setAttribute('aria-invalid', 'true');
    const msg = document.createElement('div');
    msg.className = 'field-error';
    msg.textContent = 'This field is required';
    el.after(msg);
  });
  if (bad) return;
  window.__submits++;
  // window.__thanksDelay (ms): the demo video sets it, so the panel's "answers saved" message can be read first.
  setTimeout(() => {
    if (form.dataset.thanks) location.href = form.dataset.thanks;
    else document.querySelector('.confirmation').hidden = false;
  }, window.__thanksDelay || 0);
});
