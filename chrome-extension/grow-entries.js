/**
 * Add Another, once per missing role: after Fill has put the first work experience in, open one more entry for each role
 * of the profile's work history the form doesn't have yet, and fill that entry from its role (the same plan as for any
 * entry). The press itself is add-entry.js (only an Add Another button under work experience); this decides how many and
 * fills what the new entry shows, never an entry that is already there.
 *
 * `deps` (background.js gives the real ones; a test gives its own):
 *   read()   -> { items, workCount }  the form read and planned again (items as JW.buildPlan makes them, with frameId)
 *   press(frameId) -> { ok, error }   the Add Another press
 *   fill(items) -> [{ id, ok }]       Fill, for the rows given
 * Returns { added: [{ n, title, company, filled, of }], stopped } with `stopped` the reason it stopped short, or ''.
 */
(() => {
  const MAX = 10; // entries in all, however long the profile's list is

  const valueOf = (rows, key) => (rows.find((r) => r.key === `work.${key}`) || {}).value || '';

  async function grow(deps) {
    const added = [];
    let first = await deps.read();
    const cap = Math.min(first.workCount || 0, MAX);
    for (let step = 0; step < MAX; step++) {
      const entries = first.items.filter((it) => it.entry);
      const have = entries.reduce((m, it) => Math.max(m, it.entry), 0);
      if (!have) return { added, stopped: step ? 'The page shows no work experience entry.' : '' };
      if (have >= cap) return { added, stopped: '' };
      const here = entries.find((it) => it.entry === have);
      const pressed = await deps.press(here.frameId);
      if (!pressed.ok) return { added, stopped: pressed.error };
      first = await deps.read();
      const rows = first.items.filter((it) => it.entry === have + 1);
      if (!rows.length) return { added, stopped: `Pressed Add Another, but work experience ${have + 1} showed no boxes jobwatch could read.` };
      const mine = rows.filter(globalThis.JW.willFill); // what is empty and has an answer: nothing already in a box is touched
      const done = mine.length ? await deps.fill(mine) : [];
      added.push({ n: have + 1, title: valueOf(rows, 'title'), company: valueOf(rows, 'company'), filled: done.filter((r) => r.ok).length, of: mine.length });
    }
    return { added, stopped: '' };
  }

  const api = { grow, MAX };
  globalThis.JWGrow = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
