/**
 * The lists the profile answers but whose words don't say which choice (a Degree list with several "Master" entries, or
 * none spelled "Master's"): one call to jobwatch (POST /ext/pick), where a model picks the choice that states the
 * profile's fact, or none. Each answer is kept there by the list's own words, so a list seen again is answered at once.
 * A row the model picks for goes in like any answer from the profile, its note saying who picked it; with no pick the
 * row keeps its note and stays the person's. An older jobwatch without the call leaves every such row as it was.
 */
import { api } from './lib.js';

const PICK_TIMEOUT_MS = 45_000;
const older = (e) => e && e.message === 'not found'; // a jobwatch without the call: the rows stay as they were, unsaid

/**
 * After Fill: a search box whose list held no entry plainly the profile's answer (workday.js gives back the entries it
 * listed as `choices`) goes to the model the same way, and the entry it picks is searched for and picked by its own
 * words (`exact`). `items` are the rows Fill was given (id, kind, value, question), `results` the page's answers by
 * id, `refill(rows)` Fill again for those rows. Returns the results, a picked one in place of its refused one. Never
 * throws: with no model the refused result stands, its reason saying so.
 */
export async function pickListed(items, results, settings, refill) {
  const byId = new Map(items.map((it) => [it.id, it]));
  const open = results.filter((r) => !r.ok && (r.choices || []).length && byId.get(r.id) && byId.get(r.id).value);
  if (!open.length) return results;
  let got;
  try {
    got = await api('/ext/pick', { method: 'POST', settings, timeout: PICK_TIMEOUT_MS,
      body: { asks: open.map((r) => ({ question: byId.get(r.id).question || '', want: byId.get(r.id).value, options: r.choices })) } });
  } catch (e) {
    if (!older(e)) open.forEach((r) => { r.error = `${r.error} (no model could pick: ${e.message})`; });
    return results;
  }
  const again = [];
  (got.picks || []).forEach((p, i) => {
    const r = open[i];
    if (!r || !(p.index >= 0) || r.choices[p.index] !== p.option) return;
    // a certification is never swapped for another one: the pick must name it (its abbreviation or its own words)
    const it = byId.get(r.id);
    if (it.certId && it.key === 'cert.name' && globalThis.JWCerts && !globalThis.JWCerts.sameCert(it.value, p.option)) {
      r.error = `${r.error} (${p.by || 'the model'} offered "${p.option}", a different certification: not taken)`;
      return;
    }
    again.push({ id: r.id, kind: it.kind, key: it.key, value: p.option, exact: true, by: p.by || 'the model' });
  });
  if (!again.length) return results;
  const redone = new Map((await refill(again)).map((r) => [r.id, r]));
  return results.map((r) => {
    const n = redone.get(r.id);
    if (!n) return r;
    const { by, value } = again.find((a) => a.id === r.id);
    return n.ok ? { ...n, note: `Picked from the page's list by ${by}: check it.` } : { ...r, error: `${by} picked "${value}" from the page's list, but: ${n.error}` };
  });
}

/** Fill in `items` (JW.buildPlan's rows) whose `pick` asks for a model's choice. Never throws: a failure is a note. */
export async function pickChoices(items, settings) {
  const asks = items.filter((it) => it.pick && !it.value && !it.filled && (it.options || []).length);
  if (!asks.length) return;
  let got;
  try {
    got = await api('/ext/pick', { method: 'POST', settings, timeout: PICK_TIMEOUT_MS,
      body: { asks: asks.map((it) => ({ question: it.question, want: it.pick, options: it.options })) } });
  } catch (e) {
    if (!older(e)) for (const it of asks) it.note = `${it.note} (no model could pick: ${e.message})`.trim();
    return;
  }
  (got.picks || []).forEach((p, i) => {
    const it = asks[i];
    if (it && p.by && !(p.index >= 0)) it.note = `${it.note} (${p.by} found no single entry that fits either.)`.trim();
    if (!it || !(p.index >= 0) || it.options[p.index] !== p.option) return;
    Object.assign(it, { value: p.option, source: 'education', checked: true, note: `Picked from the list by ${p.by || 'the model'}: check it.` });
  });
}
