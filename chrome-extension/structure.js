/**
 * "Copy what jobwatch sees": the form's structure with everything of the person's taken out, so it can be sent with one
 * click when a site's form isn't filled right, and become a test fixture. Tags, ids, roles, aria and data-automation-id
 * names stay (they are how a form is read); every value, every text but a label's, a heading's or a button's, and the
 * words of any attribute that could carry a name (a file's name, a chosen option) are replaced. Nothing leaves the
 * page by itself: the side panel puts the result on the clipboard when the person presses the button.
 */
globalThis.JWStructure = (() => {
  const DROP = 'script, style, noscript, svg, img, picture, video, audio, canvas, iframe, link, meta, template';
  // the elements whose own words are the form's wording (a label, a heading, a button), kept short
  const WORDS = 'label, legend, h1, h2, h3, h4, h5, h6, button, abbr, option, th, [role="heading"], [role="tab"], [role="option"]';
  // the data-* names that say what a Workday element is; any other data-* value could be an entry's own text
  const KEEP_DATA = /^data-(automation-id|testid|test|qa|uxi-element-id|uxi-widget-type)$/;
  const WORDY = /^(aria-label|aria-valuetext|aria-description|title|alt|placeholder)$/;
  const SHORT = 60;

  /** Words kept from a label or button: collapsed, short, and with long digit runs and addresses masked. */
  function words(text) {
    return String(text || '').replace(/\s+/g, ' ').trim().slice(0, 80)
      .replace(/[\w.+-]+@[\w-]+\.[\w.]+/g, 'a@b.c').replace(/\d{4,}/g, '####');
  }

  /** An attribute's value that may stay: a short label with no file name in it; the rest is replaced. */
  const wordyValue = (v) => (v.length <= SHORT && !/\.\w{2,5}\b/.test(v) ? words(v) : '...');

  function scrub(el) {
    for (const a of [...el.attributes]) {
      const n = a.name.toLowerCase();
      if (/^on/.test(n) || n === 'href' || n === 'src' || n === 'srcset' || n === 'style' || n === 'nonce') el.removeAttribute(a.name);
      else if (n === 'value' && el.tagName !== 'OPTION') el.removeAttribute(a.name);
      else if (n === 'aria-valuenow' || n === 'aria-valuetext' || n === 'aria-activedescendant') el.setAttribute(a.name, '');
      else if (WORDY.test(n)) el.setAttribute(a.name, wordyValue(a.value));
      else if (n.startsWith('data-') && !KEEP_DATA.test(n)) el.setAttribute(a.name, '');
    }
    for (const child of [...el.childNodes]) {
      if (child.nodeType === 8) child.remove(); // comments
      else if (child.nodeType === 3) {
        if (!child.textContent.trim()) continue;
        child.textContent = el.matches(WORDS) || el.closest(WORDS) ? words(child.textContent) : '...';
      } else if (child.nodeType === 1) {
        if (child.matches(DROP)) child.remove();
        else scrub(child);
      }
    }
  }

  /** The scrubbed structure of the form in this frame (the apply flow, else the page's forms, else its body), or ''
   * when the frame holds no field. One tag a line, so two copies differ line by line. */
  function snapshot() {
    if (!document.querySelector('input, select, textarea')) return '';
    const roots = [...document.querySelectorAll('[data-automation-id="applyFlowPage"], form')].filter((n, _, all) => !all.some((o) => o !== n && o.contains(n)));
    const parts = (roots.length ? roots : [document.body]).map((root) => {
      const copy = root.cloneNode(true);
      scrub(copy);
      return copy.outerHTML;
    });
    return parts.join('\n').replace(/></g, '>\n<').slice(0, 400000);
  }

  return { snapshot, words };
})();
