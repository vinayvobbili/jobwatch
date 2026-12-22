/**
 * Add Another, once per missing entry: after Fill has put the first work experience in, open one more entry for each role
 * of the profile's work history the form doesn't have yet, and fill that entry from its role (the same plan as for any
 * entry). Education one per degree on file, certifications one per certification on file, languages and website links
 * the same way (more-entries.js says which and how many); each from none (the section's own Add) when the form shows
 * the section with no entry yet. The press itself is
 * add-entry.js (only an Add or Add Another button under that section); this decides how many and fills what the new
 * entry shows, never an entry that is already there.
 *
 * A new entry is read until its own boxes can be read: Workday draws it a moment after the press, and a single read in
 * that moment saw new boxes the scan could not take yet (still fading in). That read gave up with "showed no boxes" and
 * left the entry blank while the panel cheered (seen live: Work Experience 3 empty after "Filled! Nicely done.").
 *
 * `deps` (background.js gives the real ones; a test gives its own):
 *   read(skip) -> { items, workCount, eduCount, certCount, addable }  the form read and planned again (items as
 *               JW.buildPlan makes them, with frameId; addable: { kind: frameId } of the sections with an Add button),
 *               leaving out the certifications on file whose ids are in `skip`; also langCount and siteCount
 *   press(frameId, kind) -> { ok, error }       the Add press, for a section's kind ('work', 'cert', 'website', ...)
 *   fill(items) -> [{ id, ok }]                 Fill, for the rows given
 *   wait(ms)                                    optional: the pause between reads of a new entry
 * Returns { added: [{ kind, n, title, company, filled, of, open, empty }], tried, stopped, pressed, skip, notInList }:
 * `skip` the ids of certifications the form's list lacks and `notInList` each one's id and name with why and the
 * searches tried; `open` the questions of
 * an entry's required boxes still empty after its fill (no answer on file, or the page refused it), `tried` every row
 * filled with its read-back result, `stopped` the reason it stopped short, or '', and `pressed` how many presses were
 * made (the panel reads the form again after any, so an entry it couldn't fill still shows there).
 */
