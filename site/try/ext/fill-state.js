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

  /**
   * How the press ended, from the rows as they are now: { done, mood, text }. Not done while a row Fill covers has no
   * result yet (`pending`), entries are being added (`growing`) or answers are still being suggested and put in
   * (`going`). Done and cheering only when no row Fill tried was refused and nothing required is left empty.
   */
  function outcome(items, { pending = 0, growing = 0, going = false } = {}) {
    const rows = items || [];
    if (pending || growing) return { done: false, mood: 'focused', text: still({ answers: pending, adding: growing }) };
    const tried = rows.filter((it) => it.result);
    const ok = tried.filter((it) => it.result.ok).length;
    const refused = globalThis.JW.didntTake(rows).length; // a required one counts once, under Need you
    const need = globalThis.JW.leftBlank(rows).length;
    const left = rows.filter(willFill).length;
    if (going) return { done: false, mood: 'focused', text: `Filled ${ok}. Answers are still being suggested: they go in as they come.` };
    if (!refused && !need && !left) return { done: true, mood: 'cheering', text: 'Filled! Nicely done.' };
    const yours = [refused ? `${refused} the page didn't take` : '', need ? `${need} need${need === 1 ? 's' : ''} you` : '', left ? `${left} still to fill` : ''].filter(Boolean).join(', ');
    return { done: true, mood: 'focused', text: `Filled ${ok}; ${yours}: see the list.` };
  }

  /** The same field across two reads of the form (its id may change when entries are added before it). */
  const sig = (it) => [it.kind, it.key || '', it.entry || '', it.edu || '', String(it.question || '').replace(/\s+/g, ' ').trim(), String(it.value || '')].join('|');

  /** After the form is read again, a row the page refused before keeps that result (so it stays in Need you, with why,
   * and is not counted as "to fill" again) while it is still empty and its answer unchanged. Rows that can't be told
   * apart (two with the same question and answer) are left as read. Returns how many were carried. */
  function carry(before, after) {
    const old = new Map();
    const twice = new Set();
    for (const it of before || []) {
      if (!it.result || it.result.ok || it.result.kept) continue;
      const k = sig(it);
      if (old.has(k)) twice.add(k);
      old.set(k, it.result);
    }
    let n = 0;
    for (const it of after || []) {
      const k = sig(it);
      if (it.result || it.filled || twice.has(k) || !old.has(k)) continue;
      it.result = old.get(k);
      n++;
    }
    return n;
  }

  const api = { outcome, still, carry };
  globalThis.JWFill = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
