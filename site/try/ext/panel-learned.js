/* Copied from chrome-extension/panel-learned.js by scripts/try_demo.py build: don't edit here. */
/**
 * The side panel's "Learned from you (N)" section: what the person typed or chose by hand for this application, each
 * with what it replaced, to review. Edit changes what later forms are offered; "Don't reuse" (with Undo) offers it no
 * more; neither rewrites what was sent with the application (jobwatch keeps that apart, see learnedanswers.py).
 *
 * It shows as soon as something was learned, folded until the application shows as recorded. sidepanel.js says which
 * tab is followed; the list comes from jobwatch through the service worker (learn-keep.js).
 */
globalThis.JWLearned = (() => {
  let tabId = null;
  let data = null; // {job, sent, items} of the followed tab
  let asked = 0; // the latest read: an earlier one that answers late is dropped
  let open = false;
  let wasRecorded = false;
  let editing = null; // {question, text} while a row's answer is being written
  let busy = false;
  let failed = null; // {question, error}: said on its row until the next press

  const el = (tag, props, ...kids) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...kids.flat().filter(Boolean));
    return node;
  };
  const box = () => document.getElementById('learned');
  const ask = (msg) => chrome.runtime.sendMessage(msg).then((r) => r || null, () => null);

  const WHAT = { new: 'New', changed: 'Changed', same: 'Same as before' };

  /** What the answer replaced, in words; '' for a new one and one that is the same as before. */
  function replaced(item) {
    if (item.status !== 'changed' || !item.before) return '';
    if (item.before.from === 'field') return 'Was in the field';
    return item.before.company ? `Your earlier answer (${item.before.company})` : 'Your earlier answer';
  }

  async function act(item, action, answer) {
    if (busy) return;
    busy = true;
    failed = null;
    draw();
    const got = await ask({ type: 'learnedAct', tabId, key: data.job.key, question: item.question, action, answer });
    busy = false;
    if (got && got.ok !== false && got.items) {
      data = got;
      editing = null;
    } else {
      failed = { question: item.question, error: (got && got.error) || "jobwatch didn't answer: is it running?" };
    }
    draw();
  }

  function button(className, textContent, title, onclick) {
    return el('button', { type: 'button', className, textContent, title, onclick, disabled: busy });
  }

  function editor(item) {
    const input = el('textarea', { className: 'lr-input', value: editing.text, rows: Math.min(8, Math.max(2, Math.ceil(editing.text.length / 40))), disabled: busy });
    input.setAttribute('aria-label', `Answer to reuse for: ${item.question}`);
    input.addEventListener('input', () => { editing.text = input.value; });
    const cancel = () => { editing = null; failed = null; draw(); };
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') cancel();
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) act(item, 'edit', input.value);
    });
    return el('div', { className: 'lr-edit' }, input,
      el('div', { className: 'lr-acts' }, button('lr-btn lr-save', 'Save', 'Offer this answer from now on', () => act(item, 'edit', input.value)),
        button('lr-btn', 'Cancel', 'Leave it as it was', cancel)));
  }

  function row(item) {
    const was = replaced(item);
    const mine = editing && editing.question === item.question;
    const answer = el('div', { className: 'lr-answer', textContent: item.answer, title: 'Press to see all of it' });
    answer.addEventListener('click', () => answer.classList.toggle('all'));
    return el('li', { className: `lr-row${item.off ? ' off' : ''}` },
      el('div', { className: 'lr-q', textContent: item.question }),
      el('div', { className: 'lr-tags' },
        el('span', { className: `lr-tag ${item.status}`, textContent: WHAT[item.status] }),
        item.edited ? el('span', { className: 'lr-tag edited', textContent: 'Edited' }) : null,
        item.off ? el('span', { className: 'lr-tag never', textContent: 'Not reused' }) : null),
      mine ? editor(item) : answer,
      was ? el('div', { className: 'lr-was' }, el('b', { textContent: `${was}: ` }), item.before.answer) : null,
      item.sent ? el('div', { className: 'lr-was' }, el('b', { textContent: 'Sent with this application: ' }), item.sent) : null,
      failed && failed.question === item.question ? el('div', { className: 'lr-error', role: 'alert', textContent: failed.error }) : null,
      mine ? null : el('div', { className: 'lr-acts' },
        item.off
          ? button('lr-btn lr-undo', 'Undo', 'Offer it on later forms again', () => act(item, 'undo'))
          : [button('lr-btn lr-change', 'Edit', 'Change what later forms are offered', () => {
            editing = { question: item.question, text: item.answer };
            failed = null;
            draw();
            box().querySelector('.lr-input')?.focus();
          }), button('lr-btn lr-forget', "Don't reuse", 'Never offer this answer on a later form. What you sent stays on record.', () => act(item, 'forget'))]));
  }

  function draw() {
    const node = box();
    if (!node) return;
    const items = (data && data.items) || [];
    node.hidden = !items.length;
    if (!items.length) return node.replaceChildren();
    const list = el('ul', {}, items.map(row));
    const fold = el('details', { open },
      el('summary', {}, el('span', { className: 'lr-ico', textContent: '✎', ariaHidden: 'true' }),
        el('span', { textContent: `Learned from you (${items.length})` })),
      el('div', { className: 'lr-sub', textContent: data.sent ? 'Changes here affect later forms only, never what you sent.' : 'Offered on later forms. Changes here never alter what is on this form.' }),
      list);
    fold.addEventListener('toggle', () => { open = fold.open; });
    const at = node.querySelector('ul')?.scrollTop || 0;
    node.replaceChildren(fold);
    list.scrollTop = at;
  }

  async function refresh() {
    const mine = ++asked;
    const session = globalThis.chrome?.storage?.session;
    if (!tabId || !session) return;
    const recorded = !!(await session.get(`recorded:${tabId}`))[`recorded:${tabId}`];
    const got = await ask({ type: 'learned', tabId });
    if (mine !== asked) return;
    if (recorded && !wasRecorded) open = true; // shown as recorded: opened for review
    wasRecorded = recorded;
    const next = got && got.ok !== false && got.items ? got : null; // an older jobwatch has no list: nothing shows
    const sameJob = next && data && next.job && data.job && next.job.key === data.job.key;
    if (!sameJob) { editing = null; failed = null; }
    data = next;
    if (!editing) draw(); // never draw over what is being written
  }

  globalThis.chrome?.storage?.onChanged?.addListener((changes, area) => {
    if (area === 'session' && tabId && (`learned:${tabId}` in changes || `recorded:${tabId}` in changes)) refresh();
  });
  globalThis.chrome?.tabs?.onUpdated?.addListener((id, change) => {
    if (id === tabId && change.url) refresh();
  });

  return {
    follow(id) {
      if (id !== tabId) { data = null; editing = null; failed = null; open = false; wasRecorded = false; draw(); }
      tabId = id;
      refresh();
    },
  };
})();
