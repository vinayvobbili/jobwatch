/* Copied from chrome-extension/logic-rows.js by scripts/try_demo.py build: don't edit here. */
/** The review plan's rows: the pay figure, how sure a row is, what waits for a click. Part of logic.js's `JW`, loaded before logic-plan.js. */
(function (root) {
  'use strict';
  const JW = root.JW;
  const { ASK_FIRST, EEO, normalize, optionIndex } = JW;

  // --- the pay figure (jobwatch/paysuggest.py picks it; these say where it may go) ---------------------------------

  const PAY_HELD = /\b(current|currently|present|previous|prior|last|most recent|recent|latest|existing|former|history|today|right now)\b/;
  const PAY_RATE = /\b(hour|hourly|hr|per day|daily|day rate|week|weekly|month|monthly|(?:pay|billing|bill) rate|(?:desired|expected|target|preferred|requested|ideal) rate|rate (?:expectations?|requirements?))\b/;
  const PAY_CURRENCY = /€|£|¥|₹|\b(eur|euros?|gbp|pounds?|cad|aud|inr|rupees?|lakhs?|lpa|chf|sek|nok|dkk|pln|jpy|yen|sgd|nzd|mxn|brl|zar|ctc)\b/;

  /** Why a pay question takes no suggested figure, '' when it may: the pay you have or had is yours to give, and a
   * rate or another currency is never converted to. */
  function payHeld(question) {
    const q = normalize(question);
    const raw = String(question || '').toLowerCase();
    if (PAY_HELD.test(q)) return 'It asks for the pay you have or had: yours to give, never suggested.';
    if (PAY_RATE.test(q)) return 'It asks for a rate, not a yearly salary: jobwatch never converts, so it suggests nothing.';
    if (PAY_CURRENCY.test(raw) && !/\b(usd|us dollars?)\b|\$/.test(raw)) return 'It asks in another currency: jobwatch never converts, so it suggests nothing.';
    return '';
  }

  /** The figures a choice names, in dollars: "$150K - $175K" -> [150000, 175000]; a bare 150 beside a K is 150000. */
  function bandFigures(text) {
    const t = String(text || '').toLowerCase().replace(/,/g, '');
    const found = [...t.matchAll(/(\d+(?:\.\d+)?)\s*(k|m)?/g)];
    const thousands = found.some((m) => m[2] === 'k');
    return found.map((m) => Math.round(Number(m[1]) * (m[2] === 'm' ? 1e6 : m[2] === 'k' || (thousands && Number(m[1]) < 1000) ? 1000 : 1)));
  }

  /** Which choice's band holds the figure, -1 when none does. */
  function payOption(n, options) {
    return (options || []).findIndex((o) => {
      const t = String(o).toLowerCase();
      const [a, b] = bandFigures(o);
      if (a === undefined) return false;
      if (b !== undefined) return n >= Math.min(a, b) && n <= Math.max(a, b);
      if (/\b(under|less than|below|up to)\b|</.test(t)) return /\bup to\b/.test(t) ? n <= a : n < a;
      if (/\b(over|more than|above|at least|or more|plus)\b|\+|>/.test(t)) return n >= a;
      return n === a;
    });
  }

  /** The suggested figure as this field takes it: digits for a box, the band holding it for a choice, '' for none. */
  function payValue(n, f) {
    if (!n || f.kind === 'checkbox' || f.kind === 'checkboxes') return '';
    if (!JW.isChoice(f)) return String(Math.round(n));
    const i = payOption(n, f.options);
    return i < 0 ? '' : f.options[i];
  }

  /** Why an answer is offered but not filled until accepted, in words for the row. */
  function whyCheck(item, key, sure) {
    if (ASK_FIRST.has(key)) return 'Pay: check the number before it goes in.';
    if (item.source === 'past' && item.legal) return `Your answer to "${item.matched.question}" on an earlier application: a legal answer, so check it before it goes in.`;
    if (item.source === 'past' && item.matched.by) return `${item.matched.by} matched this to your answer to "${item.matched.question}": check it asks the same.`;
    if (item.source === 'past') return `From your answer to "${item.matched.question}", ${Math.round(item.matched.score * 100)}% alike: check it fits this job.`;
    if (item.source === 'details' && !sure) return "A guess from the field's name: check it's the right box.";
    return 'Check it before it goes in.';
  }

  /**
   * Where a row goes in the review panel, decided once when the plan is built:
   * 'ready'  a sure answer: Fill fills it (any row can be skipped);
   * 'check'  an answer that may not fit (a weaker past answer, a guess, the pay): filled only once accepted;
   * 'need'   no answer: yours to type (typing includes it) or, for a file, to attach yourself;
   * 'left'   the page has a value already, or the field is left as it is (To, at the job you have now).
   */
  function tierOf(item) {
    if (item.filled || item.leave) return 'left';
    if (item.checked) return 'ready';
    return item.value ? 'check' : 'need';
  }

  /**
   * What the resume row says of the file it attaches: { tag, text }. `resume` is jobwatch's (/ext/context), `using`
   * 'general' when the person swapped in the general one, `why` what kept it from being tailored.
   * tag: 'tailored' (prepared for this job), 'auto' (an auto draft), 'general', 'none'.
   */
  function resumeLabel(resume, using, why) {
    if (!resume || !resume.name) return { tag: 'none', text: 'No resume in jobwatch: attach one yourself, or add one in jobwatch Settings > Resume.' };
    if (using === 'general' || !resume.tailored) return { tag: 'general', text: `Your general resume, not tailored for this job${why ? `: ${why}` : '.'}` };
    if (resume.auto_draft) return { tag: 'auto', text: resume.review || "Not ready: its headline and summary weren't written for this job. Approve or edit them in jobwatch's Prepare dialog first." };
    return { tag: 'tailored', text: 'Tailored for this job.' };
  }

  /** The resume score's line (POST /ext/resume-score): the score once it's in, else plainly not ready, with how long it has run. */
  function scoreLine(s, nowMs) {
    if (!s) return '';
    // a posting that names no must-haves gets no "must-haves 0 of 0"
    if (s.score) return `Resume score ${s.score.score}/100${s.score.total ? `, must-haves ${s.score.met} of ${s.score.total}` : ''}`;
    if (s.running) {
      const since = s.since ? Date.parse(s.since) : NaN;
      return `Resume score not ready yet: scoring${Number.isNaN(since) ? '' : ` for ${JW.elapsedLabel((nowMs - since) / 1000)}`} (often 10 minutes or more)`;
    }
    return s.error ? `No resume score: ${s.error}` : 'No resume score yet.';
  }

  /** A choice field that already shows the option our value picks (Fill chose it, or you did): nothing is left to fill. */
  function holdsValue(item) {
    return (item.kind === 'combobox' || item.kind === 'select') && !!item.current && !!item.value && optionIndex(item.value, [item.current]) >= 0;
  }

  /** Whether Fill fills the row now: it has a value, isn't skipped, held (a resume still being built) or filled already,
   *  and is sure or accepted (typed in, or Use pressed). One the page refused (Fill tried, and its own retry) is not
   *  tried again by the next press: it is the person's, in Need you with why, until they change its answer. */
  function willFill(item) {
    // waiting: held for the person's own click on the panel's card (Settings > Wait for my click), never by Fill
    if (item.skipped || item.hold || item.waiting || (item.result && item.result.ok) || holdsValue(item) || !String(item.value == null ? '' : item.value).trim()) return false;
    if (item.result && !item.result.ok && !item.result.kept) return false;
    // a file goes in only as the resume, or a certificate file registered for that certification (certs.js)
    if (item.kind === 'file' && item.source !== 'resume' && !(item.source === 'cert' && item.certId)) return false;
    return !!(item.checked || item.accepted);
  }

  /** How closely a suggested answer wants checking, the colour of its tag: 'green' when something of the person's own
   * backs it (the quoted line behind a draft, or their jobwatch details), 'amber' when nothing quoted does (an essay,
   * the pay figure, autofill.py's "Nothing in your resume ... shows any of the others"). */
  function markTone(item) {
    if (item.source === 'pay') return 'amber';
    if (item.source !== 'draft') return 'green';
    if (item.derived) return 'amber'; // years counted from dates: a quoted line shows the thing, the count is jobwatch's
    return item.fact && !item.fact.startsWith('Nothing in your resume') ? 'green' : 'amber';
  }

  /** Where on jobwatch's own page a tag's source is (a draft's `cites`, or the person's details): the URL's hash, or
   * '' for nothing that can be opened. */
  function citeHash(cite) {
    const kind = cite && cite.kind;
    if (kind === 'details') return '#set-applicant';
    if (!['resume', 'story', 'answer'].includes(kind)) return '';
    return `#cite/${[kind, cite.id, cite.quote, cite.at].map((x) => encodeURIComponent(String(x || ''))).join('/')}`;
  }

  /** The side panel's "Next:" line. Before a press (a form the extension read again by itself): fill. After one: what
   * is left, in order (check what went in, press Put in form for what waits for your click, answer what needs you),
   * then the page's own button (`next`, its words, or none known). `going`: suggestions are still coming. */
  function nextStep({ toFill = 0, filling = false, filled = 0, marked = 0, waiting = 0, need = 0, going = false, next = '' } = {}) {
    if (filling) return 'wait a moment while the answers go in.';
    if (toFill) return 'fill these in, then check them.';
    const press = next ? `press ${next} on the page` : 'send it with the page\'s own button';
    const left = [
      marked ? 'check the tagged answers' : filled ? 'check the filled answers' : '',
      waiting ? `press Put in form for ${waiting === 1 ? 'the answer' : `the ${waiting} answers`} waiting for your click` : '',
      need ? 'answer what needs you' : '',
    ].filter(Boolean);
    const todo = left.length > 1 ? `${left.slice(0, -1).join(', ')} and ${left[left.length - 1]}` : left[0] || 'check the page';
    return going ? `${todo}; answers are still being suggested, so wait for them before you ${press}.` : `${todo}, then ${press}.`;
  }

  /** The rows Fill tried and the page didn't take, each with why: [{ question, error }], so the panel says what is left
   * after a press rather than only how many. */
  function didntTake(items) {
    const need = new Set(leftBlank(items)); // a required one is in Need you, with the same why: said once
    return (items || []).filter((it) => it.result && !it.result.ok && !it.result.kept && !it.filled && !it.skipped && !need.has(it))
      .map((it) => ({ question: String(it.question || '(no label)').replace(/\s+/g, ' ').trim(), error: it.result.error || 'The page did not take it' }));
  }

  /** The rows the form will be sent without unless you answer them: required ones and legal questions with nothing
   * on the page and nothing Fill will put there, and any row the plan left to you with a reason (`left`: a start date
   * never guessed, a date the profile has only the month of, the home address), required or not. */
  function leftBlank(items) {
    return (items || []).filter((it) => (it.required || it.legal || it.left) && !it.filled && !it.byHand && !it.leave && !it.waiting && !(it.result && it.result.ok) && !willFill(it));
  }

  /** The page says which of a frame's fields hold an answer now ({ f1: true }): a listed row the person answered
   * there leaves "Need you", and comes back if they empty it. Returns the rows that changed. */
  function answeredOnPage(items, frame, fields) {
    const listed = new Set(leftBlank(items));
    return (items || []).filter((it) => {
      const [at, id] = String(it.id).split(':');
      if (String(frame) !== at || !(id in fields)) return false;
      if (!(fields[id] ? listed.has(it) : it.byHand)) return false;
      it.byHand = !!fields[id];
      return true;
    });
  }

  /** A file taken off its box (jobwatch's Remove, or the page's own): the row holds nothing of what was read or
   * filled before, and nothing goes back in until the person asks. */
  function fileRemoved(item) {
    return Object.assign(item, { filled: false, current: '', listed: '', result: null, accepted: false, skipped: true, removed: true });
  }

  /** The page's word on the upload boxes that showed a file and no longer do ({ f1: true }): their rows are emptied.
   * Returns the rows that changed. */
  function emptiedOnPage(items, frame, emptied) {
    return (items || []).filter((it) => {
      const [at, id] = String(it.id).split(':');
      if (String(frame) !== at || !(emptied || {})[id] || !(it.filled || (it.result && it.result.ok))) return false;
      fileRemoved(it);
      return true;
    });
  }

  /** Settings > Wait for my click: { pay, selfId }. Pay waits unless turned off; self-identification only when turned
   * on (Fill is already the person's click). */
  function holdChoice(stored) {
    const s = stored && typeof stored === 'object' ? stored : {};
    return { pay: s.pay !== false, selfId: s.selfId === true };
  }

  /** Whether a row waits for the person's click on the panel's card: never written to the page by a scan, a
   * suggestion or Fill. Only an answer jobwatch has, for a field the page left empty. */
  function waitsForClick(item, hold) {
    if (!item || item.filled || !String(item.value == null ? '' : item.value).trim()) return false;
    return (hold.pay && item.key === 'salary') || (hold.selfId && EEO.has(item.key));
  }
  Object.assign(JW, { payHeld, payOption, payValue, whyCheck, tierOf, resumeLabel, scoreLine, holdsValue, willFill, markTone,
    citeHash, nextStep, didntTake, leftBlank, answeredOnPage, fileRemoved, emptiedOnPage, holdChoice, waitsForClick });
})(typeof globalThis !== 'undefined' ? globalThis : this);
