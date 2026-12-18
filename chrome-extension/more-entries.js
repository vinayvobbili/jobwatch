/**
 * The Websites and Languages sections of a form ("Websites 1" with its URL box, "Languages 1" with a Language
 * list, proficiency lists and a fluent box): which entry a field is in and what goes in it. Website links are the
 * applicant details' (Website, GitHub), never LinkedIn and never one the form already holds or asks for in a box of its
 * own; languages are the profile's `languages:` list. A level goes in only when the form's own list clearly names it.
 * Loaded beside logic.js, which plans an entry's fields with it; grow-entries.js opens the entries.
 */
(() => {
  const norm = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const SECTIONS = { website: /^(my |personal )?web ?sites?( \d+)?$/, language: /^(my )?languages?( skills)?( \d+)?$/ };
  const ELSEWHERE = /\b(experience|employment|education|certifications?|references?)\b/;
  const URL_BOX = /^((web ?site|web) )?(url|link|address)$|^web ?site$/;
  const NAME_BOX = /^languages?( name)?$/;
  const LEVEL_BOX = /\b(proficiency|overall|reading|writing|speaking|comprehension|listening|understanding|verbal|written|spoken|level|ability|fluency)\b/;
  const LISTS = ['select', 'combobox', 'radio', 'buttons'];
  // the words a list may use for a level, and the ones that make an option something else ("Near native", "Upper ...")
  const LEVELS = { native: /\b(native|mother tongue|bilingual)\b/, fluent: /\bfluent\b/, advanced: /\badvanced\b/,
    intermediate: /\bintermediate\b/, basic: /\b(beginner|basic|elementary|novice)\b/ };
  const HEDGED = /\b(near|non|not|pre|upper|lower|low|high)\b/;

  /** { kind: 'website' | 'language', n } when the nearest section heading says so (n: a heading's number, else 0). */
  function place(sections) {
    let kind = null;
    for (const s of sections || []) {
      const t = norm(s);
      const k = Object.keys(SECTIONS).find((key) => SECTIONS[key].test(t));
      if (k && (!kind || k === kind)) {
        kind = k;
        const n = t.match(/(\d+)$/);
        if (n) return { kind, n: Number(n[1]) };
      } else if (!kind && ELSEWHERE.test(t)) return null;
    }
    return kind ? { kind, n: 0 } : null;
  }

  /** What a field of such a section asks, else null (a comment, an upload: the person's). */
  function part(kind, f) {
    const q = norm(f.question);
    if (kind === 'website') return (f.kind === 'text' || f.kind === 'textarea') && URL_BOX.test(q) ? 'url' : null;
    if (f.kind === 'checkbox') return /\bfluent\b/.test(q) ? 'fluent' : /\b(native|mother tongue)\b/.test(q) ? 'native' : null;
    if (NAME_BOX.test(q)) return 'name';
    return LISTS.includes(f.kind) && LEVEL_BOX.test(q) ? 'level' : null;
  }

  /** The fields of each section, as [{ f, part, n }]: n the heading's number, else counted from each name or URL box. */
  function entries(fields) {
    const out = { website: [], language: [] };
    const count = { website: 0, language: 0 };
    for (const f of fields || []) {
      const at = f.kind === 'file' ? null : place(f.sections);
      const p = at && part(at.kind, f);
      if (!p) continue;
      if (p === 'url' || p === 'name') count[at.kind] += 1;
      out[at.kind].push({ f, part: p, n: at.n || count[at.kind] || 1 });
    }
    return out;
  }

  /** A link's address for comparing: no scheme, "www.", or ending slash. */
  const bare = (url) => String(url || '').trim().toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').replace(/\/+$/, '');

  /** The applicant's website links, [{ key, url }], each once, LinkedIn never among them. */
  function links(details) {
    const out = [];
    for (const key of ['website', 'github']) {
      const given = String((details || {})[key] || '').trim();
      if (!given || /(^|\/|\.)linkedin\.com(\/|$)/i.test(given) || out.some((l) => bare(l.url) === bare(given))) continue;
      out.push({ key, url: /^https?:\/\//i.test(given) ? given : `https://${given}` });
    }
    return out;
  }

  /** The kinds of link the form asks for in a box of its own ("GitHub URL", "Portfolio"). */
  function ownBoxes(fields, inSection) {
    const JW = globalThis.JW;
    const out = new Set();
    for (const f of fields || []) {
      if (inSection.has(f.id) || (f.kind !== 'text' && f.kind !== 'textarea') || JW.entryOwn(f.question, f.sections, f.hint)) continue;
      const got = JW.classifyField(f);
      if (got.sure && (got.key === 'github' || got.key === 'website')) out.add(got.key);
    }
    return out;
  }

  /** Whether a list's `option` (or the value shown) is this language: its name, or a kind of it ("English (US)"). */
  const isLanguage = (option, name) => norm(option) === norm(name) || norm(option).startsWith(`${norm(name)} `);

  function languageOption(name, options) {
    const exact = (options || []).find((o) => norm(o) === norm(name));
    if (exact) return exact;
    const like = (options || []).filter((o) => isLanguage(o, name));
    return like.length === 1 ? like[0] : '';
  }

  /** The option of a proficiency list that clearly says `level` ("Native", "Fluent", ...), else ''. A native speaker
   * takes "Fluent" from a list that stops there; nothing else is rounded up or down. */
  function levelOption(level, options) {
    const own = Object.keys(LEVELS).find((k) => LEVELS[k].test(norm(level)));
    if (!own) return '';
    for (const want of own === 'native' ? ['native', 'fluent'] : [own]) {
      const hits = (options || []).filter((o) => {
        const t = norm(o);
        const says = Object.keys(LEVELS).filter((k) => LEVELS[k].test(t));
        return says.length === 1 && says[0] === want && !HEDGED.test(t);
      });
      if (hits.length === 1) return hits[0];
      const plain = hits.find((o) => norm(o).replace(/^\d+ /, '') === want);
      if (plain) return plain;
      if (hits.length) return '';
    }
    return '';
  }

  function languageRow(e, lang, listed) {
    const { f } = e;
    if (e.part === 'name') {
      const value = LISTS.includes(f.kind) && (f.options || []).length ? languageOption(lang.name, f.options) : lang.name;
      return { value, note: value ? '' : `"${lang.name}" isn't in this form's language list: pick it yourself, or take the entry out.` };
    }
    if (!listed) return { value: '', note: 'Its language could not be picked, so its level is left too.' };
    const level = norm(lang.level);
    if (e.part === 'fluent') return /\b(native|fluent|bilingual|mother tongue)\b/.test(level) ? { value: 'Yes' } : { value: '', leave: true };
    if (e.part === 'native') return /\b(native|mother tongue)\b/.test(level) ? { value: 'Yes' } : { value: '', leave: true };
    const value = levelOption(lang.level, f.options);
    const why = lang.level ? `No choice clearly says "${lang.level}" for ${lang.name}: yours to pick.` : `Your profile gives no level for ${lang.name}.`;
    return { value, note: value ? '' : why };
  }

  /**
   * The plan of both sections: { rows: Map(field id -> what its row holds), counts: { website, language } (the entries
   * the form should end with), notes: { website, language } (why none is added, when none is) }.
   */
  function plan(fields, details, languages) {
    const got = entries(fields);
    const rows = new Map();
    const onForm = (list) => Math.max(0, ...list.map((e) => e.n));

    // websites: a link already on the form, or with a box of its own, is never added
    const all = links(details);
    const own = ownBoxes(fields, new Set(got.website.map((e) => e.f.id)));
    const used = new Set((fields || []).map((f) => bare(f.current)).filter(Boolean));
    const left = all.filter((l) => !used.has(bare(l.url)) && !own.has(l.key));
    for (const e of got.website) {
      const row = { site: e.n, key: 'site.url', source: 'none', value: '' };
      if (!e.f.filled) {
        const next = left.shift();
        if (next) Object.assign(row, { source: 'details', value: next.url });
        else row.note = all.length ? 'Your website links are on the form already: give another, or take this entry out.' : 'No website link is on file in your applicant details.';
      }
      rows.set(e.f.id, row);
    }

    // languages: an entry that names one keeps it; an empty one takes the next on file
    const known = (languages || []).filter((l) => l && l.name);
    const named = new Map(got.language.filter((e) => e.part === 'name' && e.f.filled).map((e) => [e.n, e.f.current]));
    const waiting = known.filter((l) => ![...named.values()].some((shown) => isLanguage(shown, l.name)));
    const byEntry = new Map();
    for (const n of [...new Set(got.language.map((e) => e.n))].sort((a, b) => a - b)) {
      byEntry.set(n, named.has(n) ? known.find((l) => isLanguage(named.get(n), l.name)) : waiting.shift());
    }
    const listed = new Set(named.keys());
    for (const e of [...got.language].sort((a, b) => (a.part === 'name' ? 0 : 1) - (b.part === 'name' ? 0 : 1))) {
      const lang = byEntry.get(e.n);
      const row = { lang: e.n, key: `language.${e.part}`, source: 'none', value: '' };
      if (lang && !e.f.filled) {
        const made = languageRow(e, lang, listed.has(e.n));
        Object.assign(row, made, made.value ? { source: 'profile' } : {});
        if (e.part === 'name' && made.value) listed.add(e.n);
      } else if (!lang && !e.f.filled) row.note = 'No language on file for this entry: yours to give.';
      if (e.f.kind === 'checkbox' && row.value === 'Yes' && e.f.current === 'Yes') row.filled = true;
      rows.set(e.f.id, row);
    }

    const counts = { website: onForm(got.website) + left.length, language: onForm(got.language) + waiting.length };
    const notes = {
      website: all.length
        ? 'Your website links are on this form already or have boxes of their own, so none is added here.'
        : 'No website link is on file in your applicant details (Website or GitHub; LinkedIn is never added here), so jobwatch adds none.',
      language: languages === undefined
        ? "The running jobwatch doesn't send your languages yet: restart it after updating, then Rescan."
        : known.length ? 'Your languages are on this form already, so none is added here.' : 'Your profile lists no languages (languages: in profile.yaml), so jobwatch adds none here.',
    };
    return { rows, counts, notes };
  }

  const api = { plan, links, languageOption, levelOption, place };
  globalThis.JWMore = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
