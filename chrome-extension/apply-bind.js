/**
 * Which job a tab was opened for. The person pressed Apply on a job's card in jobwatch's own page: the form opens in a
 * new tab, and from then on that tab is that job's, whatever host the employer's form moves to (a login page, an
 * applicant-profile page, a query-only address). The page says which job it opened (page-bridge.js, one message just
 * before the tab opens) and this module pairs that with the tab Chrome reports as opened by that page, in whichever
 * order the two arrive. The scan then tells jobwatch the job's key (GET /ext/context?job=), and jobwatch keeps the
 * form's address on the job.
 *
 * Kept per tab in chrome.storage.session (the service worker may stop in between), dropped when the tab closes or six
 * hours pass. A tab the person opens any other way is bound to nothing, so a page nobody opened from a card is matched
 * as before: by its address, then by its company and title.
 */

const KEY = (tabId) => `opened:${tabId}`;
const PENDING = 'applyPending'; // { key, from, win, at }: a card's Apply was pressed on tab `from` (in window `win`), its tab not seen yet
const CHILD = 'applyChild'; // { tab, from, win, at }: a tab opened (by tab `from`, 0 when Chrome doesn't say), its card not heard yet
const PAIR_MS = 10 * 1000; // the click and the new tab arrive within moments of each other
const BLIND_MS = 3 * 1000; // a tab that names no opener (a link written noopener) is the press's only when it follows it this closely, in its window
export const BOUND_MS = 6 * 60 * 60 * 1000;

let chain = Promise.resolve(); // the two events are handled one at a time, so neither misses the other
const alone = (fn) => (chain = chain.then(fn, fn));

const store = chrome.storage.session;
const fresh = (x) => !!x && Date.now() - x.at < PAIR_MS;

/** Whether this pressed card's tab is this new tab: opened by the page that pressed, or (no opener said) in its window
 * within moments after the press, never before it: a tab that was already there is not the press's. */
const pair = (pending, child) => fresh(pending) && fresh(child) &&
  (child.from ? child.from === pending.from : child.win === pending.win && child.at >= pending.at && child.at - pending.at < BLIND_MS);

async function bind(tab, key) {
  await store.set({ [KEY(tab)]: { key, at: Date.now() } });
  await store.remove([PENDING, CHILD]);
}

/** jobwatch's page says the person pressed Apply on this job's card (the caller has checked it is their own page). */
export function applyPressed(key, from, win) {
  return alone(async () => {
    if (!key || !from) return;
    const pending = { key, from, win, at: Date.now() };
    const child = (await store.get(CHILD))[CHILD];
    if (pair(pending, child)) return bind(child.tab, key);
    await store.set({ [PENDING]: pending });
  });
}

/** Chrome made a tab; one a page opened may be the one its Apply press is waiting for. */
export function tabOpened(tab) {
  return alone(async () => {
    if (!tab || !tab.id) return;
    const child = { tab: tab.id, from: tab.openerTabId || 0, win: tab.windowId, at: Date.now() };
    const pending = (await store.get(PENDING))[PENDING];
    if (pair(pending, child)) return bind(tab.id, pending.key);
    await store.set({ [CHILD]: child });
  });
}

/** The key of the job this tab was opened for, '' when it was not opened from a card (or long ago). */
export async function jobFor(tabId) {
  const got = (await store.get(KEY(tabId)))[KEY(tabId)];
  return got && Date.now() - got.at < BOUND_MS ? got.key : '';
}

export function forget(tabId) {
  return store.remove(KEY(tabId));
}

chrome.tabs.onCreated.addListener((tab) => { tabOpened(tab); });
chrome.tabs.onRemoved.addListener((tabId) => { forget(tabId); });
