/**
 * The little of chrome.* that the extension's page.js uses, for the demo: it is "alive" and its messages (a suggestion
 * edited or confirmed, the form being sent) go to the demo's panel in the page around this frame, not to an
 * extension. Nothing leaves the tab.
 */
(function () {
  'use strict';
  const toPanel = (message) => {
    try { if (window.parent && window.parent.JWTry) window.parent.JWTry.onMessage(message); } catch { /* opened on its own */ }
  };
  // A tab has nothing around it to scroll; this frame does. Bringing a field into view scrolls this form only, as it
  // would in its own tab, never the demo page around it.
  Element.prototype.scrollIntoView = function (opts) {
    const r = this.getBoundingClientRect();
    window.scrollTo({ top: window.scrollY + r.top - (window.innerHeight - r.height) / 2, behavior: (opts && opts.behavior) || 'auto' });
  };
  globalThis.chrome = {
    runtime: { id: 'jobwatch-demo', sendMessage: (message) => { setTimeout(() => toPanel(message), 0); return Promise.resolve(); } },
  };
})();
