/**
 * Service worker half of learning from what the person types by hand (learn.js is the page half): the answers they
 * typed or chose themselves go to their own jobwatch (POST /ext/learn), which keeps them in the job's package. Off when
 * the "Remember what I type by hand" setting (options page, default on) is unticked. The values are sent nowhere else,
 * never to a model, and are not logged.
 */
import { api, getSettings } from './lib.js';

/** The setting, on unless it was unticked. */
export async function learningOn() {
  const { learnTyped } = await chrome.storage.local.get('learnTyped');
  return learnTyped !== false;
}

/** Keep the answers typed by hand on this page. A jobwatch without /ext/learn, or none running, just doesn't keep them:
 * the whole form is kept at Submit anyway. */
export async function keepTyped(msg, sender) {
  const pairs = Array.isArray(msg.pairs) ? msg.pairs.filter((p) => p && typeof p.question === 'string' && typeof p.answer === 'string') : [];
  const url = (sender.tab && sender.tab.url) || sender.url || '';
  if (!pairs.length || !url || !(await learningOn()) || !(await getSettings()).token) return { saved: false };
  try {
    const got = await api('/ext/learn', { method: 'POST', body: { url, answers: pairs } });
    if (got.saved) await noteLearned(sender.tab && sender.tab.id, got.key);
    return got;
  } catch {
    return { saved: false };
  }
}

// --- the panel's "Learned from you" list (panel-learned.js) ------------------------------------------------------

/** Where this tab's job is noted: its panel reads the list again when this changes, and a thank-you page's address,
 * which is no job's, still finds it. */
export const learnedKey = (tabId) => `learned:${tabId}`;

export async function noteLearned(tabId, key) {
  if (tabId && key) await chrome.storage.session?.set({ [learnedKey(tabId)]: { key, at: Date.now() } });
}

export async function learnedList(tabId) {
  const tab = await chrome.tabs.get(tabId).catch(() => null);
  const noted = (await chrome.storage.session.get(learnedKey(tabId)))[learnedKey(tabId)];
  return api(`/ext/learned?${new URLSearchParams({ url: (tab && tab.url) || '', key: (noted && noted.key) || '' })}`);
}

/** Edit, "Don't reuse" or Undo on one row: {key, question, action, answer}. Answers with the list afterwards. */
export function learnedAct({ key, question, action, answer }) {
  return api('/ext/learned', { method: 'POST', body: { key, question, action, answer } });
}
