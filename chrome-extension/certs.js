/**
 * Certifications on a form (Workday's "Certifications" section, or a tenant's own "Professional Certifications &
 * Required Documentation"): which entry a field is in, what it asks (the name, the issuer, the number, the issued and
 * expiry months, a status), its answer from the profile's certifications (jobwatch/certs.py, through /ext/context),
 * and the certificate files to upload where the form asks for supporting documents.
 *
 * Nothing is made up: a month the profile doesn't give is left to the person, an expired certification keeps its real
 * expiry month and is never called active, and a certificate file goes in only when one is registered for that
 * certification (else "Certificate document needed: <name>" is listed for the person). Loaded beside logic.js, which
 * plans an entry's fields with it.
 */
(() => {
  const norm = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  // a heading naming certifications ("Licenses & Certifications" too); never a lone "License" (a driver's license question)
  const SECTION = /\bcertific(ation|ations|ate|ates)\b/;
  const WORK = /\b(work|employment|job) (experience|history)\b|^education( \d+)?$/;

  /** The certification entry a field sits in, from the headings around it (nearest first): { n } ("Certification 2",
   * or 1 for a section heading with no number), else null. A nearer work or education heading wins. */
  function certEntry(sections, hint) {
    for (const s of sections || []) {
      const t = norm(s);
      if (WORK.test(t)) return null;
      if (SECTION.test(t)) {
        const n = t.match(/(\d+)$/);
        return { n: n ? Number(n[1]) : 1 };
      }
    }
    const id = String(hint || '').match(/\bcertifications?-?(\d+)\b/i);
    return id ? { n: Number(id[1]) } : null;
  }

  /** Which part of a certification a question asks for: 'issuer', 'number', 'expires', 'issued', 'url', 'status',
   * 'name', else null (an upload, a comment: the person's). */
  function certKey(question, hint) {
    const q = norm(question);
    if (/\b(upload|attach|document|file|comment|notes?)\b/.test(q)) return null;
    if (/\b(issuer|issued by|issuing|organi[sz]ation|authority|body|provider|vendor|institution)\b/.test(q)) return 'issuer';
    if (/\b(expir\w*|valid (until|through|to)|renewal|end date|^to$)\b/.test(q)) return 'expires';
    if (/\b(issued?|issue date|date obtained|obtained|earned|awarded|received|effective|start date|^from$|date)\b/.test(q)) return 'issued';
    if (/\b(number|no|credential id|license id|certificate id|id)\b/.test(q)) return 'number';
    if (/\b(url|link|verify|verification)\b/.test(q)) return 'url';
    if (/\b(status|active)\b/.test(q)) return 'status';
    if (/\b(certification|certificate|license|credential|name|title)\b/.test(q)) return 'name';
    const h = String(hint || '');
    if (/expir/i.test(h)) return 'expires';
    if (/issued|obtained|effective/i.test(h)) return 'issued';
    if (/number/i.test(h)) return 'number';
    if (/certification|name/i.test(h)) return 'name';
    return null;
  }

  const month = (p, f) => (!p || !p.year || !p.month ? '' : f.type === 'month' ? `${p.year}-${p.month}` : `${p.month}/${p.year}`);

  /** { value, note, leave } for a field of a certification entry, from that certification. */
  function certValue(key, c, f) {
    if (key === 'name') return { value: c.name || '' };
    if (key === 'issuer') return { value: c.issuer || '', note: c.issuer ? '' : 'Your profile gives no issuer for this certification (cert_details).' };
    if (key === 'number') return { value: c.credential_id || '', note: c.credential_id ? '' : 'Your profile gives no credential number for it.' };
    if (key === 'url') return { value: c.url || '', note: c.url ? '' : 'Your profile gives no verify link for it.' };
    if (key === 'status') return { value: c.status === 'expired' ? 'Expired' : c.status === 'active' ? 'Active' : '', note: c.status ? '' : 'Your profile says no status for it.' };
    const point = key === 'issued' ? c.issued : c.expires;
    if (key === 'expires' && !c.expires) return { value: '', leave: c.status !== 'expired', note: c.status === 'expired' ? 'Expired, with no expiry month on file: yours to give.' : 'No expiry on file: it does not expire.' };
    const value = f.kind === 'date' && (f.parts || []).includes('day') ? '' : month(point, f);
    return { value, note: value ? '' : point && point.year ? `Your profile gives only the year (${point.year}): type the month here (MM/${point.year}).` : 'Your profile has no date for it.' };
  }

  /** The upload box of a form's certifications section, or one for supporting documents/attachments: its row, or null. */
  function docBox(items) {
    const near = (it) => norm([it.question, ...(it.sections || []).slice(0, 3)].join(' '));
    return (items || []).find((it) => it.kind === 'file' && !it.resumeField && !it.leave && /\b(certific\w*|licen[cs]e|supporting|documentation|attachments?)\b/.test(near(it))) || null;
  }

  /** Whether an upload box's own heading or text asks for certifications ("Resume/CV and Certifications", "upload any
   * required certifications"). */
  function asksCerts(f) {
    const t = norm([f.question, ...(f.sections || []).slice(0, 3), f.help].join(' '));
    return f.kind === 'file' && SECTION.test(t) && !/\bcover letter\b/.test(norm(f.question)) &&
      !/\b(do not|don t|no need to) (upload|attach|include|send)\b.{0,40}\bcertific/.test(t);
  }

  /**
   * After the plan: the rows that upload each certification's registered file, expired ones too (the knowledge
   * doesn't), and what the person must give: { rows, needs: [{ question, error }] }. They go in the documents box of a
   * certifications section (`hasSection`: a row of one, or its Add button), else in a box that takes several files and
   * asks for certifications, beside the resume. A certification with no registered file is never guessed at.
   */
  function documents(items, certs, hasSection) {
    let box = hasSection ? docBox(items) : null;
    if (!box) box = (items || []).find((it) => it.kind === 'file' && it.multiple && it.asksCerts && !it.leave) || null;
    if ((!hasSection && !box) || !(certs || []).length) return { rows: [], needs: [] };
    const rows = [];
    const needs = [];
    for (const c of certs) {
      if (c.file && box) {
        const there = !!globalThis.JW && !!globalThis.JW.uploadedAlready(box.onBox, c.file_name);
        rows.push({ id: `${box.id}~cert~${c.id}`, frameId: box.frameId, kind: 'file', question: `Certificate for ${c.name}`, options: [], required: false, filled: there, current: there ? c.file_name : '',
          key: 'cert.file', source: 'cert', certId: c.id, value: c.file_name, checked: !there, certDoc: true, sections: box.sections, note: '', tier: there ? 'left' : 'ready' });
      } else if (!c.file) {
        needs.push({ question: `Certificate document needed: ${c.name}`, error: 'No certificate file is registered for it: put it in the cert_files folder of your profile as ' +
          `${c.id}.pdf (or name it in cert_details), then press Rescan. "jobwatch certs" lists what is registered.` });
      } else {
        needs.push({ question: `Certificate for ${c.name}: attach it yourself`, error: `jobwatch has ${c.file_name}, but the form shows no box for supporting documents here.` });
      }
    }
    return { rows, needs };
  }

  // words every certification name may share, which say nothing of which one it is
  const PLAIN = new Set(['certified', 'certification', 'certificate', 'professional', 'associate', 'expert', 'specialist',
    'the', 'and', 'for', 'of', 'in', 'ai']);

  /** Whether a list's entry `option` can be the certification `name`: it holds the name's own abbreviation ("GCA" of
   * "Globex Cloud Associate (GCA)"), or every word of the name that tells it apart. The check on a model's pick from a
   * certification list (pick.js): seen live, a model took a security management certification for a security
   * automation one, the one entry a search for "Security" listed. */
  function sameCert(name, option) {
    const abbr = (String(name).match(/\(([A-Za-z0-9&+-]{2,12})\)\s*$/) || [])[1];
    const words = norm(option).split(' ');
    if (abbr && words.includes(norm(abbr))) return true;
    const own = norm(String(name).replace(/\([^)]*\)\s*$/, '')).split(' ').filter((w) => w.length > 1 && !PLAIN.has(w));
    return own.length > 0 && own.every((w) => words.includes(w));
  }

  const api = { certEntry, certKey, certValue, documents, docBox, asksCerts, sameCert };
  globalThis.JWCerts = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
