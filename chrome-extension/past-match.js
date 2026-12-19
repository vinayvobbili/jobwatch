/**
 * The earlier answers a form's question asks for in other words (logic-match.js): its questions' wording and the
 * earlier questions' wording go to jobwatch (POST /ext/match), never an answer, a profile fact or an id. jobwatch sends
 * back the verdicts a model already gave and asks about the rest in the background, so a read of the form never waits
 * on a model: until a verdict is kept, the words decide, and the next read (Refresh, the next step) gets it. An older
 * jobwatch without the call, or none reachable, leaves the plan as the words made it.
 */
import { api } from './lib.js';

const MATCH_TIMEOUT_MS = 5_000; // the kept verdicts only: jobwatch answers from a file

/** The model's kept verdicts for `items` (JW.buildPlan's rows) as buildPlan's `mapped`, or null when none changes a row. */
export async function matchedPast(items, answers, settings) {
  const { questions, past } = globalThis.JW.matchAsks(items, answers);
  if (!questions.length) return null;
  try {
    const got = await api('/ext/match', { method: 'POST', settings, timeout: MATCH_TIMEOUT_MS, body: { questions, past } });
    const mapped = globalThis.JW.mappedFrom(got.matches);
    return Object.keys(mapped).length ? mapped : null;
  } catch {
    return null; // an older jobwatch, or no answer in time: the words decide
  }
}
