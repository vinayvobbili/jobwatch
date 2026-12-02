/**
 * The extension's thinking, with no DOM and no chrome.* in it, so node can test it
 * (tests/test_extension_logic.py): which applicant field a question is, which past
 * answer fits a new question, which option of a select to pick, whether a page
 * looks like a finished submission.
 *
 * A classic script on purpose: the content scripts are injected as files, and the
 * service worker and options page load it for the same `JW` object.
 */
(function (root) {
  'use strict';

  // [key, label, kind]: the applicant fields in API.md. jobwatch supplies them; they only fill what is still empty.
  const DETAIL_FIELDS = [
    ['first_name', 'First name', 'text'], ['last_name', 'Last name', 'text'], ['preferred_name', 'Preferred name', 'text'],
    ['email', 'Email', 'text'], ['phone', 'Phone', 'text'],
    ['city', 'City', 'text'], ['state', 'State', 'text'], ['country', 'Country', 'text'], ['postal_code', 'Postal code', 'text'],
    ['linkedin', 'LinkedIn', 'text'], ['github', 'GitHub', 'text'], ['website', 'Website', 'text'],
    ['work_authorized', 'Legally allowed to work in the job\'s country', 'yesno'],
    ['needs_sponsorship', 'Needs visa sponsorship, now or later', 'yesno'],
    ['relocate', 'Willing to relocate', 'yesno'],
    ['notice_period', 'Notice period', 'text'], ['salary', 'Salary expectation', 'text'],
    ['gender', 'Gender', 'eeo'], ['race', 'Race / ethnicity', 'eeo'], ['hispanic', 'Hispanic / Latino', 'eeo'],
    ['veteran', 'Veteran status', 'eeo'], ['disability', 'Disability', 'eeo'],
  ];
  const KEYS = DETAIL_FIELDS.map((f) => f[0]);
  const YESNO = new Set(DETAIL_FIELDS.filter((f) => f[2] === 'yesno').map((f) => f[0]));
  const EEO = new Set(DETAIL_FIELDS.filter((f) => f[2] === 'eeo').map((f) => f[0]));
  // Not kept as "answers" on a recorded application: who you are, and the voluntary questions.
  const IDENTITY = new Set(['first_name', 'last_name', 'preferred_name', 'full_name', 'email', 'phone', 'city', 'state',
    'country', 'postal_code', 'location', 'linkedin', 'github', 'website', ...EEO]);

  // Offered but never ticked for you: a pay number on a form is a negotiating move, so the person adds it on purpose.
  const ASK_FIRST = new Set(['salary']);

  const SHOW_MIN = 0.6; // a past question this alike is offered
  const HIGH = 0.85; // and one this alike starts ticked

  const STOP = new Set(('a an the is are was do does did you your yours to of in at for and or on with be will would can ' +
    'could have has what please we our us i my me this that it if as from by how any about').split(' '));

  function normalize(s) {
    return String(s == null ? '' : s).toLowerCase().replace(/[’']/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
  }

  function stem(w) {
    if (w.length > 5 && w.endsWith('ing')) return w.slice(0, -3);
    if (w.length > 4 && w.endsWith('ed')) return w.slice(0, -2);
    if (w.length > 4 && w.endsWith('es')) return w.slice(0, -2);
    if (w.length > 3 && w.endsWith('s')) return w.slice(0, -1);
    return w;
  }

  function tokens(s) {
    const out = new Set();
    for (const w of normalize(s).split(' ')) if (w && !STOP.has(w)) out.add(stem(w));
    return out;
  }

  /** How alike two questions read, 0..1 (Dice on their meaningful words). */
  function similarity(a, b) {
    const x = tokens(a), y = tokens(b);
    if (!x.size || !y.size) return 0;
    let both = 0;
    for (const w of x) if (y.has(w)) both++;
    return (2 * both) / (x.size + y.size);
  }

  // --- which applicant field a question is ------------------------------------------------

  // First hit wins, so the narrow ones come first. A null key is a question to leave alone.
  const RULES = [
    { key: 'hispanic', re: /\b(hispanic|latino|latina|latinx)\b/ },
    { key: 'veteran', re: /\bveteran\b|military service/ },
    { key: 'disability', re: /\bdisabilit(y|ies)\b/ },
    { key: 'race', re: /\b(race|ethnic\w*)\b/ },
    { key: null, re: /\bpronouns?\b|\bsexual orientation\b|\btransgender\b/ },
    { key: 'gender', re: /\b(gender|sex)\b/ },
    { key: 'work_authorized', not: /\b(requir\w*|need)\b.*\b(sponsor\w*|visa)\b/,
      re: /\b(legally|lawfully)\b.*\bwork\b|\bauthori[sz]ed\b.*\bwork\b|\beligible to work\b|\bwork authori[sz]ation\b|\bright to work\b/ },
    { key: 'needs_sponsorship', re: /\bsponsor\w*|\bvisa\b/ },
    { key: 'relocate', re: /\brelocat\w*/ },
    { key: 'notice_period', re: /\bnotice\b|\bearliest\b.*\bstart\b|\bstart date\b|\bwhen (can|could) you (start|join)\b|\bavailable to start\b/ },
    { key: 'salary', re: /\b(salary|compensation|remuneration)\b/ },
    { key: 'preferred_name', re: /\bpreferred (first )?name\b|\bnickname\b|\bgo by\b|\bname (you|youd|you would) prefer\b/ },
    { key: 'first_name', re: /\b(first|given) name\b|\bforename\b/ },
    { key: 'last_name', re: /\b(last|family) name\b|\bsurname\b/ },
    { key: 'full_name', re: /^(your |full |legal |candidate )*name$/ },
    { key: 'email', re: /\be ?mail\b/ },
    { key: 'phone', re: /\b(phone|mobile|cell|telephone)\b/ },
    { key: 'linkedin', re: /\blinkedin\b/ },
    { key: 'github', re: /\bgithub\b/ },
    { key: 'website', re: /\b(website|portfolio|personal (site|url)|blog)\b|\bother (url|link)s?\b/ },
    { key: 'postal_code', re: /\b(zip|postal|postcode)\b/ },
    { key: 'country', re: /\bcountry\b/ },
    { key: 'state', re: /\b(state|province)\b/ },
    { key: 'city', re: /\bcity\b|\btown\b/ },
    { key: 'location', re: /\blocation\b|\bwhere (are |do )?you (currently )?(based|located|live)\b|\bcurrent address\b/ },
  ];

  const AUTOCOMPLETE = { 'given-name': 'first_name', 'family-name': 'last_name', name: 'full_name', email: 'email',
    tel: 'phone', 'postal-code': 'postal_code', 'address-level2': 'city', 'address-level1': 'state', 'country-name': 'country' };

  function classify(text) {
    const t = normalize(text);
    if (!t) return null;
    for (const r of RULES) if (r.re.test(t) && !(r.not && r.not.test(t))) return r.key;
    return null;
  }

  /**
   * {key, sure} for a scanned field. `sure` is true when the question's own text says it;
   * a guess from the field's name or placeholder is not sure. Long questions are free text.
   */
  function classifyField(f) {
    const q = f.weak ? '' : f.question;
    const words = normalize(q).split(' ').filter(Boolean).length;
    const limit = f.kind === 'textarea' ? 8 : 30;
    if (words && words <= limit) {
      const key = classify(q);
      if (key) return { key, sure: true };
      if (RULES.some((r) => r.key === null && r.re.test(normalize(q)))) return { key: null, sure: false };
    }
    if (AUTOCOMPLETE[f.autocomplete]) return { key: AUTOCOMPLETE[f.autocomplete], sure: true };
    if (f.type === 'email') return { key: 'email', sure: true };
    if (f.type === 'tel') return { key: 'phone', sure: true };
    if (f.kind !== 'textarea' && words <= limit) {
      const key = classify(f.hint);
      if (key) return { key, sure: false };
    }
    return { key: null, sure: false };
  }

  // --- values ----------------------------------------------------------------------------

  /** What to put in the form for an applicant field, or '' when the details don't say. */
  function valueFor(key, d) {
    d = d || {};
    const get = (k) => String(d[k] || '').trim();
    if (key === 'full_name') return [get('first_name'), get('last_name')].filter(Boolean).join(' ');
    if (key === 'location') return [get('city'), get('state')].filter(Boolean).join(', ');
    const v = get(key);
    if (!v) return '';
    if (YESNO.has(key)) return /^y/i.test(v) ? 'Yes' : /^n/i.test(v) ? 'No' : '';
    if (EEO.has(key) && /^decline/i.test(v)) return 'Decline to answer';
    return v;
  }

  // --- options ---------------------------------------------------------------------------

  const DECLINE = /\b(decline|dont wish|do not wish|prefer not|rather not|choose not|not want to (answer|say|disclose|identify|state)|not to (answer|say|disclose|identify|state))\b/;
  const PLACEHOLDER = /^(select\b|please select|choose\b|pick\b|none selected|)$/;
  const ALIAS = { us: 'united states', usa: 'united states', 'united states of america': 'united states', uk: 'united kingdom' };
  const STATES = ('AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|FL Florida|' +
    'GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|KY Kentucky|LA Louisiana|ME Maine|MD Maryland|' +
    'MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|' +
    'NJ New Jersey|NM New Mexico|NY New York|NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|' +
    'RI Rhode Island|SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|' +
    'WV West Virginia|WI Wisconsin|WY Wyoming|DC District of Columbia').split('|')
    .map((s) => [s.slice(0, 2).toLowerCase(), s.slice(3).toLowerCase()]);

  function forms(v) {
    const out = new Set([v]);
    if (ALIAS[v]) out.add(ALIAS[v]);
    for (const [code, name] of STATES) {
      if (v === code) out.add(name);
      if (v === name) out.add(code);
    }
    return [...out];
  }

  /** Index of the option that says what `value` says, or -1. */
  function optionIndex(value, options) {
    const opts = options.map(normalize);
    const find = (test) => opts.findIndex((o) => !PLACEHOLDER.test(o) && test(o));
    const v = normalize(value);
    if (!v) return -1;
    if (/^(decline|prefer not|dont wish|do not wish|i do not wish)/.test(v)) return find((o) => DECLINE.test(o));
    const yn = v.match(/^(yes|no)\b/);
    if (yn) {
      const i = find((o) => new RegExp(`^${yn[1]}\\b`).test(o));
      if (i >= 0 || v === yn[1]) return i;
    }
    for (const f of forms(v)) {
      const i = find((o) => o === f);
      if (i >= 0) return i;
    }
    for (const f of forms(v)) {
      const re = new RegExp(`\\b${f}\\b`);
      const i = find((o) => re.test(o) && o.split(' ').length <= f.split(' ').length + 3);
      if (i >= 0) return i;
    }
    const want = [...tokens(v)];
    let best = -1, bestScore = 0.5;
    opts.forEach((o, i) => {
      if (PLACEHOLDER.test(o)) return;
      const s = similarity(v, o);
      if (s >= bestScore && want.every((w) => tokens(o).has(w))) { best = i; bestScore = s; }
    });
    return best;
  }

  // --- past answers ----------------------------------------------------------------------

  /** The earlier answer whose question reads most like `question`, or null. */
  function matchPastAnswer(question, answers) {
    let best = null;
    for (const a of answers || []) {
      if (!a || !a.question || !String(a.answer || '').trim()) continue;
      const score = similarity(question, a.question);
      if (score >= SHOW_MIN && (!best || score > best.score)) best = { ...a, score };
    }
    return best;
  }

  // --- the plan --------------------------------------------------------------------------

  const CHOICE = new Set(['select', 'radio', 'checkboxes', 'combobox', 'buttons']);
  const isChoice = (f) => CHOICE.has(f.kind) && f.options && f.options.length;

  function isResume(f) {
    const q = normalize(f.question);
    return f.kind === 'file' && /\b(resume|cv|curriculum)\b/.test(q + ' ' + normalize(f.hint)) && !/\bcover\b/.test(q);
  }

  const COVER = /\bcover (letter|note)\b|\bletter of (interest|motivation)\b|\bmotivation letter\b/;

  /**
   * The form's cover letter box among its scanned fields: { field } when a textarea is asked for one (an empty one
   * first), { file: true } when the form takes it only as a file to attach, and null when the form asks for none.
   * A one-line box ("Cover letter link") is not a place for a letter. The extension fills only a textarea, never a file.
   */
  function coverField(fields) {
    const asks = (f) => COVER.test(normalize(`${f.question} ${f.hint}`));
    const boxes = (fields || []).filter((f) => f.kind === 'textarea' && asks(f));
    boxes.sort((a, b) => (a.filled ? 1 : 0) - (b.filled ? 1 : 0));
    if (boxes.length) return { field: boxes[0] };
    return (fields || []).some((f) => f.kind === 'file' && asks(f)) ? { file: true } : null;
  }

  /**
   * One review row per scanned field. Ticked at the start only when it's a sure applicant-detail
   * match, the resume, or a past answer whose question reads almost the same (HIGH), on a field the page
   * hasn't already filled. Weaker past answers, drafts and guesses start unticked.
   * `opts.resume` is the resume's file name when jobwatch has one.
   */
  function buildPlan(fields, details, answers, opts) {
    return fields.map((f) => {
      const item = { id: f.id, kind: f.kind, question: f.question, options: f.options || [], required: !!f.required,
        filled: !!f.filled, current: f.current || '', key: null, source: 'none', value: '', checked: false, matched: null };
      if (f.kind === 'file') {
        if (isResume(f) && opts && opts.resume) Object.assign(item, { source: 'resume', value: opts.resume, checked: !f.filled });
        return item;
      }
      const { key, sure } = classifyField(f);
      const value = key ? valueFor(key, details) : '';
      if (value && !(isChoice(f) && optionIndex(value, f.options) < 0)) {
        Object.assign(item, { key, source: 'details', value });
      } else if (f.kind !== 'checkbox' && !(key && EEO.has(key))) {
        const m = matchPastAnswer(f.question, answers);
        if (m && !(isChoice(f) && optionIndex(String(m.answer), f.options) < 0)) {
          Object.assign(item, { source: 'past', value: String(m.answer).trim(),
            matched: { question: m.question, company: m.company || '', title: m.title || '',
              applied_at: m.applied_at || '', score: m.score } });
        }
      }
      item.checked = !f.filled && !ASK_FIRST.has(key) &&
        ((item.source === 'details' && sure) || (item.source === 'past' && item.matched.score >= HIGH));
      return item;
    });
  }

  // --- a finished submission -------------------------------------------------------------

  const SUCCESS = new RegExp('\\b(thank you for (applying|your application|your interest|submitting)|thanks for applying|' +
    'application (has been |was )?(successfully )?(submitted|received|sent)|(we have|weve) received your application|' +
    'received your application|successfully submitted|application complete)\\b');

  function looksSubmitted(text) {
    return SUCCESS.test(normalize(text));
  }

  /** A button that would send the form (not Next, Back or Upload). */
  function isSubmitLabel(text) {
    return /^(submit( application)?|apply|send application|apply now|complete application)$/.test(normalize(text));
  }

  /** An answer for a one-line box: the browser drops its line breaks, running "first paragraph.Second" together,
   * so each break (and the space around it) becomes one space. A textarea keeps the answer as written. */
  function oneLine(text) {
    return String(text).replace(/\s*[\r\n]+\s*/g, ' ').trim();
  }

  // --- a job posting the person has open -------------------------------------------------

  const LINKEDIN_HOST = /(^|\.)linkedin\.com$/;
  const LADDERS_HOST = /(^|\.)theladders\.com$/;
  const MYGREENHOUSE_HOST = /(^|\.)my\.greenhouse\.io$/;

  function urlOf(url) {
    try {
      const u = new URL(url);
      return /^https?:$/.test(u.protocol) ? u : null;
    } catch {
      return null;
    }
  }

  /** The posting id in a LinkedIn job address: /jobs/view/<id>, /jobs/view/<title>-<id>, or ?currentJobId=<id>.
   * The address is all the extension takes from a LinkedIn tab. */
  function linkedinJobId(url) {
    const u = urlOf(url);
    if (!u || !LINKEDIN_HOST.test(u.hostname.toLowerCase())) return '';
    const current = u.searchParams.get('currentJobId');
    if (current) return /^\d+$/.test(current) ? current : '';
    const m = u.pathname.match(/^\/jobs(?:-guest\/jobs\/api\/jobPosting|\/view)\/(?:[\w%-]*-)?(\d{6,})\/?$/);
    return m ? m[1] : '';
  }

  /** What the side panel's posting action does on this address: 'linkedin' (a job is open: open the company's posting),
   * 'linkedin-none' (LinkedIn, but no job open), 'site' (any other page: save its posting), or 'none' (not a web page,
   * or jobwatch's own). */
  function postingMode(url) {
    const u = urlOf(url);
    if (!u) return 'none';
    const host = u.hostname.toLowerCase();
    if (LINKEDIN_HOST.test(host)) return linkedinJobId(url) ? 'linkedin' : 'linkedin-none';
    return host === 'localhost' || host === '127.0.0.1' ? 'none' : 'site';
  }

  /** The job site whose list of jobs this address shows, for "Read the jobs on this list" (job-lists.js reads it): 'linkedin'
   * on LinkedIn's jobs pages (a search, "Jobs based on your preferences"), 'indeed' on Indeed's home page ("Jobs for
   * you") and its searches, 'ladders' on theladders.com's "Recommended Jobs" and its searches (a job's own page,
   * /job/<slug>_<id>, is not a list), 'mygreenhouse' on my.greenhouse.io's dashboard ("Recommended jobs"), job search
   * and Applications page (a job's own page, /jobs/<board>/<id>, is not a list), else ''. */
  function listMode(url) {
    const u = urlOf(url);
    if (!u) return '';
    const host = u.hostname.toLowerCase();
    if (LINKEDIN_HOST.test(host)) return /^\/jobs(\/|$)/.test(u.pathname) && !/^\/jobs\/view\//.test(u.pathname) ? 'linkedin' : '';
    if (/(^|\.)indeed\.com$/.test(host)) return /^\/(?:$|jobs\/?$|q-|m\/jobs)/.test(u.pathname) ? 'indeed' : '';
    if (LADDERS_HOST.test(host)) return /^\/(?:recommended|jobs)(?:[-/]|$)/.test(u.pathname) ? 'ladders' : '';
    if (MYGREENHOUSE_HOST.test(host)) return /^\/(?:$|dashboard\/?$|jobs\/?$|applications(?:\/\d+)?\/?$)/.test(u.pathname) ? 'mygreenhouse' : '';
    return '';
  }

  // The sites whose lists are read, as the panel names them; Ladders' jobs are the companies' own, and an older
  // jobwatch (no `list-ladders` feature in /ext/ping) would put a Ladders job's pay estimate in the job's pay
  const LIST_SITES = { linkedin: 'LinkedIn', indeed: 'Indeed', ladders: 'Ladders', mygreenhouse: 'MyGreenhouse' };
  const LIST_FEATURE = { ladders: 'list-ladders', mygreenhouse: 'list-mygreenhouse' };

  /** Whether a jobwatch that offers `features` (its /ext/ping) can take this site's list: every site takes `import-list`;
   * Ladders also needs `list-ladders`, the jobwatch that knows Ladders' page is only a reference, and MyGreenhouse
   * `list-mygreenhouse` (its jobs are the boards' own postings, and its Applications page is a reconciliation). */
  function listSupported(source, features) {
    const have = features || [];
    return have.includes('import-list') && (!LIST_FEATURE[source] || have.includes(LIST_FEATURE[source]));
  }

  // List imports run one per tab, any number of tabs at once; each progress message carries its tab's id.
  const IMPORT_RUNNING = 'An import is already running on this tab. Wait for it to finish.';
  const IMPORT_HIDDEN = "Paused while this tab isn't visible: keep it in its own window to read two lists at once.";

  /** Whether a list import is running on `tabId`: `running` is importState's list of { tabId, source }. */
  function importOnTab(running, tabId) {
    return (running || []).some((r) => r.tabId === tabId);
  }

  /** Whether a message is list progress for the panel's own tab (`mine`: the tab it is importing, else null). */
  function progressIsMine(msg, mine) {
    return !!msg && msg.type === 'listProgress' && mine != null && msg.tabId === mine;
  }

  /** Whether a button, by its accessible label and its text, is LinkedIn's offsite Apply button (it opens the
   * company's site). Never Easy Apply, which applies on LinkedIn; anything else is not it. */
  function isOffsiteApply(b) {
    const label = normalize(b.label), text = normalize(b.text);
    if (/\beasy\b/.test(label) || /\beasy\b/.test(text)) return false;
    return /^apply on company website\b/.test(label) || (text === 'apply' && (label === '' || label === 'apply'));
  }

  function isEasyApply(b) {
    return /\beasy apply\b/.test(normalize(b.label)) || /\beasy apply\b/.test(normalize(b.text));
  }

  /** Two spellings of one company, loosely: "Initech, Inc." and "Initech" (one name holds the other). */
  function sameCompany(a, b) {
    const bare = (s) => normalize(s).replace(/\b(inc|incorporated|llc|ltd|limited|corp|corporation|co|plc|gmbh|group|holdings)\b/g, '').replace(/ /g, '');
    const x = bare(a), y = bare(b);
    return !!x && !!y && (x === y || x.includes(y) || y.includes(x));
  }

  /** A posting's text tidied: no runs of blank lines, nothing a page's buttons left behind, at most `max` characters. */
  function tidyText(text, max) {
    return String(text || '').replace(/\r/g, '').replace(/[ \t ]+/g, ' ').replace(/ *\n */g, '\n')
      .split('\n').filter((l) => !/^(show more|show less|see more|see less)$/i.test(l.trim())).join('\n')
      .replace(/\n{3,}/g, '\n\n').trim().slice(0, max || 60000);
  }

  /**
   * Whether the form a scan read has been swapped for another in place (a multi-step form moving on): fewer than
   * half of the scanned fields are still on the page. A field or two appearing or going (an answer that opens a
   * follow-up question) is the same form.
   */
  function formReplaced(scanned, remaining) {
    return scanned > 0 && remaining * 2 < scanned;
  }

  /** Where "Draft reply" is offered: 'messaging' on LinkedIn's Messaging pages, 'linkedin' on any other LinkedIn page
   * (a conversation can be open in a bubble at the bottom of it), else ''. Only the address is looked at here. */
  function replyMode(url) {
    const u = urlOf(url);
    if (!u || !LINKEDIN_HOST.test(u.hostname.toLowerCase())) return '';
    return /^\/messaging(\/|$)/.test(u.pathname) ? 'messaging' : 'linkedin';
  }

  /**
   * The answer to use from reply.js's read() in each frame of a tab (the top page first): the first frame that read a
   * conversation, else a frame's own complaint (more than one open, unreadable), else "none open" with how many frames
   * were looked at, so a thread LinkedIn draws in a frame is found and a failure says where it looked.
   */
  function pickRead(reads) {
    const all = (reads || []).filter(Boolean);
    const ok = all.find((r) => r.ok);
    if (ok) return ok;
    const other = all.find((r) => !r.none);
    if (other) return other;
    if (!all.length) return { ok: false, error: 'Reload this page, then try again.' };
    return { ...all[0], error: `${all[0].error}${all.length > 1 ? ` (${all.length} frames looked at.)` : ''}` };
  }

  /** The answer to use from reply.js's fill() in each frame: the frame that filled the box, else the first that had a conversation to refuse about, else any. */
  function pickFill(results) {
    const all = (results || []).filter(Boolean);
    return all.find((r) => r.filled) || all.find((r) => r.reason !== 'gone') || all[0] ||
      { filled: false, reason: 'gone', error: 'Reload this page, then try again.' };
  }

  const THREAD_MAX = 12000; // characters of a conversation sent: the newest part, the way a reply reads it

  /**
   * An open conversation as the text /ext/reply takes: one block per message, "Name, when" then the message, blocks
   * separated by a blank line. `messages` is what reply.js read: [{ sender, when, text }] oldest first. A message with
   * no text is dropped; when the thread is longer than `max` characters the oldest messages go, never half of one.
   */
  function formatThread(messages, max) {
    const blocks = [];
    for (const m of messages || []) {
      const text = String((m && m.text) || '').replace(/\r/g, '').replace(/[ \t ]+/g, ' ').replace(/ *\n */g, '\n').replace(/\n{3,}/g, '\n\n').trim();
      if (!text) continue;
      const head = [oneLine(m.sender || ''), oneLine(m.when || '')].filter(Boolean).join(', ') || 'Unknown';
      blocks.push(`${head}\n${text}`);
    }
    const limit = max || THREAD_MAX;
    let out = blocks.join('\n\n');
    while (out.length > limit && blocks.length > 1) {
      blocks.shift();
      out = blocks.join('\n\n');
    }
    return out.slice(-limit);
  }

  /** A short fingerprint of a thread's text: the panel keeps it with a draft, so the draft is only put in the box while the same conversation is still open. */
  function fingerprint(text) {
    let hash = 5381;
    const s = String(text || '');
    for (let i = 0; i < s.length; i++) hash = ((hash * 33) ^ s.charCodeAt(i)) >>> 0;
    return `${s.length}:${hash.toString(36)}`;
  }

  // --- the side panel's lead card: what this page is, from its address (and its title, which is only read for a name) ---

  const titleCase = (slug) => slug.replace(/[-_+]+/g, ' ').replace(/\s+/g, ' ').trim().replace(/\b[a-z]/g, (c) => c.toUpperCase());

  /** The role and company a job site's tab title names ("Job Application for Platform Engineer at Initech"), else empty. */
  function titleJob(title) {
    const m = String(title || '').match(/^Job Application for (.+?) at (.+)$/i);
    return m ? { role: oneLine(m[1]), company: oneLine(m[2]) } : { role: '', company: '' };
  }

  /** The name on a LinkedIn conversation's tab title ("(2) Dana Whitfield | LinkedIn"), or '' when it only says "Messaging". */
  function threadName(title) {
    const name = oneLine(String(title || '').replace(/^\(\d+\+?\)\s*/, '').replace(/\s*[|–—-]\s*LinkedIn.*$/i, ''));
    return !name || /^(messaging|linkedin|inbox)$/i.test(name) ? '' : name;
  }

  // The job sites with a known address shape: where an application form is (`form`), where only the posting is
  // (`posting`), and the company in the address, as the path segment or subdomain it sits at.
  const SITES = [
    { host: /(^|\.)greenhouse\.io$/, form: /^\/(?:embed\/job_app$|[^/]+\/jobs\/\d+)/, company: (u) => u.searchParams.get('for') || (u.pathname.startsWith('/embed/') ? '' : u.pathname.split('/')[1]) },
    { host: /^jobs\.lever\.co$/, form: /^\/[^/]+\/[^/]+\/apply\/?$/, posting: /^\/[^/]+\/[^/]+\/?$/, company: (u) => u.pathname.split('/')[1] },
    { host: /^jobs\.ashbyhq\.com$/, form: /^\/[^/]+\/[^/]+\/application\/?$/, posting: /^\/[^/]+\/[^/]+\/?$/, company: (u) => u.pathname.split('/')[1] },
    { host: /(^|\.)myworkdayjobs\.com$/, form: /\/apply(\/|$)/, posting: /\/job\//, company: (u) => u.hostname.split('.')[0] },
    { host: /^apply\.workable\.com$/, form: /\/apply\/?$/, posting: /\/j\//, company: (u) => u.pathname.split('/')[1] },
    { host: /(^|\.)(smartrecruiters\.com|icims\.com|jobvite\.com)$/, form: /\/(apply|application)(\/|$)/, posting: /\/(job|jobs)\//, company: () => '' },
  ];
  const POSTING_PATH = /\/(jobs?|careers?|positions?|openings?|vacancies)\/[^/]+/i;

  /**
   * What the side panel leads with for a tab: { kind, heading, detail, primary, matches }.
   * `kind`: 'form' (an application form), 'thread' (a LinkedIn conversation), 'list' (LinkedIn, Indeed or Ladders jobs; `list` says which), 'posting'
   * (a job posting), 'bubble' (another LinkedIn page, where a conversation may be open in the message bubble), else 'idle'. `primary` is the id of the one action to lead with ('' when idle), `matches` the ids of the
   * actions that suit the page (the others are shown dimmed, not hidden). Only the address says which; the title is read for
   * a name, and a company is read from the address when it has one.
   */
  function pageContext(url, title) {
    const u = urlOf(url);
    const idle = { kind: 'idle', heading: 'Nothing to do on this page', detail: '', primary: '', matches: [] };
    if (!u) return idle;
    const reply = replyMode(url) ? ['reply'] : [];
    if (replyMode(url) === 'messaging') {
      const name = threadName(title);
      return { kind: 'thread', heading: name ? `Conversation with ${name}` : 'Conversation', detail: name ? '' : 'LinkedIn Messaging', primary: 'reply', matches: ['reply'] };
    }
    const list = listMode(url);
    if (list) {
      // passive mode (jobs noted while browsing) runs only on LinkedIn and Indeed, where the content script is
      const applications = list === 'mygreenhouse' && /^\/applications/.test(u.pathname);
      return { kind: 'list', list, heading: applications ? 'Applications' : 'Job list', detail: LIST_SITES[list], primary: 'import-list',
        matches: ['import-list', ...(list === 'ladders' || list === 'mygreenhouse' ? [] : ['passive-import']), ...reply, ...(postingMode(url) === 'linkedin' ? ['posting'] : [])] };
    }
    if (postingMode(url) === 'linkedin') {
      return { kind: 'posting', heading: 'Job posting', detail: oneLine(String(title || '').replace(/^\(\d+\+?\)\s*/, '').replace(/\s*\|\s*LinkedIn.*$/i, '')),
        primary: 'posting', matches: ['posting', ...reply] };
    }
    const host = u.hostname.toLowerCase();
    const site = SITES.find((s) => s.host.test(host));
    if (site && site.form.test(u.pathname)) {
      const t = titleJob(title);
      const company = t.company || titleCase(String(site.company(u) || ''));
      return { kind: 'form', heading: 'Application form', detail: [company, t.role].filter(Boolean).join(': '), primary: 'scan', matches: ['scan'] };
    }
    if (postingMode(url) === 'site' && ((site && site.posting && site.posting.test(u.pathname)) || (!site && POSTING_PATH.test(u.pathname)))) {
      return { kind: 'posting', heading: 'Job posting', detail: site ? titleCase(String(site.company(u) || '')) : '', primary: 'posting', matches: ['posting'] };
    }
    // Any other LinkedIn page (the feed, a profile) can have a conversation open in the message bubble, which Draft reply reads.
    if (reply.length) return { kind: 'bubble', heading: 'LinkedIn', detail: 'Have a recruiter\'s message open in the bubble? Draft reply reads it.', primary: '', matches: reply };
    return idle;
  }

  /** The theme the side panel and settings page apply: 'light', 'dark', or 'system' (the default, for anything else). */
  function themeChoice(value) {
    return value === 'light' || value === 'dark' ? value : 'system';
  }

  /** How long a panel action has been running, for the live counter: '12s', then '1m 05s' from a minute on. */
  function elapsedLabel(seconds) {
    const s = Math.max(0, Math.floor(Number(seconds) || 0));
    return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s`;
  }

  /** Where the review panel opens for a window of this type: Chrome's side panel in an ordinary browser window,
   *  a small popup window beside it everywhere else (an installed web app's window, a popup), where the side panel API is not offered. */
  function panelHome(windowType) {
    return windowType === 'normal' ? 'sidepanel' : 'window';
  }

  /** Where a panel popup goes: PANEL_WIDTH wide, as tall as `win` (the window it serves) and against its right edge,
   *  or at the top-left of the screen when `win` does not say where it is. */
  const PANEL_WIDTH = 420;
  function panelBounds(win) {
    const w = win || {};
    const bounds = { width: PANEL_WIDTH };
    if (Number.isFinite(w.height) && w.height > 0) bounds.height = Math.round(w.height);
    if (Number.isFinite(w.left) && Number.isFinite(w.width)) bounds.left = Math.max(0, Math.round(w.left + w.width - PANEL_WIDTH));
    if (Number.isFinite(w.top)) bounds.top = Math.round(w.top);
    return bounds;
  }

  const JW = { panelHome, panelBounds, elapsedLabel, coverField, pageContext, titleJob, threadName, themeChoice, replyMode, pickRead, pickFill, formatThread, fingerprint, formReplaced, DETAIL_FIELDS, KEYS, YESNO, EEO, IDENTITY, ASK_FIRST, SHOW_MIN, HIGH, normalize, tokens, similarity, classify, classifyField,
    valueFor, optionIndex, matchPastAnswer, buildPlan, isResume, looksSubmitted, isSubmitLabel, oneLine,
    linkedinJobId, postingMode, listMode, listSupported, LIST_SITES, importOnTab, progressIsMine, IMPORT_RUNNING, IMPORT_HIDDEN, isOffsiteApply, isEasyApply, sameCompany, tidyText };
  if (typeof module !== 'undefined' && module.exports) module.exports = JW;
  root.JW = JW;
})(typeof globalThis !== 'undefined' ? globalThis : this);
