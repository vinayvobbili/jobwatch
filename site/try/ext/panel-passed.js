/* Copied from chrome-extension/panel-passed.js by scripts/try_demo.py build: don't edit here. */
/**
 * The side panel's "Not filled" card: what Fill passed over on this form, each by name with why and what the person can
 * do. The certifications on file the form's list lacks (grow-entries.js, kept by background.js per tab and address) and
 * the empty sections jobwatch adds nothing to (add-entry.js others: Languages). It stays, rescan after rescan and step
 * after step, until the person dismisses a line: reading the page again never takes one away (a certification the list
 * lacks was named once, then lost on the next read, and the person found "No Response" on the Review page).
 */
globalThis.JWPassed = (() => {
  const el = (tag, props, ...kids) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...kids.filter(Boolean));
    return node;
  };
  const quoted = (list) => list.map((t) => `"${t}"`).join(', ');

  // why a Languages or Websites section is left empty (more-entries.js says, as sectionNotes)
  const SECTION_WHY = [[/\blanguages?\b/i, 'language'], [/\bweb ?sites?\b/i, 'website']];

  /** The lines of the card: { key, name, why, todo } for each certification left out, then each section passed over. */
  function lines({ leftOut = [], otherSections = [], sectionNotes = {} } = {}) {
    const certs = leftOut.map((c) => ({
      key: `cert:${c.id || c.name}`,
      name: c.name,
      why: `Not in this form's certification list${(c.tried || []).length ? ` (searched ${quoted(c.tried)})` : ''}.` +
        (c.file ? ` Its certificate file, ${c.file}, stayed out with it.` : ''),
      todo: 'If the list calls it something else, pick it there yourself. If it isn\'t there, the form has no place for it: mention it in a cover letter or an "anything else" box.',
    }));
    const sections = otherSections.map((s) => ({
      key: `section:${s}`,
      name: s,
      why: sectionNotes[(SECTION_WHY.find(([re]) => re.test(s)) || [])[1]] || 'jobwatch adds no entries to this section.',
      todo: "Press the page's own Add if you want one on the application. It can stay empty unless the page marks it required.",
    }));
    return [...certs, ...sections];
  }

  const storeKey = (tabId) => `passedOff:${tabId}`;
  const memory = {}; // where a page without the extension's session storage (the try-it page) keeps dismissals
  const session = () => (globalThis.chrome && chrome.storage && chrome.storage.session) || {
    get: async (k) => ({ [k]: memory[k] }), set: async (o) => Object.assign(memory, o) };

  async function dismissed(tabId, url) {
    const got = (await session().get(storeKey(tabId)))[storeKey(tabId)];
    return new Set(got && got.url === url ? got.keys : []);
  }

  /** Draw the card into `box` (hidden when nothing is left to say) for the panel's form state; Dismiss keeps a line
   * out for this tab and address. */
  async function draw(box, state, tabId) {
    if (!box || !state) return;
    const tabs = globalThis.chrome && chrome.tabs && chrome.tabs.get ? chrome.tabs : null;
    const url = ((tabs && (await tabs.get(tabId).catch(() => null))) || {}).url || '';
    const off = await dismissed(tabId, url);
    const shown = lines(state).filter((l) => !off.has(l.key));
    box.hidden = !shown.length;
    const dismiss = async (key) => {
      await session().set({ [storeKey(tabId)]: { url, keys: [...off, key] } });
      draw(box, state, tabId);
    };
    box.replaceChildren(...(shown.length ? [
      el('h3', {}, el('span', { className: 'icon', textContent: '⚠', ariaHidden: 'true' }), el('span', { textContent: 'Not filled' }),
        el('span', { className: 'n', textContent: String(shown.length) })),
      el('div', { className: 'sub', textContent: 'Fill passed over these. Each stays here until you dismiss it.' }),
      el('ul', {}, ...shown.map((l) => el('li', {},
        el('div', { className: 'what' }, el('b', { textContent: l.name }),
          el('button', { className: 'small dismiss', textContent: 'Dismiss', title: `Stop showing ${l.name}`, onclick: () => dismiss(l.key) })),
        el('div', { className: 'why', textContent: l.why }),
        el('div', { className: 'todo', textContent: l.todo })))),
    ] : []));
  }

  const api = { lines, draw };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  return api;
})();
