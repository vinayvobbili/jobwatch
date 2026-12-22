/* Copied from chrome-extension/logic-pages.js by scripts/try_demo.py build: don't edit here. */
/** The pages around a form: a finished submission, a job posting, a list of jobs, a conversation, the side panel's lead card. Part of logic.js's `JW`. */
(function (root) {
  'use strict';
  const JW = root.JW;
  const { normalize } = JW;

  // --- a finished submission -------------------------------------------------------------

  const SUCCESS = new RegExp('\\b(thank you for (applying|your application|your interest|submitting)|thanks for applying|' +
    'application (has been |was )?(successfully )?(submitted|received|sent)|(we have|weve) received your application|' +
    'received your application|successfully submitted|application complete)\\b');

  // A step after Submit that still has to be passed before the application goes: a security or verification code sent
  // by email (Greenhouse's "enter the code we sent you"). A thank-you line on such a page is not the confirmation.
  const AWAITS_CODE = new RegExp('\\b((enter|type|input|paste)\\b.{0,60}\\b(security|verification|confirmation|one time|' +
    'access) ?code|code (we|that we|has been|was) sent|sent (you )?an? (\\d+ (digit|character) )?(security |verification |' +
    'confirmation )?code|not (been )?submitted yet)\\b');

  function awaitsCode(text) {
    return AWAITS_CODE.test(normalize(text));
  }

  function looksSubmitted(text) {
    const t = normalize(text);
    return SUCCESS.test(t) && !AWAITS_CODE.test(t);
  }

  // A thank-you phrase after a press of Submit records an application by itself only on a tab where an application
  // form was read: one asking for your name or a resume, at this step or an earlier one (a form in steps ends on a
  // review page with neither). A newsletter's or a contact form's "Thank you for your interest" asks instead.
  const NAME_KEYS = new Set(['first_name', 'last_name', 'full_name']);
  const FORM_SEEN_MS = 4 * 60 * 60 * 1000; // since the last step read or sent on that site

  /** Whether `fields` (page.js gather's) make an application form: a resume box or a name field. */
  function applicationForm(fields) {
    return (fields || []).some((f) => JW.isResume(f) || NAME_KEYS.has(JW.classifyField(f).key));
  }

  /** `seen` ({ host, at }, when an application form was last read on the tab) says the page at `url` is one. */
  function formSeen(seen, url, now) {
    return !!seen && seen.host === hostOf(url) && now - seen.at < FORM_SEEN_MS;
  }

  function hostOf(url) {
    try {
      return new URL(url).host;
    } catch {
      return '';
    }
  }

  /** Each confirmation phrase in the text with how often it shows: taken as Submit is pressed, since a form's last
   * step may already say "thank you for your interest". */
  function successPhrases(text) {
    const out = {};
    for (const [phrase] of normalize(text).matchAll(new RegExp(SUCCESS.source, 'g'))) out[phrase] = (out[phrase] || 0) + 1;
    return out;
  }

  /** Whether the page says it went through: a phrase it didn't show (as often) when Submit was pressed (`before`). */
  function newConfirmation(before, text) {
    if (awaitsCode(text)) return false; // the code step: the confirmation comes after it
    return Object.entries(successPhrases(text)).some(([phrase, n]) => n > ((before || {})[phrase] || 0));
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

  // How many pages of a list the panel's "Pages to read" may ask for (job-lists.js clamps to the same number).
  const LIST_PAGES_MAX = 30;
  const LIST_PAGES_DEFAULT = 4; // lists are sorted by relevance: later pages matter less

  /** The pages to read, from what was stored or typed: a whole number from 1 to LIST_PAGES_MAX, else `fallback`. */
  function clampListPages(value, fallback = LIST_PAGES_DEFAULT) {
    const n = Math.round(Number(value));
    return n >= 1 ? Math.min(n, LIST_PAGES_MAX) : fallback;
  }

  /** The line on a finished list import: "Read 4 of 30 pages" ('' when the read didn't count pages, e.g. jobs seen while browsing). */
  function listPagesLine(read, asked) {
    const r = Math.round(Number(read)), m = Math.round(Number(asked));
    return r >= 1 && m >= 1 ? `Read ${r} of ${m} page${m === 1 ? '' : 's'}` : '';
  }

  /** While jobwatch takes a list in: that the reading of its pages is done and why ('' with no pages counted, as for
   * jobs seen while browsing). `ended`: 'end' of the list, or the pages 'limit'; `stopped`: what cut it short. */
  function listFinishedText({ pages, asked, ended, stopped } = {}) {
    if (!(pages >= 1)) return '';
    if (stopped) return `Finished reading. ${stopped}`;
    const n = `${pages} page${pages === 1 ? '' : 's'}`;
    const why = ended === 'limit' ? `stopped at your ${asked}-page limit` : ended === 'end' ? `the list ended after ${n}` : `read ${n}`;
    return `Finished reading: ${why}. You can close this tab or use it for something else.`;
  }

  /** What the panel does with a typed "Pages to read": { pages, note }, the note saying in plain words what was changed ('' if nothing). */
  function checkListPages(value) {
    const n = Math.round(Number(value));
    if (!(n >= 1)) return { pages: LIST_PAGES_DEFAULT, note: `That isn't a number of pages, so it is back to ${LIST_PAGES_DEFAULT}.` };
    if (n > LIST_PAGES_MAX) return { pages: LIST_PAGES_MAX, note: `${LIST_PAGES_MAX} is the most pages it reads at once. Run it again from the last page for more.` };
    return { pages: n, note: '' };
  }

  // List imports run one per tab, any number of tabs at once; each progress message carries its tab's id.
  const IMPORT_RUNNING = 'An import is already running on this tab. Wait for it to finish.';
  const IMPORT_HIDDEN = "Paused while this tab isn't visible: keep it in its own window to read two lists at once.";

  /** Whether a list import is running on `tabId`: `running` is importState's list of { tabId, source }. */
  function importOnTab(running, tabId) {
    return (running || []).some((r) => r.tabId === tabId);
  }

  /** What jobwatch is doing with a list it was sent, from a run's { stage, done, total } (/ext/import-status). */
  function importStageText(run) {
    const { stage, done, total } = run || {};
    if (stage === 'boards') return `Looking for companies' boards: ${done} of ${total}.`;
    if (stage === 'jobs') return `Checking the jobs: ${done} of ${total}.`;
    return 'jobwatch has the list. Waiting to start: another list may be going in first.';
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

  /** The frames of a tab the person can't see (a Set of their ids): one its parent hides, one inside such a frame, and
   * one no parent owns to (its parent page kept the frames' messages from jobwatch, or a key came from two frames).
   * `scans`: one per frame read, [{ id, top, key, frames: [{ key, hidden }] }] (page.js framesHere; `top` the tab's own
   * page, which is always in sight). */
  function unseenFrames(scans) {
    const byKey = new Map(scans.filter((s) => s.key).map((s) => [s.key, s]));
    const parentOf = new Map(), hidden = new Set();
    for (const s of scans) {
      for (const f of s.frames || []) {
        if (parentOf.has(f.key) && parentOf.get(f.key) !== s.key) hidden.add(f.key);
        parentOf.set(f.key, s.key);
        if (f.hidden) hidden.add(f.key);
      }
    }
    const out = new Set();
    for (const s of scans) {
      const seen = new Set();
      for (let cur = s; !cur.top; cur = byKey.get(parentOf.get(cur.key))) {
        if (!cur.key || seen.has(cur.key) || hidden.has(cur.key) || !byKey.has(parentOf.get(cur.key))) { out.add(s.id); break; }
        seen.add(cur.key);
      }
    }
    return out;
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

  /** The job and company a form page's title names, with `site` (its og:site_name) to tell which end is the company:
   * { title, company }, either '' when it doesn't say. Read for "Role - Team - Company" (the company is the last part),
   * "Company - Role - Application" (Recruitee), "Role - Company - Career Page" (JazzHR), "Role | Jobs at Company"
   * (Personio) and "Job Application for Role at Company". `guess` false (an og:title, often the job title alone:
   * "Engineer - Payments" on Greenhouse's new boards) names no company from a bare "Role - Something". */
  function pageNames(pageTitle, site, guess = true) {
    const named = splitNames(pageTitle, site, guess);
    return isGenericTitle(named.title) ? { title: '', company: named.company } : named;
  }

  /** Whether a "title" is only the site's section name ("Jobs", "Careers", "Open positions"), not a posting's title. */
  function isGenericTitle(text) {
    return /^(jobs?|careers?|open (positions?|roles?|jobs?|openings?)|(current |job )?openings?|job (board|listings?)|join (us|our team)|work with us|apply|(job )?applications?|home)$/i.test(oneLine(text));
  }

  /** The job's title from what a page offers, best first: `candidates` in order (the page's JobPosting markup, its
   * og:title, its most specific h1, its own title); the first that isn't generic. '' when none is. */
  function chooseTitle(candidates) {
    const found = candidates.map(oneLine).find((t) => t && !isGenericTitle(t));
    return found || '';
  }

  function splitNames(pageTitle, site, guess) {
    const text = oneLine(pageTitle);
    if (/^new application - /i.test(text)) { // Pinpoint: "New Application - Role at Company Careers"
      const named = pageNames(text.replace(/^new application - /i, ''), site);
      return { title: named.title, company: named.company.replace(/ careers$/i, '') };
    }
    const asked = text.match(/^job application for (.+) at (.+)$/i);
    if (asked) return { title: asked[1], company: asked[2] };
    const careers = text.match(/^(.+?) Careers - (?:Apply for )?(.+)$/i); // Jobvite
    if (careers) return { title: careers[2], company: careers[1] };
    const jobsAt = text.match(/^(.+?)\s*\|\s*jobs at\s*(.*)$/i);
    if (jobsAt) return { title: jobsAt[1], company: jobsAt[2] || oneLine(site) };
    const rest = text.replace(/\s+[-|–]\s+(application|apply|career page|careers)$/i, '');
    const parts = rest.split(/\s+[-|–]\s+/);
    const name = normalize(site);
    if (name && parts.length > 1) {
      const at = parts.findIndex((p) => normalize(p) === name);
      if (at === 0) return { title: parts.slice(1).join(' - '), company: parts[0] };
      if (at === parts.length - 1) return { title: parts.slice(0, -1).join(' - '), company: parts[at] };
    }
    const joined = rest.match(/^(.+)\s+(?:at|@)\s+(.+)$/i);
    if (joined) return { title: joined[1], company: joined[2] };
    if (parts.length > 1 && guess) return { title: parts.slice(0, -1).join(' - '), company: parts[parts.length - 1] };
    return { title: '', company: '' };
  }

  /** A Workday page's job and company: { title, company }. A dash in a Workday job title names a team ("Platform
   * Engineer – Finance"), never the company, so the company comes only from the page's branding (`site`, its
   * og:site_name, or a "| Initech Careers" ending) and else the tenant in the address. `heading` is the posting's
   * header when the page has one. */
  function workdayNames(url, heading, pageTitle, site) {
    const u = urlOf(url);
    if (!u) return { title: oneLine(heading), company: '' };
    const host = u.hostname.toLowerCase();
    // wd5.myworkdaysite.com/recruiting/{tenant}/... names the tenant in the path
    const tenant = /^wd\d+\./.test(host) ? (u.pathname.match(/\/recruiting\/([^/]+)/) || [])[1] || '' : host.split('.')[0];
    const text = oneLine(pageTitle);
    const branded = text.match(/^(.*?)\s*\|\s*(.+?)\s+careers$/i);
    const brand = oneLine(site).replace(/\s*\bcareers\b\s*/i, ' ').trim();
    const company = brand || (branded && branded[2]) || titleCase(tenant);
    const rest = (branded ? branded[1] : text).replace(/\s+[-|–]\s+(careers|apply|application)$/i, '');
    return { title: oneLine(heading) || (/^(careers|workday|apply)?$/i.test(rest) ? '' : rest), company };
  }

  /** The job and company on one of iCIMS's application steps, whose own title is the step's ("Login | ..."): both are
   * in the address (careers-initech.icims.com/jobs/12/data-engineer/login). Null on any other page. */
  function icimsNames(url) {
    const u = urlOf(url);
    const step = u && u.pathname.match(/^\/jobs\/\d+\/([^/]+)\/(login|candidate|questions|eeo|assessment)\b/);
    if (!step) return null;
    const words = (slug) => titleCase(decodeURIComponent(slug).replace(/-+/g, ' ').trim());
    return { title: step[1] === 'job' ? '' : words(step[1]), company: words(u.hostname.split('.')[0].replace(/^(careers|jobs)-/, '')) };
  }

  /** Which of a form's button labels moves it on, for "then press ... on the page": the step's own button first, else
   * one that submits, else ''. */
  function stepButton(labels) {
    const all = (labels || []).map(oneLine);
    for (const want of [/^save (and|&) continue$/i, /^submit( (my )?application)?$/i, /^send (my )?application$/i,
      /^(next|next step)$/i, /^(save (and|&) next|continue)$/i, /^review( and submit| application)?$/i]) {
      const found = all.find((label) => want.test(label));
      if (found) return found;
    }
    return '';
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

  /** A question cut to a few words for a chip ("Why do you want…"); the full question goes on hover. */
  function chipLabel(question, words = 4) {
    const text = String(question || '').replace(/\([^)]*\)|\[[^\]]*\]/g, ' ')
      .replace(/^\s*(please|kindly|briefly|tell us|in a few (words|sentences),?)\s+/i, '')
      .replace(/[\s*:?.!]+$/, '').replace(/\s+/g, ' ').trim();
    if (!text) return '(no label)';
    const all = text.split(' ');
    const cut = all.slice(0, words).join(' ').replace(/[,;:?.!]$/, '');
    return (cut.charAt(0).toUpperCase() + cut.slice(1)) + (all.length > words ? '…' : '');
  }

  /** Settings > Appearance > Text size: how much larger the panel, settings page and on-form tags draw (1 by default). */
  const TEXT_SIZES = { default: 1, large: 1.15, larger: 1.3 };
  function textScale(value) {
    return TEXT_SIZES[value] || 1;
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

  Object.assign(JW, { looksSubmitted, awaitsCode, applicationForm, formSeen, hostOf, successPhrases, newConfirmation, isSubmitLabel, oneLine, urlOf, linkedinJobId,
    postingMode, listMode, LIST_SITES, listSupported, LIST_PAGES_MAX, LIST_PAGES_DEFAULT, clampListPages, listPagesLine,
    listFinishedText, checkListPages, IMPORT_RUNNING, IMPORT_HIDDEN, importOnTab, importStageText, progressIsMine,
    isOffsiteApply, isEasyApply, sameCompany, tidyText, formReplaced, unseenFrames, replyMode, pickRead, pickFill,
    formatThread, fingerprint, titleJob, pageNames, isGenericTitle, chooseTitle, workdayNames, icimsNames, stepButton, threadName, pageContext,
    themeChoice, chipLabel, TEXT_SIZES, textScale, elapsedLabel, PANEL_WIDTH, panelHome, panelBounds });
})(typeof globalThis !== 'undefined' ? globalThis : this);
