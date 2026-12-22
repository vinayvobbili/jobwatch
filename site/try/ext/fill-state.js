/* Copied from chrome-extension/fill-state.js by scripts/try_demo.py build: don't edit here. */
/**
 * What the side panel says about a Fill while it runs and once it ends. A press of Fill is over only when every answer it
 * covers has been put in AND read back from the page (page.js), the page's Add Another entries are added and filled
 * (grow-entries.js), and nothing it put in is still on its way. Until then the panel says "Still filling", with how much
 * is left; after, "Filled" only when the page kept every answer, else how many are the person's (Need you, each with
 * why). Before this the panel cheered after the first pass, while Add Another was still adding and filling entries.
 */
(() => {
  const willFill = (it) => globalThis.JW.willFill(it);

  /** The line while it runs: `stage` is { answers } going in, or { adding } entries left to add with Add Another. */
  function still({ answers = 0, adding = 0 } = {}) {
    const parts = [answers ? `${answers} answer${answers === 1 ? '' : 's'} going in` : '', adding ? `adding ${adding} entr${adding === 1 ? 'y' : 'ies'} with Add Another` : ''].filter(Boolean);
    return `Still filling: ${parts.join(', ') || 'checking what the page kept'}...`;
  }

  const MAX = 10; // grow-entries.js MAX
  const NAMES = { work: 'Work Experience', education: 'Education', cert: 'Certification', language: 'Language', website: 'Website' };

  /**
   * The entries the form lacks for what the profile holds: [{ kind, have, want }], one per section short of it, once
   * the form shows an entry of that section or its Add button (`addable`). The same rules as grow-entries.js.
   */
  function toAdd(items, { workCount = 0, eduCount = 0, certCount = 0, langCount = 0, siteCount = 0, addable = {} } = {}) {
    const most = (key) => Math.max(0, ...(items || []).map((it) => it[key] || 0));
    const out = [];
    const short = (kind, have, want) => { if (Math.min(want, MAX) > have) out.push({ kind, have, want: Math.min(want, MAX) }); };
    for (const [kind, key, want] of [['work', 'entry', workCount], ['education', 'edu', eduCount], ['cert', 'cert', certCount], ['language', 'lang', langCount], ['website', 'site', siteCount]]) {
      if (want && (most(key) || (addable && addable[kind] !== undefined))) short(kind, most(key), want);
    }
    return out;
  }

  /** What the press left out, for Need you: [{ question, error }], one line per section short of the profile ("Work
   * Experience 4 to 6: not added: <why>"), after a Fill that tried to add them. */
  function missing(items, counts, stopped) {
    return toAdd(items, counts).map(({ kind, have, want }) => ({
      question: `${NAMES[kind]} ${have + 1}${want > have + 1 ? ` to ${want}` : ''}`,
      error: `not on the form: your profile has ${want}, the form ${have}. ${stopped ? `${stopped} ` : ''}Press the page's ${have ? 'Add Another' : 'Add'}, then Rescan and Fill.`,
    }));
  }

  /**
   * How the press ended, from the rows as they are now: { done, mood, text }. Not done while a row Fill covers has no
   * result yet (`pending`), entries are being added (`growing`) or answers are still being suggested and put in
   * (`going`). Done and cheering only when no row Fill tried was refused, nothing required is left empty and no entry
   * the profile has is missing from the form (`lacking`: missing()'s lines, each one counted under Need you).
   */
  function outcome(items, { pending = 0, growing = 0, going = false, lacking = [] } = {}) {
    const rows = items || [];
    if (pending || growing) return { done: false, mood: 'focused', text: still({ answers: pending, adding: growing }) };
    const tried = rows.filter((it) => it.result);
    const ok = tried.filter((it) => it.result.ok).length;
    const refused = globalThis.JW.didntTake(rows).length; // a required one counts once, under Need you
    const need = globalThis.JW.leftBlank(rows).length + lacking.length;
    const left = rows.filter(willFill).length;
    if (going) return { done: false, mood: 'focused', text: `Filled ${ok}. Answers are still being suggested: they go in as they come.` };
    if (!refused && !need && !left) return { done: true, mood: 'cheering', text: 'Filled! Nicely done.' };
    const yours = [refused ? `${refused} the page didn't take` : '', need ? `${need} need${need === 1 ? 's' : ''} you` : '', left ? `${left} still to fill` : ''].filter(Boolean).join(', ');
    return { done: true, mood: 'focused', text: `Filled ${ok}; ${yours}: see the list.` };
  }

  /** The same field across two reads of the form (its id may change when entries are added before it). */
  const place = (it) => [it.kind, it.key || '', it.entry || '', it.edu || '', it.cert || '', it.lang || '', it.site || '', String(it.question || '').replace(/\s+/g, ' ').trim()].join('|');
  const sig = (it) => `${place(it)}|${String(it.value || '')}`;

  /** After the form is read again, a row the page refused before keeps that result (so it stays in Need you, with why,
   * and is not counted as "to fill" again) while it is still empty and its answer unchanged. Rows that can't be told
   * apart (two with the same question and answer) are left as read. Returns how many were carried. */
  function carry(before, after) {
    const old = new Map();
    const twice = new Set();
    const took = new Map(); // what Fill put in, by the field alone: the read after it shows the box answered
    const tookTwice = new Set();
    for (const it of before || []) {
      if (!it.result || it.result.kept) continue;
      if (it.result.ok) {
        const f = place(it);
        if (took.has(f)) tookTwice.add(f);
        took.set(f, it.result);
        continue;
      }
      const k = sig(it);
      if (old.has(k)) twice.add(k);
      old.set(k, it.result);
    }
    let n = 0;
    for (const it of after || []) {
      if (it.result) continue;
      const f = place(it);
      // a box Fill (or Add Another's fill) answered is still counted as filled after the read: the read sees it answered
      // and the count said "Filled 0" under a form full of entries (seen live on a multi-step application form)
      if (it.filled && took.has(f) && !tookTwice.has(f)) {
        it.result = took.get(f);
        n++;
        continue;
      }
      const k = sig(it);
      if (it.filled || twice.has(k) || !old.has(k)) continue;
      it.result = old.get(k);
      n++;
    }
    return n;
  }

  /**
   * What the page holds at the end of a press (`fields`: { "frame:field": true when it holds an answer }, from
   * page.js held()): a row Fill put in that the page has emptied since (a dropdown back on "Select One", a box redrawn
   * from the page's own state) is refused, with why, so it is in Need you and never counted as filled; a row read as
   * answered that is empty now is no longer left as done. Files are left alone (a box may empty itself once it has
   * the file). Returns how many rows changed.
   */
  function kept(items, fields) {
    let n = 0;
    for (const it of items || []) {
      const on = (fields || {})[it.id];
      // a file box may empty itself once it has the file; a box left unticked on purpose holds "No"
      if (on !== false || it.kind === 'file' || it.kind === 'checkbox') continue;
      if (it.result && it.result.ok) {
        it.result = { ok: false, error: "The page emptied it again after Fill: put it in yourself" };
        n++;
      } else if (it.filled) {
        it.filled = false;
        n++;
      }
    }
    return n;
  }

  /** After Add Another and the read after it: the rows of the form's list entries still to fill (an entry drawn too late
   * for the add's own fill, a certificate's box that came with its entry). Website and language entries too: a blank
   * "Websites 1" the page drew by itself after the first read was left empty while the panel called it an entry to add
   * (seen live). */
  const late = (items) => (items || []).filter((it) => (it.entry || it.edu || it.cert || it.certDoc || it.site || it.lang) && willFill(it));

  const api = { outcome, still, carry, toAdd, missing, kept, late };
  globalThis.JWFill = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