(() => {
  const MAX = 10; // entries in all, however long the profile's list is
  const READS = 8; // reads of a new entry before it is given up on
  const READ_GAP_MS = 400;
  // every section from none too (its own Add): a Workday tenant's My Experience may show Work Experience and Education
  // as a bare Add button (seen live: both left empty while a certification entry was added)
  const SECTIONS = [
    { kind: 'work', own: 'entry', want: (r) => r.workCount || 0, name: 'work experience', a: 'title', b: 'company', pre: 'work' },
    { kind: 'education', own: 'edu', want: (r) => r.eduCount || 0, name: 'education', a: 'school', b: 'degree', pre: 'education' },
    { kind: 'cert', own: 'cert', want: (r) => r.certCount || 0, name: 'certification', a: 'name', b: 'issuer', pre: 'cert' },
    { kind: 'language', own: 'lang', want: (r) => r.langCount || 0, name: 'language', a: 'name', b: 'level', pre: 'language' },
    { kind: 'website', own: 'site', want: (r) => r.siteCount || 0, name: 'website', a: 'url', b: '', pre: 'site' },
  ];

  const valueOf = (rows, pre, key) => (rows.find((r) => r.key === `${pre}.${key}`) || {}).value || '';
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  /** Read the form until entry `n` of section `s` shows its own name box (title, school, certification), at most READS
   * times: the rows of that entry, maybe none. */
  async function readEntry(deps, s, n, state) {
    let rows = [];
    for (let i = 0; i < READS; i++) {
      if (i) await (deps.wait || sleep)(READ_GAP_MS);
      state.first = await deps.read(state.skip);
      rows = state.first.items.filter((it) => it[s.own] === n);
      if (rows.some((it) => it.key === `${s.pre}.${s.a}`)) break;
    }
    return rows;
  }

  /**
   * A certification entry's name first, alone: a form's list may have no entry for a certification on file (seen live:
   * a tenant's list of bar admissions, where a model then "picked" another security certification). One the list lacks
   * is passed over (`state.skip`, which every read after leaves out) and the same entry takes the next one on file, so
   * no entry is added for a certification the form can't take and none is filled with another one's dates. Returns
   * { rows, done } of the entry, or rows null when no certification left on file is in the list.
   */
  async function certName(deps, s, n, rows, state) {
    const done = [];
    for (;;) {
      const name = rows.find((it) => it.key === `${s.pre}.${s.a}` && globalThis.JW.willFill(it));
      if (!name) return { rows, done };
      const [r] = await deps.fill([name]);
      const result = r || { ok: false, error: 'The page did not answer.' };
      if (result.ok || !name.certId) return { rows, done: [...done, result] };
      state.skip.push(name.certId);
      state.notInList.push({ id: name.certId, name: name.value, error: result.error || '', tried: result.tried || [] });
      state.first = await deps.read(state.skip);
      if ((state.first.certCount || 0) < n) return { rows: null, done };
      rows = state.first.items.filter((it) => it[s.own] === n);
    }
  }

  async function growSection(deps, s, state) {
    for (let step = 0; step < MAX; step++) {
      const cap = Math.min(s.want(state.first), MAX); // read each time: a certification the form's list lacks drops out
      const entries = state.first.items.filter((it) => it[s.own]);
      const have = entries.reduce((m, it) => Math.max(m, it[s.own]), 0);
      const addFrame = (state.first.addable || {})[s.kind];
      if (!have && addFrame === undefined) return s.kind === 'work' && step ? `The page shows no ${s.name} entry.` : '';
      if (have >= cap) return '';
      const pressed = await deps.press(have ? entries.find((it) => it[s.own] === have).frameId : addFrame, s.kind);
      if (!pressed.ok) return pressed.error;
      state.pressed++;
      let rows = await readEntry(deps, s, have + 1, state);
      if (!rows.length) return `Pressed Add, but ${s.name} ${have + 1} showed no boxes jobwatch could read.`;
      let first = [];
      if (s.kind === 'cert') {
        const got = await certName(deps, s, have + 1, rows, state);
        if (!got.rows) {
          state.added.push({ kind: s.kind, n: have + 1, title: '', company: '', filled: 0, of: 0, open: ['Certification'],
            empty: "None of your other certifications is in this form's list: take this entry out with the page's trash icon." });
          return '';
        }
        rows = got.rows;
        first = got.done;
      }
      // a language first, alone too: under one the form didn't take, no level goes in
      const lang = s.kind === 'language' && rows.find((it) => it.key === 'language.name' && globalThis.JW.willFill(it));
      if (lang) first = [(await deps.fill([lang]))[0] || { id: lang.id, ok: false, error: 'The page did not answer.' }];
      const blocked = !!lang && !first[0].ok;
      const tookFirst = new Set(first.filter((r) => r.ok || blocked).map((r) => r.id));
      // what is empty and has an answer: nothing already in a box is touched
      const mine = blocked ? [] : rows.filter((it) => globalThis.JW.willFill(it) && !tookFirst.has(it.id));
      const done = [...first, ...(mine.length ? await deps.fill(mine) : [])];
      const byId = new Map(done.map((r) => [r.id, r]));
      const tried = [...rows.filter((it) => tookFirst.has(it.id)), ...mine];
      // each row Fill tried, with what the page did (read back by page.js), so the panel keeps a refused one in Need you
      for (const it of tried) state.tried.push({ ...it, result: byId.get(it.id) || { ok: false, error: 'The page did not answer.' } });
      // a required box of the new entry that stays empty (a refused answer, or none on file: a month the profile lacks)
      const open = rows.filter((it) => it.required && !it.filled && !it.leave && !(byId.get(it.id) || {}).ok).map((it) => it.question);
      // a website's address is its title; a language's levels repeat one word, said once by the first list
      state.added.push({ kind: s.kind, n: have + 1, title: valueOf(rows, s.pre, s.a), company: s.b ? valueOf(rows, s.pre, s.b) : '', filled: done.filter((r) => r.ok).length, of: tried.length, open });
    }
    return '';
  }

  async function grow(deps) {
    const state = { added: [], tried: [], pressed: 0, skip: [], notInList: [], first: await deps.read([]) };
    let stopped = '';
    for (const s of SECTIONS) {
      stopped = await growSection(deps, s, state);
      if (stopped) break;
    }
    // skip: the certifications on file the form's list lacks, which every later read of this form leaves out
    return { added: state.added, tried: state.tried, stopped, pressed: state.pressed, skip: state.skip, notInList: state.notInList };
  }

  /**
   * Fill's certification entries already on the form, name first, as Add Another's are: entry n takes the first
   * certification on file the form's list has, every one it lacks passed over, and only then its issuer, number and dates
   * go in (seen live: an entry the page already had kept a certification the list lacks, its dates filled under it).
   * `rows` the panel's chosen rows of the entries whose name has an answer; deps as grow's (read, fill).
   * Returns { results, skip, notInList }.
   */
  async function certsFirst(deps, rows) {
    const s = SECTIONS.find((x) => x.kind === 'cert');
    const state = { skip: [], notInList: [], first: null };
    const results = [];
    const chosen = new Set(rows.map((it) => it.id));
    for (const n of [...new Set(rows.map((it) => it.cert))].sort((a, b) => a - b)) {
      state.first = await deps.read(state.skip);
      const passed = state.skip.length;
      const got = await certName(deps, s, n, state.first.items.filter((it) => it[s.own] === n), state);
      results.push(...got.done);
      if (!got.rows) break; // no certification left on file is in the list: the later entries have none either
      const took = new Set(got.done.filter((r) => r.ok).map((r) => r.id));
      // the entry's other boxes that want an answer: the ones the panel chose, or all of them when the entry now holds
      // another certification than the one the panel showed
      const moved = state.skip.length > passed;
      const rest = got.rows.filter((it) => (moved || chosen.has(it.id)) && it.key !== `${s.pre}.${s.a}` && !took.has(it.id) && globalThis.JW.willFill(it));
      if (rest.length) results.push(...(await deps.fill(rest)));
    }
    return { results, skip: state.skip, notInList: state.notInList };
  }

  const api = { grow, certsFirst, MAX };
  globalThis.JWGrow = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
