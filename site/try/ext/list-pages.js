/* Copied from chrome-extension/list-pages.js by scripts/try_demo.py build: don't edit here. */
/**
 * The "Pages to read" box for "Read the jobs on this list", shared by the side panel's list card and the options page so
 * the two show and save the same number. The number lives in chrome.storage.local "listPages" (background.js reads it
 * from there). What was stored is shown clamped (JW.clampListPages), so a value from before the cap changed is seen,
 * not silently kept.
 */
globalThis.JWListPages = (() => {
  const JW = globalThis.JW;

  /** The number box, with its note: { input, note, load }. `load()` shows what is stored (not while the box is being typed in). */
  function field(id) {
    const input = document.createElement('input');
    Object.assign(input, { id, type: 'number', min: '1', max: String(JW.LIST_PAGES_MAX), step: '1', value: String(JW.LIST_PAGES_DEFAULT),
      title: `Pages read from a list: 1 to ${JW.LIST_PAGES_MAX}. Lists are sorted by relevance, and a long read can trigger the site's bot check.` });
    const note = document.createElement('div');
    Object.assign(note, { id: `${id}-note`, className: 'list-pages-note', hidden: true });
    note.setAttribute('role', 'status');
    input.addEventListener('input', () => { note.hidden = true; }); // the next edit clears it
    input.addEventListener('change', () => {
      const { pages, note: why } = JW.checkListPages(input.value);
      input.value = String(pages);
      note.textContent = why;
      note.hidden = !why;
      chrome.storage.local.set({ listPages: pages });
    });
    const load = async () => {
      const { listPages } = await chrome.storage.local.get('listPages');
      if (document.activeElement !== input) input.value = String(JW.clampListPages(listPages));
    };
    return { input, note, load };
  }

  return { field };
})();
