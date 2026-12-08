/**
 * Read posting: the description of a LinkedIn or Indeed job page, for a job jobwatch has from an alert with nothing but
 * its title. jobwatch can't fetch those pages (they need the person's sign-in); this reads the one the person has open.
 *
 * It runs only on a page jobwatch's own Read posting button opened: the address ends in #rp-read (or the older
 * #jobwatch-read), which only that button adds. On any other page of the two sites this script does nothing. It reads the job's description (not the
 * page's menus, "more jobs" or the rest of the page), hands it to the service worker, which gives it to the person's
 * own jobwatch, says so in a small banner, and closes the tab it was opened in.
 *
 * Two halves in one classic script, as passive.js has:
 *  - JWRead.postingFromText / readPage: the pure part, tested with node (tests/test_read_posting.py). The same markers
 *    as jobwatch/filltext.py's posting_from_page, which reads a page's text the same way.
 *  - the content script (runs only where the browser loads it, on #rp-read pages).
 */
(function (root) {
  'use strict';

  // The address marker of a page jobwatch asked to be read. Neutral, so the site's own scripts (which can read the
  // address) see nothing naming the tool. The older markers are still read: jobwatch's page sends them to an extension
  // that doesn't say it knows the new ones (capability "neutralMarker"), as the Web Store build may be older.
  const HASH = '#rp-read';
  // Auto-read's other errand (auto-reader.js): a job it has read already is opened again to see whether it is closed. This
  // marker tells the page's script to look only at the top card and the notice words and to send back nothing but the
  // answer (closed or not), never the posting's text.
  const HASH_RECHECK = '#rp-recheck';
  const OLD_HASH = '#jobwatch-read', OLD_HASH_RECHECK = '#jobwatch-recheck';

  /** 'read', 'recheck' or '' for an address's hash: the new markers and the older ones alike. */
  function markerKind(hash) {
    if (hash === HASH || hash === OLD_HASH) return 'read';
    if (hash === HASH_RECHECK || hash === OLD_HASH_RECHECK) return 'recheck';
    return '';
  }
  const MIN_TEXT = 200; // a description shorter than this is not a posting
  const WAIT_MS = 20000; // for the page to draw the description
  const POLL_MS = 500;
  const SETTLE_MS = 800; // an open-looking page is read once more after this, for a top card drawn late
  const CLOSE_MS = 2500; // the banner is on screen this long before the tab closes
  const CLOSE_CLOSED_MS = 6000; // ... and this long when the posting is closed

  const LINKEDIN_START = /^About the job\s*$/m;
  const LINKEDIN_END = /^(?:[….]{1,3}\s*more|Benefits found in job post|Set alert for similar jobs|Show more|About the company|More jobs)\s*$/m;
  const INDEED_START = /^Full job description\s*$/m;
  const INDEED_END = /^(?:Report job|Hiring Lab|Career advice)\s*$/m;
  // Indeed shows the employer's pay in the job's header and its "Job details", above the description ("$150,000 -
  // $160,000 a year"), never in it: kept as a "Pay:" line before the description, so jobwatch reads the pay. An
  // "Estimated ..." pay is Indeed's guess, never kept. The SAME pattern as jobwatch/filltext.py's _INDEED_PAY.
  const INDEED_PAY = /^(?:Pay\s*:?\s*)?(\$[\d,.]+[Kk]?(?:\s*[-–]\s*\$[\d,.]+[Kk]?)?\s+(?:a|an|per)\s+(?:year|hour|month|week|day))\b/;
  // LinkedIn shows the posting's age in the line under its title ("United States · 2 weeks ago · Over 100 applicants") and
  // the pay as a chip of its own below that ("$150K/yr", "$60/hr - $70/hr"), never in the description. The SAME patterns
  // as jobwatch/pagecard.py's (tests/test_pagecard.py holds the two readers to the same answers).
  const CARD_PAY = /^\$\s?[\d,.]+\s*K?(?:\s*\/\s*(?:yr|year|hr|hour)\b|\s+(?:a|an|per)\s+(?:year|hour)\b)?(?:\s*(?:-|–|—|to)\s*\$\s?[\d,.]+\s*K?(?:\s*\/\s*(?:yr|year|hr|hour)\b|\s+(?:a|an|per)\s+(?:year|hour)\b)?)?$/i;
  const CARD_UNIT = /\/\s*(?:yr|year|hr|hour)\b|\b(?:a|an|per)\s+(?:year|hour)\b/i;
  const CARD_AGE = /^(?:(?:re)?posted\s+)?(?:\d{1,3}\+?\s+(?:second|minute|hour|day|week|month|year)s?\s+ago|just now|just posted|today|yesterday)$/i;
  const CHIPS_END = /^(?:easy apply|apply\b|save\b|saved\b|use ai\b|about the job|people you|meet the)/i;
  const CHIP_LINES = 10;
  // The words that say the posting is closed (LinkedIn's red line under the title, Indeed's expired notice). The SAME list
  // as jobwatch/closed_phrases.py's FRAGMENTS (tests/test_closed_phrases.py compares them): add a wording to both.
  const CLOSED_FRAGMENTS = [
    '(?:not currently|no longer|not) accepting applications',
    'this (?:job|position|posting|role|listing)(?: posting)? (?:is|was|has been) no longer (?:accepting applications|available|open)',
    'this (?:job|position|posting|role|listing)(?: posting)? (?:is|has been|was) (?:closed|filled|removed)',
    'this (?:job|position|posting|role|listing)(?: posting)? has expired(?: on indeed)?',
    '(?:job|posting|position) (?:has )?expired',
    'applications? (?:(?:are|is|have|has) )?(?:now |already )?closed',
    '(?:job|position|posting|role) (?:is )?(?:now )?closed',
    'this job is no longer being advertised',
  ];
  // As a line of its own; a stray space, icon text or a closing dot around it doesn't hide it
  const CLOSED = new RegExp(`^[^\\w\\n]*(?:${CLOSED_FRAGMENTS.join('|')})[^\\w\\n]*$`, 'im');
  // The same words anywhere in a line: for a page's top card, above the description ("Remote · No longer accepting applications")
  const CLOSED_LOOSE = new RegExp(CLOSED_FRAGMENTS.join('|'), 'i');
  const TRIM = /^[\s.·•]+|[\s.·•]+$/g;
  // The page's top card, where LinkedIn and Indeed write the notice (class names change: the page's text is read as well)
  const TOP_CARD = [
    '.job-details-jobs-unified-top-card__container--two-pane', '.job-details-jobs-unified-top-card', '.jobs-unified-top-card',
    '.jobs-details-top-card', '.artdeco-inline-feedback', '[class*="closed-job"]', '[class*="top-card"]',
    '[class*="JobInfoHeader"]', '[class*="HeaderContainer"]', '[class*="expired"]',
  ].join(', ');
  const TOP_CARD_CHARS = 1200; // a top card is short: more than this is a container that holds the description too
  // What a page with no posting on it says instead: [pattern, why, kind]. The kind is for automatic reading, which stops
  // for the day at the first of these (auto-read.js); a manual Read posting only shows the why. A restriction notice
  // is looked for first: it names the account, which a sign-in wall does not.
  const WALLS = [
    [/unusual activity|(?:account|profile)\b[^.\n]{0,40}\b(?:restricted|temporarily limited|suspended|locked)|we(?:'ve| have) (?:temporarily )?restricted/i, 'it shows an account notice (unusual activity or a restriction)', 'restricted'],
    [/verify you are (?:a )?human|are you a robot|captcha|security check|just a moment|additional verification required/i, 'it shows a captcha or a security check', 'captcha'],
    [/too many requests|request denied|access denied/i, 'it says too many requests or access denied', 'blocked'],
    [/\b(?:sign in|log in|join now|authwall)\b/i, 'it asks to sign in', 'signin'],
  ];
  const BLOCKED_STATUS = [403, 429, 999]; // an HTTP status that means the site is refusing the page
  // What a site shows in place of a posting it no longer has (LinkedIn's "Job id provided may not be valid or the job
  // posting has been removed.", Indeed's "We can't find this page"). The SAME list as jobwatch/closed_phrases.py's
  // GONE_FRAGMENTS (tests/test_closed_phrases.py compares them). Not a wall: an answer about the job, which jobwatch marks
  // as may-have-closed, and which never counts toward automatic reading's stop for the day.
  const GONE_FRAGMENTS = [
    'job id provided may not be valid or the job posting has been removed',
    'we can[’\']t find this page',
  ];
  const GONE = new RegExp(GONE_FRAGMENTS.join('|'), 'i');
  const GONE_HEAD = 3000;
  const GONE_STATUS = [404, 410]; // Indeed answers a removed job's page with 404 (LinkedIn's says so with a 200)

  /** The line of a page's text that says its posting is gone, as written (trimmed), else ''. */
  function goneNotice(text) {
    const head = String(text || '').slice(0, GONE_HEAD);
    const m = GONE.exec(head);
    if (!m) return '';
    const end = head.indexOf('\n', m.index + m[0].length);
    return head.slice(head.lastIndexOf('\n', m.index) + 1, end >= 0 ? end : head.length).trim();
  }

  /** What a page that showed no posting says about the job being gone: its own words, or for a page the site answered
   * with 404 or 410 and nothing else to say, the status. '' when it says nothing of the kind (or it showed a wall). */
  function goneOf(read, status) {
    if (!read || !read.error || read.wall) return '';
    return read.gone || (GONE_STATUS.includes(Number(status)) ? `the site answered HTTP ${Number(status)}` : '');
  }

  /** The fields of the readFailed message for a page that showed no posting: { error, status, wall, gone? }. A gone page
   * says so (its own words, or the site's 404) and is never a wall. */
  function failure(seen, status) {
    const gone = goneOf(seen, status);
    const error = gone && !seen.gone ? `the posting is gone: ${gone}` : seen.error;
    return { error: `${error}.`, status, wall: (seen && seen.wall) || '', ...(gone ? { gone } : {}) };
  }

  /** The HTTP status of the page this script runs in (Chrome's navigation timing), 0 when it is not known. */
  function statusOf(perf) {
    try {
      const nav = perf && perf.getEntriesByType && perf.getEntriesByType('navigation')[0];
      return (nav && Number(nav.responseStatus)) || 0;
    } catch { return 0; }
  }

  /** 'linkedin' or 'indeed' for the address of one job there, else ''. */
  function siteOf(url) {
    let u;
    try { u = new URL(url); } catch { return ''; }
    const host = u.hostname.toLowerCase();
    if (/(^|\.)linkedin\.com$/.test(host) && /^\/jobs\/view\//.test(u.pathname)) return 'linkedin';
    if (/(^|\.)indeed\.com$/.test(host) && /^\/(?:m\/)?(?:viewjob|rc\/clk)/.test(u.pathname)) return 'indeed';
    return '';
  }

  /** The site's own number for the job: LinkedIn's id from /jobs/view/<id>, Indeed's key from ?jk=<key>. */
  function jobId(site, url) {
    let u;
    try { u = new URL(url); } catch { return ''; }
    if (site === 'linkedin') {
      const m = u.pathname.match(/\/jobs\/view\/(?:[\w%-]*-)?(\d{6,})/);
      return m ? m[1] : '';
    }
    const jk = u.searchParams.get('jk') || '';
    return /^[0-9a-f]{8,}$/i.test(jk) ? jk : '';
  }

  /** The address to open for jobwatch's page's Read posting: a LinkedIn or Indeed job's address with the marker the
   * reader looks for, or '' for anything else (the page can ask for nothing but a job page to be opened). */
  function readUrl(url) {
    if (!siteOf(url)) return '';
    const u = new URL(url);
    return `${u.origin}${u.pathname}${u.search}${HASH}`;
  }

  /** The address to open to re-check a job for being closed (auto-read only): as readUrl, with the re-check's marker. */
  function recheckUrl(url) {
    return readUrl(url).replace(HASH, HASH_RECHECK);
  }

  /** Whether `origin` (the address of the page that asked) is the jobwatch the extension is paired with: a local
   * address (localhost, *.localhost or 127.0.0.1, whatever the name the person types) on the paired port. */
  function sameJobwatch(origin, serverUrl) {
    let a, b;
    try { a = new URL(origin); b = new URL(serverUrl); } catch { return false; }
    const local = (h) => h === 'localhost' || h === '127.0.0.1' || h.endsWith('.localhost');
    return a.protocol === 'http:' && local(a.hostname) && local(b.hostname) && (a.port || '80') === (b.port || '80');
  }

  /** The closed notice on a line of its own in `text`, as written ('No longer accepting applications'), else ''. */
  function closedNotice(text) {
    const m = CLOSED.exec(String(text || ''));
    return m ? m[0].replace(TRIM, '') : '';
  }

  /** The notice in a page's top card: the same words, even inside a line of chips, else ''. */
  function closedNoticeIn(top) {
    const m = CLOSED_LOOSE.exec(String(top || ''));
    return closedNotice(top) || (m ? m[0] : '');
  }

  /** The notice in the page's top card elements (LinkedIn writes it in a line under the title, Indeed in the header),
   * else ''. `doc.querySelectorAll` may be missing (a test's page), and no element is read past its first TOP_CARD_CHARS. */
  function topCardNotice(doc) {
    let els = [];
    try { els = doc && doc.querySelectorAll ? Array.from(doc.querySelectorAll(TOP_CARD)).slice(0, 30) : []; } catch { return ''; }
    for (const el of els) {
      const n = closedNoticeIn(textOf(el).slice(0, TOP_CARD_CHARS));
      if (n) return n;
    }
    return '';
  }

  /** The description in a page's text: { text, closed, closed_text }, or { error: 'why' } when the page has none (a
   * sign-in wall, a captcha, or not the posting). `closed`: the site says it is not taking applications any more, in the
   * words above the description (`closed_text`). */
  function postingFromText(site, pageText) {
    const [start, end] = site === 'linkedin' ? [LINKEDIN_START, LINKEDIN_END] : [INDEED_START, INDEED_END];
    const s = start.exec(pageText);
    if (s) {
      const rest = pageText.slice(s.index + s[0].length);
      const e = end.exec(rest);
      const text = (e ? rest.slice(0, e.index) : rest).trim();
      if (text.length >= MIN_TEXT) {
        const closed_text = closedNoticeIn(pageText.slice(0, s.index));
        const card = site === 'linkedin' ? topCard(pageText.slice(0, s.index)) : {};
        return { text: withPay(site, pageText.slice(0, s.index), text), closed: !!closed_text, closed_text, ...card };
      }
    }
    const gone = goneNotice(pageText);
    if (gone) return { error: `the posting is gone: the page says "${gone.replace(/[.\s]+$/, '')}"`, wall: '', gone };
    for (const [pattern, why, wall] of WALLS) {
      if (pattern.test(pageText.slice(0, 3000))) return { error: `the page doesn't show the posting: ${why}`, wall };
    }
    return { error: "the page has no posting text on it (is it the job's own page?)", wall: '' };
  }

  const textOf = (el) => (el ? String(el.innerText || el.textContent || '').trim() : '');

  /** The pay chip and posted age LinkedIn shows above the description, as written: { pay?, posted? }. The chips are the
   * lines after the age's line, up to the Apply and Save buttons, so a figure elsewhere on the page is never taken for
   * the job's pay. `top`: the page's text above the description. Mirrors jobwatch/pagecard.py's top_card. */
  function topCard(top) {
    const lines = String(top || '').split('\n').map((l) => l.replace(/\s+/g, ' ').trim()).filter(Boolean);
    for (let i = 0; i < lines.length; i += 1) {
      const posted = lines[i].includes('·') ? lines[i].split('·').map((w) => w.trim()).find((w) => CARD_AGE.test(w)) : '';
      if (!posted) continue;
      for (const chip of lines.slice(i + 1, i + 1 + CHIP_LINES)) {
        if (CHIPS_END.test(chip)) break;
        if (CARD_PAY.test(chip) && CARD_UNIT.test(chip)) return { pay: chip, posted };
      }
      return { posted };
    }
    return {};
  }

  /** The pay an Indeed page shows above its description ("$150,000 - $160,000 a year"), '' when it shows none or only
   * Indeed's estimate. `top`: the page's text above the description. Mirrors jobwatch/filltext.py's top_pay. */
  function topPay(site, top) {
    if (site !== 'indeed') return '';
    for (const line of String(top || '').split('\n')) {
      const m = INDEED_PAY.exec(line.trim());
      if (m && !/estimat/i.test(line)) return m[1];
    }
    return '';
  }

  /** The description with the page's own pay (topPay) as a "Pay:" line before it, when the page shows one and the
   * description has no pay line of its own. Mirrors jobwatch/filltext.py's with_pay. */
  function withPay(site, top, text) {
    const pay = topPay(site, top);
    return pay && !topPay(site, text) ? `Pay: ${pay}\n\n${text}` : text;
  }

  /** The fields of the POST /ext/posting body for the top card a read message carries: { pay?, posted? }, each cut short
   * and left out when the page showed none. */
  const cardFields = (msg) => Object.fromEntries(['pay', 'posted'].filter((k) => msg && msg[k]).map((k) => [k, String(msg[k]).slice(0, 80)]));

  /** What this page says about the job: { site, id, title, company, text, closed, pay?, posted? } or { error }. `doc` is the page's
   * document (anything with body.innerText and querySelector, in tests), `url` its address. */
  function readPage(doc, url) {
    const site = siteOf(url);
    if (!site) return { error: "this isn't a LinkedIn or Indeed job page" };
    const id = jobId(site, url);
    if (!id) return { error: "couldn't tell which job this is from its address" };
    // Indeed keeps the description in one element; LinkedIn's class names change, so its text is cut by its headings.
    const own = site === 'indeed' ? textOf(doc.querySelector('#jobDescriptionText')) : '';
    const page = String((doc.body && doc.body.innerText) || '');
    let read = postingFromText(site, page);
    if (own.length >= MIN_TEXT) {
      const closed_text = closedNotice(page.replace(own, ''));
      const at = page.indexOf(own.slice(0, 60));
      read = { text: withPay(site, at > 0 ? page.slice(0, at) : '', own), closed: !!closed_text, closed_text };
    }
    if (read.error) return { error: read.error, wall: read.wall || '', ...(read.gone ? { gone: read.gone } : {}) };
    // the top card's own elements too: the banner can be in a line the page's text puts after the description's marker
    if (!read.closed && (read.closed_text = topCardNotice(doc))) read.closed = true;
    const title = textOf(doc.querySelector('h1')).split('\n')[0];
    const company = textOf(doc.querySelector(site === 'indeed'
      ? '[data-testid="inlineHeader-companyName"], [data-company-name="true"]'
      : '.job-details-jobs-unified-top-card__company-name, .jobs-unified-top-card__company-name, a[href*="/company/"]')).split('\n')[0];
    return { site, id, title, company, text: read.text, closed: read.closed, closed_text: read.closed_text || '', ...(read.pay ? { pay: read.pay } : {}), ...(read.posted ? { posted: read.posted } : {}) };
  }

  const SHORT_PAGE = 3000; // a page this short with the notice on a line of its own is a closed page with no posting left on it

  /**
   * Whether this page says the posting is closed, for a re-check: { site, id, closed, closed_text } for a page that is the
   * job's own (its posting is on it, or only a closed notice is), or { error, wall } for one that says nothing: a sign-in
   * wall, a captcha, a page still drawing. Only the words of the notice are kept: the posting's text is never returned,
   * and a page that says nothing is never taken for a closed one.
   */
  function recheckPage(doc, url) {
    const read = readPage(doc, url);
    if (!read.error) return { site: read.site, id: read.id, closed: read.closed, closed_text: read.closed_text };
    if (read.wall) return { error: read.error, wall: read.wall };
    if (read.gone) return { error: read.error, wall: '', gone: read.gone }; // the job's page itself is gone: not a closed notice
    // no posting text, but a closed page may have none left (Indeed's expired notice): its top card, or a short page
    // that is only the notice, says so
    const site = siteOf(url);
    const page = String((doc.body && doc.body.innerText) || '');
    const notice = topCardNotice(doc) || (page.length <= SHORT_PAGE ? closedNotice(page) : '');
    if (notice && site) return { site, id: jobId(site, url), closed: true, closed_text: notice };
    return { error: read.error, wall: '' };
  }

  const api = { topCard, cardFields, CLOSED_FRAGMENTS, GONE_FRAGMENTS, GONE_STATUS, goneNotice, goneOf, failure, closedNotice, closedNoticeIn, topCardNotice, topPay, siteOf, jobId, postingFromText, readPage, recheckPage, readUrl, recheckUrl, sameJobwatch, statusOf, BLOCKED_STATUS, HASH, HASH_RECHECK, OLD_HASH, OLD_HASH_RECHECK, markerKind };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.JWRead = api;

  // --- the content script ---------------------------------------------------------------------------------------

  if (typeof document === 'undefined' || typeof location === 'undefined' || typeof chrome === 'undefined' || !chrome.runtime || !chrome.runtime.id) return;
  if (!markerKind(location.hash)) return; // a page jobwatch didn't open: read nothing

  // Reloading or updating the extension leaves this copy in the page with nobody to talk to (chrome.runtime.id goes, and
  // sendMessage throws before there is a promise to catch). It then stops where it is: no more looks at the page, no
  // message, no error. The new extension drops the read itself (auto-reader.js, dropOrphaned).
  const runtime = chrome.runtime;
  const alive = () => { try { return !!runtime.id; } catch { return false; } };
  const ORPHANED = new Error('the extension was reloaded');
  const RELOADED = "the extension was reloaded. Reload jobwatch's page and press Read posting again.";

  /** Wait `ms`; throws ORPHANED when the extension went away meanwhile, which ends the read. */
  async function pause(ms) {
    await new Promise((r) => setTimeout(r, ms));
    if (!alive()) throw ORPHANED;
  }

  /** A message to the service worker and its answer; throws ORPHANED when there is no extension to hear it any more. */
  async function send(message) {
    if (!alive()) throw ORPHANED;
    try {
      return await runtime.sendMessage(message);
    } catch (e) {
      throw alive() ? e : ORPHANED;
    }
  }

  /** Say something to the service worker and don't wait: an answer that never comes is nothing to do anything about. */
  const tell = (message) => { send(message).catch(() => {}); };

  // The banner sits in a closed shadow root on a plain div: the site's own scripts find no id, class or text that names
  // the tool. Tests read it from this script's world (JWRead.bannerText).
  let bannerEl = null;
  function banner(text, ok) {
    if (!bannerEl) {
      const host = document.createElement('div');
      host.style.cssText = 'position:fixed;top:0;left:0;width:0;height:0;z-index:2147483647';
      const shadow = host.attachShadow({ mode: 'closed' });
      bannerEl = document.createElement('div');
      bannerEl.setAttribute('role', 'status');
      bannerEl.style.cssText = 'position:fixed;top:12px;left:50vw;transform:translateX(-50%);width:max-content;max-width:520px;' +
        'padding:10px 16px;border-radius:10px;font:600 14px/1.4 system-ui,sans-serif;color:#fff;box-shadow:0 6px 24px rgba(0,0,0,.3)';
      shadow.append(bannerEl);
      document.documentElement.appendChild(host);
    }
    bannerEl.style.background = ok ? '#1f8f5f' : '#b45309';
    bannerEl.textContent = `jobwatch: ${text}`;
  }
  api.bannerText = () => (bannerEl ? bannerEl.textContent : null);

  /** A page that says its posting is gone is looked at once more, a moment later, before it is taken at its word (a page
   * still drawing is never called gone): what it says then. Any other page is as it was. */
  async function settleGone(seen, look, status) {
    if (!goneOf(seen, status)) return seen;
    await pause(SETTLE_MS);
    return look();
  }

  async function run() {
    banner('reading this posting…', true);
    // The site refusing the page (HTTP 403, 429, 999): say so at once and read nothing, so automatic reading stops
    const status = statusOf(typeof performance === 'undefined' ? null : performance);
    if (BLOCKED_STATUS.includes(status)) {
      const error = `the site refused the page (HTTP ${status})`;
      tell({ type: 'readFailed', error: `${error}.`, status, wall: 'blocked' });
      return banner(`${error}. Open the job on the site yourself to check.`, false);
    }
    const until = Date.now() + WAIT_MS;
    let read = readPage(document, location.href);
    // a page that shows a wall (sign-in, captcha, account notice) is not waited on: only one that is still drawing
    while (read.error && !read.wall && Date.now() < until && /no posting text/.test(read.error)) {
      await pause(POLL_MS); // the page draws the description after it loads
      read = readPage(document, location.href);
    }
    read = await settleGone(read, () => readPage(document, location.href), status);
    if (read.error) {
      const gone = goneOf(read, status);
      // a tab jobwatch's page opened behind the person's (see page-bridge.js) tells that page, which says so
      tell({ type: 'readFailed', ...failure(read, status) });
      return banner(gone ? `${failure(read, status).error} The job is likely closed: there is nothing to read here.`
        : `${read.error}. Sign in to the site in this tab if needed, then press Read posting again.`, false);
    }
    // The page draws its top card after the description sometimes: an open-looking page is looked at once more, a moment
    // later, before it is called open (a closed notice that arrives late is as good as one that was there)
    if (!read.closed) {
      await pause(SETTLE_MS);
      const again = readPage(document, location.href);
      if (!again.error && again.closed) read = again;
    }
    try { history.replaceState(null, '', location.pathname + location.search); } catch { /* the page is going away */ }
    let r;
    try {
      r = await send({ type: 'readPosting', site: read.site, id: read.id, title: read.title, company: read.company, text: read.text, closed: read.closed, closed_text: read.closed_text, pay: read.pay, posted: read.posted, url: location.href });
    } catch (e) {
      if (e === ORPHANED) throw e;
      return banner(`couldn't reach the extension: ${e.message}`, false);
    }
    if (!r || !r.ok) return banner((r && r.error) || 'jobwatch did not answer', false);
    // A closed posting is said in amber and stays on screen longer: it is the thing the person most needs to see.
    banner(r.said || 'posting saved', !(r.closed || read.closed));
    setTimeout(closeTab, r.closed || read.closed ? CLOSE_CLOSED_MS : CLOSE_MS);
  }

  /** A re-check (auto-read only): is the posting closed? The page's top card and words are looked at, as for a read, and only
   * the answer goes to the service worker (which ignores it from any tab it did not open itself for this). A page that
   * shows a wall or no posting at all is reported as a failure, never as a closed posting. */
  async function recheck() {
    const status = statusOf(typeof performance === 'undefined' ? null : performance);
    if (BLOCKED_STATUS.includes(status)) {
      tell({ type: 'readFailed', error: `the site refused the page (HTTP ${status}).`, status, wall: 'blocked' });
      return;
    }
    const until = Date.now() + WAIT_MS;
    let seen = recheckPage(document, location.href);
    while (seen.error && !seen.wall && Date.now() < until && /no posting text/.test(seen.error)) {
      await pause(POLL_MS);
      seen = recheckPage(document, location.href);
    }
    seen = await settleGone(seen, () => recheckPage(document, location.href), status);
    if (seen.error) {
      tell({ type: 'readFailed', ...failure(seen, status) });
      return;
    }
    if (!seen.closed) { // an open-looking page is looked at once more, for a top card drawn late
      await pause(SETTLE_MS);
      const again = recheckPage(document, location.href);
      if (!again.error && again.closed) seen = again;
    }
    try { history.replaceState(null, '', location.pathname + location.search); } catch { /* the page is going away */ }
    tell({ type: 'recheckPage', site: seen.site, id: seen.id, closed: !!seen.closed, closed_text: seen.closed_text || '' });
  }

  /** The service worker closes the tab (chrome.tabs.remove): a page can close only a tab it opened itself with a short
   * history, which LinkedIn's redirects defeat. window.close is the fallback when the worker doesn't answer ok. A copy
   * whose extension is gone leaves the tab as it is. */
  async function closeTab() {
    let r;
    try { r = await send({ type: 'closeReadTab' }); } catch { r = null; }
    if (alive() && (!r || !r.ok)) window.close();
  }

  const rechecking = markerKind(location.hash) === 'recheck';
  (rechecking ? recheck() : run()).catch((e) => {
    if (e !== ORPHANED) throw e;
    if (!rechecking) banner(RELOADED, false); // not left saying "reading this posting…" for ever
  });
})(typeof globalThis !== 'undefined' ? globalThis : this);
