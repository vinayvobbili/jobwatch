/* Copied from chrome-extension/sidepanel.js by scripts/try_demo.py build: don't edit here. */
/**
 * The review panel, in Chrome's docked side panel. A view of the rows the service worker builds for the
 * active tab; scanning, filling and drafting all go back through the worker (background.js).
 *
 * It follows the active tab. When the person switches tabs or the tab loads another page, the rows are dropped
 * and a rescan is asked for, so a row never fills a form that is no longer on screen. A form that is replaced in
 * place (a multi-step application moving to its next step) is told by the page and scanned again. `?tab=<id>` pins
 * it to one tab (the end-to-end test opens this page in an ordinary tab and points it at the form's tab).
 *
 * Loaded last: the panel's own parts come before it in sidepanel.html (panel-base.js, panel-home.js, panel-rows.js,
 * panel-resume.js, panel-summary.js, panel-drafts.js, panel-import.js, panel-fill.js). They are classic scripts with
 * no wrapper, so they share one set of top-level names; this file starts the panel once they are all in.
 */
'use strict';
  // --- following the tab ---------------------------------------------------------------------------

  const CHANGED = 'This tab changed since the last scan. Press Fill this application to read it again.';

  function tabChanged() {
    if (state) idle(CHANGED);
    else if (replyState) idle('This tab changed since the draft was written. Press Draft reply to read the conversation again.');
    else if (resultState) idle('This tab changed since that was made. Press ATS check or Cover letter to do it for this page.');
  }

  if (!pinned) {
    chrome.tabs.onActivated.addListener(({ tabId: now }) => {
      if (now === tabId) return;
      tabId = now;
      showRecorded();
      if (!busy) idle(DEFAULT_IDLE);
    });
  }
  chrome.tabs.onUpdated.addListener((id, change) => {
    if (id !== tabId) return;
    if (change.status === 'loading' || change.url) {
      globalThis.JWFrames.clear(); // another page: its frames are offered by its own read
      tabChanged();
    }
    // the lead card and the lit tiles follow the page: its address, and its title (LinkedIn names a conversation late)
    if ((change.status === 'complete' || change.url || change.title) && !state && !replyState && !resultState && !busy && homeShown !== null) home(homeShown);
  });
  chrome.tabs.onRemoved.addListener((id) => {
    if (id === tabId) idle(DEFAULT_IDLE);
  });

  // A multi-step form that swaps its step in place (no navigation): the page says so, and the new step is read
  // again. Scanning only reads (answers come from jobwatch, nothing is drafted), so it is safe to repeat; if the
  // new step has no fields yet, the person is asked to scan once it is there.
  async function stepChanged() {
    if (!state || busy) return;
    const old = state;
    const id = tabId;
    await scan();
    if (state === old && id === tabId) idle(CHANGED);
  }

  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (msg && msg.type === 'formChanged' && sender.tab && sender.tab.id === tabId) stepChanged();
    if (msg && msg.type === 'suggestion' && sender.tab && sender.tab.id === tabId) suggestionChanged(`${sender.frameId}:${msg.id}`, msg.how);
    if (msg && msg.type === 'answered' && state && sender.tab && sender.tab.id === tabId) {
      for (const item of JW.answeredOnPage(state.items, sender.frameId, msg.fields)) redraw(item);
      for (const item of JW.emptiedOnPage(state.items, sender.frameId, msg.emptied)) {
        if (item.resumeField) drawResume();
        redraw(item);
      }
    }
    // the page confirmed the application: stop saying what to press, before jobwatch has finished recording it
    if (msg && msg.type === 'sent' && state && msg.tabId === tabId) {
      state.sent = true;
      drawSummary();
    }
    if (msg && msg.type === 'toast' && (!tabId || msg.tabId === tabId)) {
      toast(msg.text, msg.ok);
      if (msg.recorded) recordedCard(msg.recorded);
    }
    if (msg && JW.progressIsMine(msg, importing) && $('progress')) $('progress').textContent = msg.text;
    if (msg && msg.type === 'listRead' && msg.tabId === tabId && !busy && homeShown !== null) home(homeShown);
  });
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === 'local' && changes.settings && !busy && !state) init();
    // drafting turned on in Settings with a form already read: its questions are drafted now, no Rescan needed
    // (while the sure answers go in, too: the drafts fill other fields)
    if (area === 'local' && changes.autoDraft && changes.autoDraft.newValue === true && state && (!busy || state.filling)) { state.ask = null; suggestNow(); }
    if (area === 'local' && changes.passiveSeen && !busy && !state && !replyState && !resultState && homeShown !== null) home(homeShown); // the badge
  });

  $('options').addEventListener('click', (e) => {
    e.preventDefault();
    chrome.runtime.openOptionsPage();
  });

  async function init() {
    await checkPairing();
    idle(DEFAULT_IDLE);
    if (!tabId) tabId = ((await chrome.tabs.query({ active: true, currentWindow: true }))[0] || {}).id || null;
    showRecorded();
  }

  init();
