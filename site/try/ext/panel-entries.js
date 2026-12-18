/* Copied from chrome-extension/panel-entries.js by scripts/try_demo.py build: don't edit here. */
/**
 * The side panel's note on the entries jobwatch added with the page's Add Another (grow-entries.js): how many, and each
 * one's row, so the person sees what was pressed. Undoing one is the page's own trash icon: jobwatch never deletes.
 */
globalThis.JWEntries = (() => {
  const el = (tag, props, ...kids) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...kids.filter(Boolean));
    return node;
  };

  const KINDS = { work: 'Work Experience', education: 'Education', cert: 'Certification' }; // grow-entries.js's sections

  /** One line for an entry: "Work Experience 2: Site Reliability Engineer, Globex (6 of 6 boxes filled; From, To need
   * you)": a required box left empty is said here too, never hidden behind a full count. */
  function line(e) {
    const who = [e.title, e.company].filter(Boolean).join(', ');
    const open = (e.open || []).length ? `; ${e.open.join(', ')} need${e.open.length === 1 ? 's' : ''} you` : '';
    if (e.empty) return `${KINDS[e.kind] || 'Work Experience'} ${e.n}: ${e.empty}`; // added, then nothing on file fit it
    return `${KINDS[e.kind] || 'Work Experience'} ${e.n}${who ? `: ${who}` : ''} (${e.filled} of ${e.of} boxes filled${open})`;
  }

  /** The card, or null when nothing was added and nothing stopped it. `notInList`: certifications on file the form's
   * list has no entry for, so none was added for them. */
  function card({ added = [], stopped = '', notInList = [] } = {}) {
    if (!added.length && !stopped && !notInList.length) return null;
    return el('section', { id: 'added-entries', className: 'meta' },
      added.length ? el('div', { className: 'q', textContent: `Added ${added.length} ${added.length === 1 ? 'entry' : 'entries'} with the page's Add Another` }) : null,
      added.length ? el('ul', {}, ...added.map((e) => el('li', { textContent: line(e) }))) : null,
      notInList.length ? el('div', { className: 'meta', textContent: `Not in this form's certification list, so no entry for: ${notInList.map((c) => c.name).join('; ')}.` }) : null,
      added.length ? el('div', { className: 'meta', textContent: "To take one out, use the page's own trash icon: jobwatch never deletes." }) : null,
      stopped ? el('div', { className: 'meta warnline', textContent: `Stopped adding entries: ${stopped}` }) : null);
  }

  return { card, line };
})();
