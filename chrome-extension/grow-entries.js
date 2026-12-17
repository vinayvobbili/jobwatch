/**
 * Add Another, once per missing entry: after Fill has put the first work experience in, open one more entry for each role
 * of the profile's work history the form doesn't have yet, and fill that entry from its role (the same plan as for any
 * entry). Education the same way, but only for a person with more than one degree on file. The press itself is
 * add-entry.js (only an Add Another button under that section); this decides how many and fills what the new entry shows,
 * never an entry that is already there.
 *
 * `deps` (background.js gives the real ones; a test gives its own):
 *   read()   -> { items, workCount, eduCount }  the form read and planned again (items as JW.buildPlan makes them, with frameId)
 *   press(frameId, kind) -> { ok, error }       the Add Another press, for 'work' or 'education'
 *   fill(items) -> [{ id, ok }]                 Fill, for the rows given
 * Returns { added: [{ kind, n, title, company, filled, of, open }], tried, stopped }: `open` the questions of an entry's
 * required boxes still empty after its fill (no answer on file, or the page refused it), `tried` every row filled with its
 * read-back result, and `stopped` the reason it stopped short, or ''.
 */
(() => {
  const MAX = 10; // entries in all, however long the profile's list is
  const SECTIONS = [
    { kind: 'work', own: 'entry', want: (r) => r.workCount || 0, name: 'work experience', a: 'title', b: 'company', pre: 'work' },
    { kind: 'education', own: 'edu', want: (r) => (r.eduCount > 1 ? r.eduCount : 0), name: 'education', a: 'school', b: 'degree', pre: 'education' },
  ];

  const valueOf = (rows, pre, key) => (rows.find((r) => r.key === `${pre}.${key}`) || {}).value || '';

  async function growSection(deps, s, state) {
    const cap = Math.min(s.want(state.first), MAX);
    for (let step = 0; step < MAX; step++) {
      const entries = state.first.items.filter((it) => it[s.own]);
      const have = entries.reduce((m, it) => Math.max(m, it[s.own]), 0);
      if (!have) return s.kind === 'work' && step ? `The page shows no ${s.name} entry.` : '';
      if (have >= cap) return '';
      const here = entries.find((it) => it[s.own] === have);
      const pressed = await deps.press(here.frameId, s.kind);
      if (!pressed.ok) return pressed.error;
      state.first = await deps.read();
      const rows = state.first.items.filter((it) => it[s.own] === have + 1);
      if (!rows.length) return `Pressed Add Another, but ${s.name} ${have + 1} showed no boxes jobwatch could read.`;
      const mine = rows.filter(globalThis.JW.willFill); // what is empty and has an answer: nothing already in a box is touched
      const done = mine.length ? await deps.fill(mine) : [];
      const byId = new Map(done.map((r) => [r.id, r]));
      // each row Fill tried, with what the page did (read back by page.js), so the panel keeps a refused one in Need you
      for (const it of mine) state.tried.push({ ...it, result: byId.get(it.id) || { ok: false, error: 'The page did not answer.' } });
      // a required box of the new entry that stays empty (a refused answer, or none on file: a month the profile lacks)
      const open = rows.filter((it) => it.required && !it.filled && !it.leave && !(byId.get(it.id) || {}).ok).map((it) => it.question);
      state.added.push({ kind: s.kind, n: have + 1, title: valueOf(rows, s.pre, s.a), company: valueOf(rows, s.pre, s.b), filled: done.filter((r) => r.ok).length, of: mine.length, open });
    }
    return '';
  }

  async function grow(deps) {
    const state = { added: [], tried: [], first: await deps.read() };
    for (const s of SECTIONS) {
      const stopped = await growSection(deps, s, state);
      if (stopped) return { added: state.added, tried: state.tried, stopped };
    }
    return { added: state.added, tried: state.tried, stopped: '' };
  }

  const api = { grow, MAX };
  globalThis.JWGrow = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
