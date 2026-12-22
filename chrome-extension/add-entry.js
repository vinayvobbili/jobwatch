/**
 * The one button the extension presses on a form: the page's own "Add Another" under a Work Experience entry (or, for a
 * person with more than one degree, an Education entry; or "Add" under Certifications, one per certification on file),
 * to open the next entry for a role in the profile's work history. Injected with page.js (which only asks which
 * sections have one) and pressed only after the person's Fill (background.js growEntries), unless Settings turned it off.
 *
 * What may be pressed is narrow on purpose: a visible <button> (never a link or a submit button) whose own name is Add,
 * Add Another or Add More, and whose nearest heading above it names the work experience section. Anything that reads
 * Save, Continue, Next, Submit, Back, Apply, Delete, Remove or Trash is refused by name first. One press at a time; it
 * returns once the new entry's boxes are on the page (polled, with a limit), or says why not.
 */
globalThis.JWAdd = (() => {
  const ADD = /^\+?\s*add(?: another| more| one)?\s*$/i;
  const NEVER = /\b(save|continue|next|submit|back|apply|delete|remove|trash|cancel|finish|send|upload)\b/i;
  // certifications: Workday's "Certifications" or a tenant's own heading for it ("Professional Certifications & Required
  // Documentation"), and each entry's ("Certification 2")
  const SECTIONS = { work: /\b(work|employment)\s+(experience|history)\b/i, education: /^education(\s+\d+)?$/i, cert: /\bcertifications?\b/i,
    language: /^(my )?languages?( skills)?(\s+\d+)?$/i, website: /^(my |personal )?web ?sites?(\s+\d+)?$/i };
  const NAMES = { work: 'work experience', education: 'education', cert: 'certifications', language: 'languages', website: 'websites' };
  const HEADINGS = 'h1, h2, h3, h4, h5, h6, [role="heading"]';
  const WAIT_MS = 6000;

  const nameOf = (el) => (el.getAttribute('aria-label') || el.textContent || '').replace(/\s+/g, ' ').trim();
  const shown = (el) => el.isConnected && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const boxes = () => [...document.querySelectorAll('input:not([type=hidden]), textarea, select')].filter(shown);

  /** The text of the last heading before `el` in the page. */
  function headingAbove(el) {
    let found = '';
    for (const h of document.querySelectorAll(HEADINGS)) {
      if (!(h.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) || h.contains(el)) break;
      found = (h.textContent || '').replace(/\s+/g, ' ').trim();
    }
    return found;
  }

  /** Whether this very button may be pressed for `kind`: its name and kind, not where it is. */
  function allowed(el, kind) {
    if (!el.matches('button, [role="button"]') || el.matches('a, [type="submit"]') || el.disabled || el.getAttribute('aria-disabled') === 'true') return false;
    const name = nameOf(el);
    return ADD.test(name) && !NEVER.test(name) && SECTIONS[kind] && SECTIONS[kind].test(headingAbove(el));
  }

  /** The add button of the section (the last one: a list ends with its own), or null. */
  function find(kind) {
    const all = [...document.querySelectorAll('button, [role="button"]')].filter((el) => shown(el) && allowed(el, kind));
    return all[all.length - 1] || null;
  }

  /** Press it once and wait for new boxes: { ok, added } or { ok: false, error }. */
  async function press(kind) {
    const button = find(kind);
    if (!button) return { ok: false, error: `The page shows no Add or Add Another button under ${NAMES[kind] || kind}.` };
    const before = new Set(boxes());
    button.click();
    const end = Date.now() + WAIT_MS;
    while (Date.now() < end) {
      const fresh = boxes().filter((n) => !before.has(n));
      if (fresh.length) return { ok: true, added: fresh.length };
      await new Promise((r) => setTimeout(r, 50));
    }
    return { ok: false, error: `Pressed ${nameOf(button)}, but no new boxes showed up.` };
  }

  /** The sections jobwatch may add nothing to and that have none yet: each one's heading, under a plain Add button (a
   * section that has entries says Add Another), e.g. Projects, or Languages and Websites with nothing on file (the
   * panel drops those two when it has entries to add). Read only: named as passed over, never silent. */
  function others() {
    const known = [SECTIONS.work, SECTIONS.education, SECTIONS.cert];
    const out = [];
    for (const el of document.querySelectorAll('button, [role="button"]')) {
      if (!shown(el) || el.matches('a, [type="submit"]') || !/^\+?\s*add\s*$/i.test(nameOf(el))) continue;
      const heading = headingAbove(el);
      if (heading && !known.some((re) => re.test(heading)) && !out.includes(heading)) out.push(heading);
    }
    return out;
  }

  return { find, press, allowed, others };
})();
