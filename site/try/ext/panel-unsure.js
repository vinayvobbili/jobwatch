/* Copied from chrome-extension/panel-unsure.js by scripts/try_demo.py build: don't edit here. */
/**
 * The side panel's "Did you submit?" card: Submit was pressed and no page has said it went through, so the person is
 * asked rather than nothing happening. It reads the tab's pending application (background.js `captured`), which goes
 * once it is recorded. sidepanel.js says which tab is followed.
 */
globalThis.JWUnsure = (() => {
  const AFTER_MS = 8000; // a confirmation usually shows within a few seconds
  const MAX_MS = 30 * 60 * 1000; // as long as background.js keeps a pending application
  let tabId = null;
  let timer = 0;

  const key = () => `pending:${tabId}`;

  function button(id, text, onclick) {
    return Object.assign(document.createElement('button'), { id, className: 'link', type: 'button', textContent: text, onclick });
  }

  async function draw() {
    clearTimeout(timer);
    const box = document.getElementById('unsure');
    const session = globalThis.chrome?.storage?.session;
    const p = tabId && session ? (await session.get(key()))[key()] : null;
    // only a form something was put in: a posting's own "Apply" button also counts as a press. A thank-you page
    // after a form with no name or resume box (background.js record, `held`) is asked about too, never recorded unasked
    const sent = !!p && p.submitted && !!p.pressedAt && Date.now() - p.at < MAX_MS && !!((p.pairs || []).length || (p.files || []).length || p.held);
    const wait = sent ? p.pressedAt + AFTER_MS - Date.now() : 0;
    box.hidden = !sent || wait > 0;
    if (wait > 0) timer = setTimeout(draw, wait);
    if (box.hidden) return box.replaceChildren();
    const yes = button('unsure-yes', 'Mark as applied', () => {
      yes.disabled = true;
      chrome.runtime.sendMessage({ type: 'markSubmitted', tabId });
    });
    const no = button('unsure-no', p.held ? 'No' : 'Not yet', () => session.set({ [key()]: { ...p, submitted: false } }));
    const words = Object.assign(document.createElement('div'), {
      className: 'q', textContent: p.held
        ? 'Was this a job application? The page thanked you, but jobwatch read no name or resume box on this form.'
        : 'Did you submit? The page showed no confirmation jobwatch could read.',
    });
    box.replaceChildren(words, yes, no);
  }

  globalThis.chrome?.storage?.onChanged?.addListener((changes, area) => {
    if (area === 'session' && tabId && key() in changes) draw();
  });

  return {
    follow(id) {
      tabId = id;
      draw();
    },
  };
})();
