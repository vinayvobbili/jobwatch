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
    return await api('/ext/learn', { method: 'POST', body: { url, answers: pairs } });
  } catch {
    return { saved: false };
  }
}
