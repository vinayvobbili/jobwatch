/* Copied from chrome-extension/logic-match.js by scripts/try_demo.py build: don't edit here. */
/**
 * Which earlier answer a new question asks for, when its words alone can't say: "What is your notice period?" and "When
 * could you start?" share no word, and "Years of Python experience" reads much like "Years of Java experience". A
 * model judges (POST /ext/match, jobwatch/questionmatch.py), from the questions' wording alone, and its verdict is kept
 * there; the extension asks for verdicts with each read of a form and never waits for one. Until a verdict is kept,
 * the words decide (matchPastAnswer). A model's match goes through the same checks as a match by words (no legal,
 * secret or who-you-are answer, one that fits the field) and is offered unticked, to check. Part of logic.js's `JW`.
 */
(function (root) {
  'use strict';
  const JW = root.JW;
  const { classify, IDENTITY, isLegal, isSecretField, normalize, SHOW_MIN, tokens } = JW;
  const { GENERIC, fitsShape, matchPastAnswer } = JW; // logic-entries.js

  /** Whether a model may match this question to an earlier one: not a sub-label, a one-word, legal or secret one. */
  function mayMatch(question) {
    const q = normalize(question);
    return !!q && !GENERIC.test(q) && tokens(question).size > 1 && !isLegal(question) && !isSecretField({ question });
  }

  /** The earlier answers a model may match to: answered, and none about your legal standing or who you are. */
  const matchable = (a) => a && a.question && String(a.answer || '').trim() && mayMatch(a.question)
    && !IDENTITY.has(classify(a.question));

  /**
   * What the model's kept verdict gives for `question`: undefined when it has none yet, null when it found no earlier
   * question asking the same (or that one's answer can't go in this field), else the earlier answer.
   * `mapped`: { [normalized new question]: { past, by } } from POST /ext/match, `past` '' for none.
   */
  function modelMatch(question, answers, shape, mapped) {
    const verdict = mapped && Object.prototype.hasOwnProperty.call(mapped, normalize(question)) ? mapped[normalize(question)] : undefined;
    if (!verdict || !mayMatch(question)) return undefined;
    if (!verdict.past) return null;
    const a = (answers || []).find((x) => matchable(x) && normalize(x.question) === normalize(verdict.past));
    if (!a || (shape && !fitsShape(shape, String(a.answer).trim()))) return null;
    return { ...a, score: SHOW_MIN, by: verdict.by || 'a model' };
  }

  /** The earlier answer for a new question: the model's kept verdict when there is one and the words differ, else the
   * closest by words. A verdict for the same earlier question keeps the match by words (and its score). */
  function pastAnswer(question, answers, shape, mapped) {
    const byWords = matchPastAnswer(question, answers, shape);
    if (byWords && normalize(byWords.question) === normalize(question)) return byWords;
    const judged = modelMatch(question, answers, shape, mapped);
    if (judged === undefined) return byWords;
    if (judged && byWords && normalize(judged.question) === normalize(byWords.question)) return byWords;
    return judged;
  }

  /** What to ask the model about, for a plan's rows: { questions, past }, the wording only. `questions` are the rows
   * whose earlier answer is looked for (buildPlan's askMatch) and that no earlier question words exactly; `past` the
   * earlier questions they may match, each once. Empty when there is nothing to ask. */
  function matchAsks(items, answers) {
    const past = [...new Map((answers || []).filter(matchable).map((a) => [normalize(a.question), String(a.question).trim()])).values()];
    const same = new Set(past.map(normalize));
    const questions = past.length ? [...new Set((items || []).filter((it) => it.askMatch && mayMatch(it.question)
      && !same.has(normalize(it.question))).map((it) => String(it.question).trim()))] : [];
    return questions.length ? { questions, past } : { questions: [], past: [] };
  }

  /** POST /ext/match's answer as modelMatch takes it: { [normalized question]: { past, by } }, a verdict per question. */
  function mappedFrom(matches) {
    const out = {};
    for (const m of matches || []) {
      if (m && m.question && m.known) out[normalize(m.question)] = { past: String(m.past || ''), by: String(m.by || '') };
    }
    return out;
  }

  Object.assign(JW, { mayMatch, modelMatch, pastAnswer, matchAsks, mappedFrom });
})(typeof globalThis !== 'undefined' ? globalThis : this);
