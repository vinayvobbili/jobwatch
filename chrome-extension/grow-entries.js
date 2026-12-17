/**
 * Add Another, once per missing entry: after Fill has put the first work experience in, open one more entry for each role
 * of the profile's work history the form doesn't have yet, and fill that entry from its role (the same plan as for any
 * entry). Education the same way, but only for a person with more than one degree on file; certifications one per
 * certification on file, from none (the section's own Add) when the form has such a section. The press itself is
 * add-entry.js (only an Add or Add Another button under that section); this decides how many and fills what the new
 * entry shows, never an entry that is already there.
 *
 * A new entry is read until its own boxes can be read: Workday draws it a moment after the press, and a single read in
 * that moment saw new boxes the scan could not take yet (still fading in). That read gave up with "showed no boxes" and
 * left the entry blank while the panel cheered (seen live: Work Experience 3 empty after "Filled! Nicely done.").
 *
 * `deps` (background.js gives the real ones; a test gives its own):
 *   read()   -> { items, workCount, eduCount, certCount, addable }  the form read and planned again (items as
 *               JW.buildPlan makes them, with frameId; addable: { kind: frameId } of the sections with an Add button)
 *   press(frameId, kind) -> { ok, error }       the Add press, for 'work', 'education' or 'cert'
 *   fill(items) -> [{ id, ok }]                 Fill, for the rows given
 *   wait(ms)                                    optional: the pause between reads of a new entry
 * Returns { added: [{ kind, n, title, company, filled, of, open }], tried, stopped, pressed }: `open` the questions of
 * an entry's required boxes still empty after its fill (no answer on file, or the page refused it), `tried` every row
 * filled with its read-back result, `stopped` the reason it stopped short, or '', and `pressed` how many presses were
 * made (the panel reads the form again after any, so an entry it couldn't fill still shows there).
 */
(() => {
  const MAX = 10; // entries in all, however long the profile's list is
  const READS = 8; // reads of a new entry before it is given up on
  const READ_GAP_MS = 400;
  const SECTIONS = [
    { kind: 'work', own: 'entry', want: (r) => r.workCount || 0, name: 'work experience', a: 'title', b: 'company', pre: 'work' },
    { kind: 'education', own: 'edu', want: (r) => (r.eduCount > 1 ? r.eduCount : 0), name: 'education', a: 'school', b: 'degree', pre: 'education' },
    { kind: 'cert', own: 'cert', want: (r) => r.certCount || 0, name: 'certification', a: 'name', b: 'issuer', pre: 'cert', fromNone: true },
  ];

  const valueOf = (rows, pre, key) => (rows.find((r) => r.key === `${pre}.${key}`) || {}).value || '';
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  /** Read the form until entry `n` of section `s` shows its own name box (title, school, certification), at most READS
   * times: the rows of that entry, maybe none. */
  async function readEntry(deps, s, n, state) {
    let rows = [];
    for (let i = 0; i < READS; i++) {
      if (i) await (deps.wait || sleep)(READ_GAP_MS);
      state.first = await deps.read();
      rows = state.first.items.filter((it) => it[s.own] === n);
      if (rows.some((it) => it.key === `${s.pre}.${s.a}`)) break;
    }
    return rows;
  }

  async function growSection(deps, s, state) {
    const cap = Math.min(s.want(state.first), MAX);
    for (let step = 0; step < MAX; step++) {
      const entries = state.first.items.filter((it) => it[s.own]);
      const have = entries.reduce((m, it) => Math.max(m, it[s.own]), 0);
      const addFrame = (state.first.addable || {})[s.kind];
      if (!have && !(s.fromNone && addFrame !== undefined)) return s.kind === 'work' && step ? `The page shows no ${s.name} entry.` : '';
      if (have >= cap) return '';
      const pressed = await deps.press(have ? entries.find((it) => it[s.own] === have).frameId : addFrame, s.kind);
      if (!pressed.ok) return pressed.error;
      state.pressed++;
      const rows = await readEntry(deps, s, have + 1, state);
      if (!rows.length) return `Pressed Add, but ${s.name} ${have + 1} showed no boxes jobwatch could read.`;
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
    const state = { added: [], tried: [], pressed: 0, first: await deps.read() };
    let stopped = '';
    for (const s of SECTIONS) {
      stopped = await growSection(deps, s, state);
      if (stopped) break;
    }
    return { added: state.added, tried: state.tried, stopped, pressed: state.pressed };
  }

  const api = { grow, MAX };
  globalThis.JWGrow = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
