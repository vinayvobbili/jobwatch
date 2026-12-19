/* Copied from chrome-extension/panel-frames.js by scripts/try_demo.py build: don't edit here. */
/**
 * The side panel's "Allow this site" card: part of the form sits in a frame from another site (an ATS form embedded in
 * a company's careers page), which Chrome opens to the extension only with the person's OK for that site. The card
 * names the site, and its button asks Chrome for that one site alone (an optional host permission, asked for on the
 * click and never at install); once allowed, the form is read again. background.js `framesToAllow` says which sites.
 */
globalThis.JWFrames = (() => {
  const box = () => document.getElementById('frames');

  function clear() {
    const b = box();
    if (!b) return;
    b.hidden = true;
    b.replaceChildren();
  }

  /** Offer `origins` (['https://boards.example.com'], one button each); `again()` reads the form once one is allowed. */
  function offer(origins, again) {
    const b = box();
    if (!b || !(origins || []).length) return clear();
    const host = (o) => o.replace(/^https?:\/\//, '');
    const words = Object.assign(document.createElement('div'), {
      className: 'q', textContent: `Part of this form is in a frame from ${origins.map(host).join(', ')}. jobwatch can read and fill it once you allow that site: Chrome asks you, for that site only.`,
    });
    const buttons = origins.map((o) => Object.assign(document.createElement('button'), {
      className: 'link', type: 'button', textContent: `Allow ${host(o)}`,
      onclick: async (e) => {
        e.target.disabled = true;
        // straight from the click: Chrome asks only during the person's own press
        const ok = await chrome.permissions.request({ origins: [`${o}/*`] }).catch(() => false);
        if (!ok) {
          e.target.disabled = false;
          return;
        }
        clear();
        again();
      },
    }));
    b.replaceChildren(words, ...buttons);
    b.hidden = false;
  }

  return { offer, clear };
})();
