/**
 * The little of chrome.* that the extension's page.js uses, for the demo: it is "alive" and its messages (a suggestion
 * edited or confirmed, the form being sent) go to the side panel beside this frame, not to an extension. Nothing
 * leaves the tab.
 */
(function () {
  'use strict';
  // to the demo's stand-in service worker in the side panel's frame (panel-bg.js), and to the tour (try.js)
  const toPanel = (message) => {
    try {
      const panel = window.parent.document.getElementById('panel-frame');
      if (panel && panel.contentWindow.JWDemoBg) panel.contentWindow.JWDemoBg.fromPage(message);
      if (window.parent.JWTry) window.parent.JWTry.onMessage(message);
    } catch { /* opened on its own */ }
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
