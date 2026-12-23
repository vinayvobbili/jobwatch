/**
 * Service worker: the only part that talks to jobwatch, and the one that knows what's going on in a tab.
 *
 * The side panel (sidepanel.js) asks it to scan, fill and draft. Content scripts tell it when the
 * person submits; it keeps those answers as pending per tab (chrome.storage.session) and posts them to
 * jobwatch only once the page looks like a finished submission.
 */
import './logic.js';
import './logic-entries.js';
import './logic-match.js';
import './logic-rows.js';
import './logic-plan.js';
import './logic-pages.js';
import './passive.js';
import './read-posting.js';
import './auto-read.js';
import './grow-entries.js';
import './certs.js';
import './more-entries.js';
import * as autoReader from './auto-reader.js';
import * as applyBind from './apply-bind.js';
import { keepTyped, learnedAct, learnedKey, learnedList, noteLearned } from './learn-keep.js';
import { readProfile } from './profile-keep.js';
import { ApiError, api, getSettings, toBase64 } from './lib.js';
import { pickChoices, pickListed } from './pick.js';
import { matchedPast } from './past-match.js';

const JW = globalThis.JW;
const JWRead = globalThis.JWRead;
const JWPassive = globalThis.JWPassive;
// logic.js and its parts, in load order (the same list as manifest.json's, sidepanel.html's and options.html's)
const LOGIC_SCRIPTS = ['logic.js', 'logic-entries.js', 'logic-match.js', 'logic-rows.js', 'logic-plan.js', 'logic-pages.js'];
// page.js and its parts, in load order (page-see.js starts the object they share; page.js comes last)
const FORM_SCRIPTS = ['page-see.js', 'page-sites.js', 'page-labels.js', 'page-combo.js', 'page-write.js', 'page-marks.js',
  'page-submit.js', 'page.js'];
// what is injected to read and fill a form (add-entry.js: only so a scan can say which sections have an Add button)
const PAGE_SCRIPTS = [...LOGIC_SCRIPTS, 'workday.js', 'fill-check.js', 'add-entry.js', ...FORM_SCRIPTS];
const PENDING_MAX_MS = 30 * 60 * 1000;
const SUBMITTED_TIMEOUT_MS = 90 * 1000; // files to keep, and resume-kit to tell which version was sent
const TAILOR_TIMEOUT_MS = 6 * 60 * 1000; // resume-kit drafts, then renders the PDF: a minute or two, up to its own limits
const ATS_TIMEOUT_MS = 3 * 60 * 1000; // the first check of a job asks a model for the posting's terms
const POSTING_TIMEOUT_MS = 90 * 1000; // jobwatch looks for the job's company board and scores it before it answers
const POSTING_SLOW = "It may still be filling the job in: open jobwatch's Today to see, then press Read posting again if it isn't.";
const pendingKey =(tabId) => `pending:${tabId}`;
const ctxKey = (tabId) => `ctx:${tabId}`;
const recordedKey = (tabId) => `recorded:${tabId}`; // what the last recorded application kept, until the panel's card is closed
const readDoneKey = (tabId) => `readDone:${tabId}`; // a tab whose posting was read and given to jobwatch: it may be closed
const formKey = (tabId) => `form:${tabId}`; // { host, at }: an application form was read or sent on the tab (see record)

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  const tabId = msg.tabId || (sender.tab && sender.tab.id);
  handle(msg, tabId, sender)
    .then((r) => sendResponse({ ok: true, ...(r || {}) }))
    .catch((e) => sendResponse({ ok: false, error: e instanceof ApiError || e.expected ? e.message : `Something went wrong: ${e.message}`,
      ...(e.blocked ? { blocked: e.blocked } : {}) }));
  return true;
});

// The toolbar button opens the side panel. Handling the click ourselves (rather than setPanelBehavior's
// openPanelOnActionClick) is what makes the grant of activeTab certain: onClicked is "executing an action".
// sidePanel.open must be called straight away, while the click's user gesture is still alive: setOptions is sent
// first and not awaited (Chrome handles them in order), because awaiting it would let the gesture lapse.
// Each tab gets its own panel page, pinned to that tab (sidepanel.html?tab=<id>); the window-wide default is
// disabled, so a tab where the icon wasn't clicked shows no panel instead of another tab's.
// An installed web app's window (a PWA such as LinkedIn's) and a popup have no side panel: the open fails or does
// nothing. There the same page opens in a small popup window beside the app's window (panelWindow below), one per tab.
// The window's type is only known after an async call, so sidePanel.open is still called first, and the popup is
// the answer when the window is not an ordinary one or when open says no.
chrome.action.onClicked.addListener((tab) => {
  let opened;
  try {
    chrome.sidePanel.setOptions({ tabId: tab.id, path: `sidepanel.html?tab=${tab.id}`, enabled: true }).catch(() => {});
    opened = chrome.sidePanel.open({ tabId: tab.id }).then(() => true, () => false);
  } catch {
    opened = Promise.resolve(false); // no side panel API in this kind of window
  }
  Promise.all([opened, chrome.windows.get(tab.windowId).catch(() => null)]).then(([ok, win]) => {
    if (!ok || JW.panelHome(win && win.type) === 'window') return panelWindow(tab, win);
  });
});
chrome.sidePanel.setOptions({ enabled: false }).catch(() => {});

// Panel popups by tab, kept in memory: a worker that Chrome stopped forgets them and finds its own by address.
const panelWindows = new Map(); // tab id -> window id
async function panelWindow(tab, win) {
  const url = chrome.runtime.getURL(`sidepanel.html?tab=${tab.id}`);
  let id = panelWindows.get(tab.id);
  if (!id) {
    const [found] = await chrome.tabs.query({ url }).catch(() => []);
    id = found && found.windowId;
  }
  if (id) {
    try {
      await chrome.windows.update(id, { focused: true });
      panelWindows.set(tab.id, id);
      return;
    } catch {
      panelWindows.delete(tab.id); // the person closed it
    }
  }
  const made = await chrome.windows.create({ url, type: 'popup', ...JW.panelBounds(win) });
  panelWindows.set(tab.id, made.id);
}

chrome.windows.onRemoved.addListener((windowId) => {
  for (const [tabId, id] of panelWindows) if (id === windowId) panelWindows.delete(tabId);
});

chrome.tabs.onRemoved.addListener((tabId) => {
  chrome.storage.session.remove([pendingKey(tabId), ctxKey(tabId), readDoneKey(tabId), recordedKey(tabId), learnedKey(tabId), formKey(tabId)]);
  readTabEnded(tabId, 'The posting tab was closed before it was read.');
  autoReader.onTabRemoved(tabId);
  const id = panelWindows.get(tabId);
  if (id) chrome.windows.remove(id).catch(() => {}); // its tab is gone, so is its panel
});

// What jobwatch's own page may ask of this extension (page-bridge.js asks with `ping`). The page works with an older
// extension too, which doesn't know `ping` and so counts as having none of these: a new one is added here when the
// page starts to use it.
// neutralMarker: Read posting's address marker is #rp-read (jobwatch's page sends #jobwatch-read to an older build)
const CAPABILITIES = ['readInBackground', 'autoRead', 'neutralMarker'];

// --- Reading postings by itself (auto-reader.js): the alarms, and the events that make it look again ------------

autoReader.ensureAlarms();
chrome.runtime.onInstalled.addListener((details) => {
  autoReader.ensureAlarms();
  // reloaded or updated: a page being read then has a script that can no longer answer
  if (details && details.reason === 'update') autoReader.dropOrphaned();
});
chrome.runtime.onStartup.addListener(() => autoReader.startup());
chrome.alarms.onAlarm.addListener((alarm) => { if (autoReader.isAutoAlarm(alarm)) autoReader.tick(); });
chrome.idle.onStateChanged.addListener(() => autoReader.tick()); // the person went idle, or came back: look again
chrome.tabs.onActivated.addListener(() => autoReader.tick()); // ... or switched tabs
chrome.tabs.onUpdated.addListener((tabId, change, tab) => autoReader.onTabUpdated(tabId, change, tab));

const AUTO_COMMANDS = ['pause', 'resume', 'off', 'on'];

/** The popup, the options page and jobwatch's own page (through page-bridge.js) may look at the auto-read status, press
 * Pause, Resume, Off and On, and bring the tab a stop kept open to the front ("Open the tab"); a page may do it only if
 * it is the paired jobwatch's. Nothing else changes it. */
async function autoReadControl(msg, sender) {
  if (sender.tab && !String(sender.url || '').startsWith(chrome.runtime.getURL(''))) { // the options page opens in a tab
    const settings = await getSettings();
    if (!JWRead.sameJobwatch(sender.origin || sender.url, settings.serverUrl)) throw new Expected('Only your own jobwatch page can do that.');
  }
  if (msg.type === 'autoReadStatus') return autoReader.status();
  if (msg.type === 'autoReadOpenTab') return autoReader.openKept(msg.front === true);
  if (!AUTO_COMMANDS.includes(msg.command)) throw new Expected('Unknown command.');
  return autoReader.command(msg.command);
}

async function handle(msg, tabId, sender) {
  switch (msg.type) {
    case 'ping': return { capabilities: CAPABILITIES };
    case 'autoReadStatus':
    case 'autoReadCommand':
    case 'autoReadOpenTab': return autoReadControl(msg, sender); // "Open the tab": the panel's, or jobwatch's own page's
    case 'open': return open(tabId);
    case 'status': return status();
    case 'test': return { ...(await ping(msg.settings)) };
    case 'analyze': return analyze(tabId);
    case 'fill': return fill(tabId, msg.items);
    case 'held': return held(tabId); // after Fill: which fields still hold an answer (never the values)
    case 'growEntries': return growEntries(tabId); // the one press the extension makes: Add Another under work experience
    case 'structure': return structure(tabId); // the panel's "Copy what jobwatch sees": the form without a single value
    case 'draft': return draft(tabId, msg.question, msg.words, msg.others, msg.facts);
    case 'draftReply': return draftReply(tabId, msg.followup);
    case 'openSource': return openSource(msg.cite); // a tag's "Your story" and the like (page.js)
    case 'fillReply': return fillReply(tabId, msg.text, msg.fingerprint, msg.replace);
    case 'posting': return posting(tabId);
    case 'readProfile': return readProfile(tabId, await pairedSettings(), Expected); // the panel's Read this profile
    // a page read by itself (auto-reader.js) answers to the auto-reader; one jobwatch's Read posting button opened, as before
    case 'readPosting': return (await autoReader.owns(sender)) ? autoReader.onPosting(msg, sender) : readPosting(msg, sender);
    case 'recheckPage': return (await autoReader.owns(sender)) ? autoReader.onRecheck(msg, sender) : { ok: false }; // from no other tab
    case 'readInBackground': return readInBackground(msg, sender);
    case 'applyPressed': return applyPressed(msg, sender);
    case 'readFailed': return (await autoReader.owns(sender)) ? autoReader.onFailed(msg, sender) : readFailed(msg, sender);
    case 'closeReadTab': return closeReadTab(sender);
    case 'importList': return importList(tabId);
    case 'importState': return { running: [...listImports].map(([tabId, source]) => ({ tabId, source })), runs: await listRuns() };
    case 'importStatus': return importStatus(msg.run);
    case 'importClose': return importClose(msg.run);
    case 'passiveSeen': return sender.tab ? passiveSeen(msg.records) : {};
    case 'importPassive': return importPassive();
    case 'addApplications': return addApplications(msg.applications);
    case 'tailor': return tailor(tabId);
    case 'choose': return choose(tabId, msg.key);
    case 'track': return track(tabId, msg.any === true);
    case 'resumeFile': return resumeFile(tabId, msg.general === true);
    case 'resumeScore': return resumeScore(tabId, msg.start);
    case 'clearFile': return clearFile(tabId, msg.id);
    case 'reveal': return inField(tabId, msg.id, (id) => globalThis.JWPage.reveal(id));
    case 'unmark': return inField(tabId, msg.id, (id) => globalThis.JWPage.unmark(id));
    case 'ats': return ats(tabId);
    case 'cover': return cover(tabId, msg.tone, msg.emphasis, msg.mode);
    case 'fillCover': return fillCover(tabId, msg.text, msg.replace);
    case 'fillCoverFile': return fillCoverFile(tabId, msg.text);
    case 'captured': return captured(tabId, msg, sender);
    case 'typed': return sender.tab ? keepTyped(msg, sender) : {}; // from a form's page (learn.js), nowhere else
    case 'learned': return learnedList(tabId);
    case 'learnedAct': return learnedAct(msg);
    case 'looksSubmitted': return record(tabId, true); // a thank-you phrase came up after Submit (page-submit.js)
    case 'markSubmitted': return record(tabId); // the panel's "Mark as applied" (panel-unsure.js)
    case 'formChanged': // for the side panel, which hears these straight from the content script
    case 'suggestion':
    case 'answered': return {};
    default: throw new Error(`unknown message ${msg.type}`);
  }
}

class Expected extends Error {
  expected = true;
}

// --- the side panel -------------------------------------------------------------------------------------

async function open(tabId) {
  const t = { tabId, allFrames: true };
  try {
    await chrome.scripting.executeScript({ target: t, files: [...PAGE_SCRIPTS, 'learn.js'] });
    await chrome.scripting.executeScript({ target: t, func: () => { if (globalThis.JWPage) { globalThis.JWPage.watch(); if (globalThis.JWLearn) globalThis.JWLearn.start(); } } });
  } catch {
    throw new Expected("This page can't be filled. Open the application form, click the jobwatch icon on that tab, and try again.");
  }
}

/** jobwatch's ping. Whether it shows Pip (look.mascot) is kept for the panel and the settings page (look.js). */
async function ping(settings, timeout) {
  const p = await api('/ext/ping', { settings, timeout });
  await chrome.storage.local.set({ mascot: p.look?.mascot !== false }); // an older jobwatch sends no look: shown
  return p;
}

async function status() {
  const s = await getSettings();
  if (!s.token) return { paired: false };
  try {
    const p = await ping(s, 4000);
    return { paired: true, reachable: true, version: p.version, features: p.features || [], drafts: p.drafts || null };
  } catch (e) {
    return { paired: true, reachable: false, error: e.message };
  }
}

async function tabUrl(tabId) {
  return (await chrome.tabs.get(tabId)).url || '';
}

const OWN_PAGE = /(^|\.)(linkedin|indeed)\.com$/i; // their pages' titles are theirs, not the job's: jobwatch tells those jobs by their id

/**
 * The company and title the tab's page shows (page.js `info`), read when the person asks for something about this job.
 * jobwatch uses them to tell the job when the page's address is not one it keeps: the company's own careers site, for a
 * job it found on LinkedIn or Indeed. Nothing is read from a LinkedIn or Indeed page, and a page that can't be read gives ''.
 */
async function pageInfo(tabId) {
  const none = { company: '', title: '' };
  try {
    if (OWN_PAGE.test(new URL(await tabUrl(tabId)).hostname)) return none;
    const t = { tabId, allFrames: true };
    await chrome.scripting.executeScript({ target: t, files: PAGE_SCRIPTS });
    const results = await chrome.scripting.executeScript({ target: t, func: () => (globalThis.JWPage ? globalThis.JWPage.info() : null) });
    return results.reduce((got, r) => ({ company: got.company || (r.result && r.result.company) || '', title: got.title || (r.result && r.result.title) || '' }), none);
  } catch {
    return none;
  }
}

/** What jobwatch needs to tell which job this tab is for: its address, and the company and title the page shows (kept from the last scan, else read now). */
async function where(tabId) {
  const url = await tabUrl(tabId);
  const key = ctxKey(tabId);
  const kept = (await chrome.storage.session.get(key))[key];
  const same = kept && kept.url === url ? kept : {};
  if (same.info) return { url, ...same.info };
  const info = await pageInfo(tabId);
  await chrome.storage.session.set({ [key]: { ...same, url, info } });
  return { url, ...info };
}

/** The certifications on file this tab's form lacks (grow-entries.js found them): { ids, notes: [{ id, name, error,
 * tried }] }, empty for another address. */
async function keptSkip(tabId, url) {
  const kept = (await chrome.storage.session.get(`certSkip:${tabId}`))[`certSkip:${tabId}`];
  return kept && kept.url === url ? { ids: kept.ids || [], notes: kept.notes || [] } : { ids: [], notes: [] };
}

/** Add `got`'s certifications the list lacks (ids, and each one's note) to this tab's kept ones. */
async function keepSkip(tabId, url, got) {
  if (!got.skip || !got.skip.length) return;
  const kept = await keptSkip(tabId, url);
  const notes = [...kept.notes, ...(got.notInList || []).filter((n) => !kept.notes.some((k) => k.id === n.id))];
  await chrome.storage.session.set({ [`certSkip:${tabId}`]: { url, ids: [...new Set([...kept.ids, ...got.skip])], notes } });
}

/** The empty sections jobwatch added nothing to on this tab's form, these with the ones seen before (an earlier step's
 * Languages stays named on the next step: the person dismisses it, a read of the page never does). */
async function keepSections(tabId, url, now) {
  const key = `passedSections:${tabId}`;
  const kept = (await chrome.storage.session.get(key))[key];
  const all = [...new Set([...(kept && kept.url === url ? kept.sections : []), ...now])];
  if (all.length) await chrome.storage.session.set({ [key]: { url, sections: all } });
  return all;
}

/**
 * The sites of frames the person sees that no frame's scan came from, and that the extension has no access to: the
 * panel offers to allow each one (panel-frames.js, an optional host permission asked for on that click alone).
 */
async function framesToAllow(results) {
  const origins = [...new Set(results.flatMap((r) => (r.result && r.result.blocked) || []))];
  const out = [];
  for (const o of origins) if (!(await chrome.permissions.contains({ origins: [`${o}/*`] }).catch(() => false))) out.push(o);
  return out;
}

/**
 * Scan every frame, gather what jobwatch knows, and build the review rows. Fields another tool
 * (Simplify, Chrome autofill, a password manager) already filled come back as "filled" and start unticked.
 */
async function analyze(tabId, skip) {
  const url = await tabUrl(tabId);
  const settings = await getSettings();
  // the certifications on file this form's list lacks (grow-entries.js found them): left out of every read of this form,
  // so entry n stays the certification Add Another filled it with
  const kept = await keptSkip(tabId, url);
  if (skip === undefined) skip = kept.ids;
  if (!settings.token) throw new Expected('Pair the extension with jobwatch first: run "jobwatch", then paste its token into this extension\'s options.');

  const results = await chrome.scripting.executeScript({ target: { tabId, allFrames: true }, func: () => (globalThis.JWPage ? globalThis.JWPage.scan() : null) });
  const fields = [];
  const addable = {}; // section kind -> the frame whose Add button opens one
  const passed = new Set(); // headings of the empty sections jobwatch adds nothing to (Languages)
  let info = { company: '', title: '' };
  const unseen = JW.unseenFrames(results.map((r) => ({ id: r.frameId, top: r.frameId === 0, key: r.result && r.result.key, frames: (r.result && r.result.frames) || [] })));
  const noAi = results.some((r) => r.result && r.result.noAi && !unseen.has(r.frameId));
  let next = '';
  for (const r of results) {
    if (!r.result || !r.result.fields.length || unseen.has(r.frameId)) continue; // a frame the person can't see
    next = next || r.result.next || '';
    for (const k of r.result.addable || []) if (!(k in addable)) addable[k] = r.frameId;
    for (const s of r.result.passed || []) passed.add(s);
    for (const f of r.result.fields) fields.push({ ...f, id: `${r.frameId}:${f.id}`, frameId: r.frameId });
    info = { company: info.company || r.result.info.company, title: info.title || r.result.info.title };
  }
  const blocked = await framesToAllow(results);
  if (!fields.length && blocked.length) {
    throw Object.assign(new Expected(`The form is in a frame from ${JW.hostOf(blocked[0])}, which Chrome lets jobwatch read only once you allow that site.`), { blocked });
  }
  if (!fields.length) throw new Expected('No form fields found on this page. Open the application form and try again.');
  // names a step doesn't show are the ones this address was told by before (track keeps the posting's)
  const before = (await chrome.storage.session.get(ctxKey(tabId)))[ctxKey(tabId)];
  if (before && before.url === url && before.info) info = { company: info.company || before.info.company || '', title: info.title || before.info.title || '' };

  // the page's company and title go along: on the company's own careers page of a job found on LinkedIn, they are what tells the job
  // `job`: the key of the job whose Apply opened this tab (apply-bind.js), so a form on any host is still that job's
  const opened = await applyBind.jobFor(tabId);
  const ctx = await api(`/ext/context?${new URLSearchParams({ url, company: info.company, title: info.title, ...(opened ? { job: opened } : {}) })}`, { settings });
  const details = ctx.applicant || {};
  const resume = ctx.resume;
  const certs = (ctx.certifications || []).filter((c) => !skip.includes(c.id));
  const planOpts = { resume: resume && resume.name, resumeHeld: !!(resume && resume.auto_draft), workHistory: ctx.work_history || [], education: ctx.education || [], company: (ctx.job && ctx.job.company) || info.company || '', jobCountry: (ctx.job && ctx.job.country) || '', jobCountries: (ctx.job && ctx.job.countries) || [],pay: ctx.pay || null, noAi, certifications: certs, certsLeftOut: (ctx.certifications || []).length - certs.length, languages: ctx.languages };
  let items = JW.buildPlan(fields, details, ctx.answers || [], planOpts);
  // a question asked in other words than an earlier one: a model's kept verdict says which (past-match.js)
  const mapped = await matchedPast(items, ctx.answers || [], settings);
  if (mapped) items = JW.buildPlan(fields, details, ctx.answers || [], { ...planOpts, mapped });
  const more = globalThis.JWMore.plan(fields, details, ctx.languages); // the Websites and Languages entries wanted
  items.forEach((it, i) => { it.frameId = fields[i].frameId; });
  await pickChoices(items, settings); // a list whose words don't say which choice is the profile's: the model picks (pick.js)
  // a form with a certifications section: each registered certificate file goes in its documents box, the rest are listed
  const docs = globalThis.JWCerts.documents(items, certs, items.some((it) => it.cert) || 'cert' in addable);
  items.push(...docs.rows);
  const addOff = (await chrome.storage.local.get('addEntries')).addEntries === false;
  await chrome.storage.session.set({ [ctxKey(tabId)]: { job: ctx.job, resume: resume || null, url, info } });
  await formRead(tabId, url, JW.applicationForm(fields));
  // an empty Websites or Languages section Fill is about to add entries to is not "passed over"
  const headings = await keepSections(tabId, url, [...passed]);
  const coming = (s) => { const at = globalThis.JWMore.place([s]); return !!at && !addOff && more.counts[at.kind] > 0 && at.kind in addable; };
  return {
    items, info, noAi, next, blocked,
    job: ctx.job ? { title: ctx.job.title, company: ctx.job.company } : null,
    answers: (ctx.answers || []).length,
    resume: resume ? { name: resume.name, tailored: !!resume.tailored, auto_draft: !!resume.auto_draft, review: resume.review || '', general: resume.general || null } : null,
    canTailor: !!ctx.can_tailor,
    choices: ctx.choices || [], // no job: its name fits several, and the person says which (choose)
    workCount: (ctx.work_history || []).length, // the roles on file: how many work experience entries the form is given
    eduCount: (ctx.education || []).length, // the degrees on file: how many education entries (added only when there is more than one)
    certCount: certs.length, // the certifications on file: how many certification entries
    langCount: more.counts.language, siteCount: more.counts.website,
    sectionNotes: addOff ? { website: "Adding entries is turned off in jobwatch's options, so none is added here.", language: "Adding entries is turned off in jobwatch's options, so none is added here." } : more.notes,
    addable, addOff, certNeeds: docs.needs, // sections with an Add button; Settings' Add Another off; certificate files to give
    // what Fill passed over on this form, kept whatever the page shows now: the certifications its list lacks (with
    // why, and the certificate file that had nowhere to go), and the empty sections jobwatch adds nothing to
    leftOut: kept.notes.map((n) => ({ ...n, file: ((ctx.certifications || []).find((c) => c.id === n.id) || {}).file_name || '' })),
    otherSections: headings.filter((s) => !coming(s)),
    kitReady: ctx.kit_ready === undefined ? null : !!ctx.kit_ready, // null: an older jobwatch that doesn't say
  };
}

/**
 * Fill this application on a job jobwatch doesn't track: the application page's job text (when it shows one) and its
 * address go to the person's own jobwatch (POST /ext/posting), which adds the job as one to apply to (never applied)
 * or fills in the one it has, so a resume can be tailored for it. Unless `any` (the person pressed Add the posting),
 * a job with no description to tailor from is not added: jobwatch answers why.
 */
async function track(tabId, any) {
  const settings = await pairedSettings();
  const { url, company, title } = await where(tabId);
  let page = null;
  try {
    await chrome.scripting.executeScript({ target: { tabId }, files: PAGE_SCRIPTS });
    const [read] = await chrome.scripting.executeScript({ target: { tabId }, func: () => (globalThis.JWPage && globalThis.JWPage.readPosting ? globalThis.JWPage.readPosting() : null) });
    page = read && read.result;
  } catch { /* the page can't be read: its address alone may still lead to the posting */ }
  const text = page && page.text.length >= 200 ? page.text : '';
  const body = { company: company || (page && page.company) || '', title: title || (page && page.title) || '', page_url: url,
    ...(text ? { text } : {}), ...(any ? {} : { only_with_text: true }) };
  const r = await api('/ext/posting', { method: 'POST', body, settings });
  // the names the posting was saved or found by are the ones every later call (tailor, ATS check, resume) tells the
  // job by: the page's own may be empty on a form step, and then the job just saved was "not tracked" a moment later
  if ((body.company && !company) || (body.title && !title)) {
    const key = ctxKey(tabId);
    const kept = (await chrome.storage.session.get(key))[key] || {};
    if (kept.url === url) await chrome.storage.session.set({ [key]: { ...kept, info: { company: body.company, title: body.title } } });
  }
  return { ...r, link: `${settings.serverUrl}/#${r.where}` };
}

/** The resume to open and review before submitting: the job's own, or (`general`) the watchlist's. */
async function resumeFile(tabId, general) {
  return { file: await fetchResume(await tabUrl(tabId), tabId, general) };
}

/**
 * The resume score of this page's job (POST /ext/resume-score): `start` begins one in the background when there's
 * none (10 minutes or more). The panel asks again now and then and shows how long it has run.
 */
async function resumeScore(tabId, start) {
  const settings = await pairedSettings();
  try {
    return await api('/ext/resume-score', { method: 'POST', body: { ...(await where(tabId)), start: start === true }, settings });
  } catch (e) {
    throw oldJobwatch(e, 'the resume score');
  }
}

/** Take the file out of an upload field the extension attached it to (the page's own remove button may still be needed). */
async function clearFile(tabId, id) {
  const [frame, field] = String(id).split(':');
  const [r] = await chrome.scripting.executeScript({ target: { tabId, frameIds: [+frame] }, func: (l) => globalThis.JWPage.fill(l), args: [[{ id: field, kind: 'file', clear: true }]] });
  return { result: (r && r.result && r.result[0]) || { ok: false, error: 'The page changed; scan again' } };
}

/** Run `func(fieldId)` in the frame that holds a scanned field ("frame:field"): the panel's jump links and marks. */
async function inField(tabId, id, func) {
  const [frame, field] = String(id).split(':');
  const [r] = await chrome.scripting.executeScript({ target: { tabId, frameIds: [+frame] }, func, args: [field] });
  return { result: r ? r.result : null };
}

/** The job this form is for, of the several its name fits (the resume card's choice): jobwatch keeps the form's
 * address on that job, so the next read of the form, and each later step, finds it. */
async function choose(tabId, key) {
  return api('/ext/choose', { method: 'POST', body: { ...(await where(tabId)), key } });
}

/** Tailor a resume to this page's job with resume-kit (in jobwatch), and attach that one from now on. */
async function tailor(tabId) {
  const r = await api('/ext/tailor', { method: 'POST', body: await where(tabId), timeout: TAILOR_TIMEOUT_MS });
  const key = ctxKey(tabId);
  const ctx = (await chrome.storage.session.get(key))[key] || {};
  await chrome.storage.session.set({ [key]: { ...ctx, resume: r.resume } });
  // `checked`, not `ok`: the reply's own `ok` says the call worked
  return { resume: r.resume, checked: r.ok, pages: r.pages, problems: r.problems || [], isNew: r.new };
}

/** Fill the rows chosen; a certification entry's (with an answer for its name) after the rest, name first
 * (grow-entries.js certsFirst): a certification the form's list lacks is passed over for the next one on file. */
async function fill(tabId, items) {
  const named = new Set(items.filter((it) => it.cert && it.key === 'cert.name' && it.certId).map((it) => it.cert));
  const later = items.filter((it) => it.cert && named.has(it.cert));
  const now = items.filter((it) => !(it.cert && named.has(it.cert)));
  const { results } = now.length ? await fillNow(tabId, now) : { results: [] };
  if (!later.length) return { results };
  const url = await tabUrl(tabId);
  const before = (await keptSkip(tabId, url)).ids;
  const got = await globalThis.JWGrow.certsFirst({
    read: (skip) => analyze(tabId, [...before, ...(skip || [])]),
    fill: async (rows) => (await fillNow(tabId, rows.map(({ id, kind, value, source, certId, key, question }) => ({ id, kind, value, source, certId, key, question })))).results,
  }, later);
  await keepSkip(tabId, url, got);
  return { results: [...results, ...got.results], notInList: got.notInList };
}

async function fillNow(tabId, items) {
  const url = await tabUrl(tabId);
  const byFrame = new Map();
  const resumes = {}; // the job's own and the general one, each fetched once
  for (const it of items) {
    const [frame, id] = it.id.split(':');
    const out = { id, kind: it.kind, value: it.value };
    if (it.suggest) out.suggest = it.suggest; // a drafted answer: never over one already there, marked on the page
    if (it.source === 'resume') {
      const which = it.which === 'general' ? 'general' : 'kept';
      if (!resumes[which]) resumes[which] = await fetchResume(url, tabId, which === 'general');
      out.resume = resumes[which];
      out.main = true;
    }
    // a registered certificate file only, marked so the page never takes it for the resume it was sent
    if (it.source === 'cert' && it.kind === 'file') Object.assign(out, { resume: await fetchCert(it.certId), cert: true });
    if (!byFrame.has(+frame)) byFrame.set(+frame, []);
    byFrame.get(+frame).push(out);
  }
  const done = await fillFrames(tabId, byFrame);
  // a search box whose list words the answer its own way: the model picks the entry, and Fill picks that one (pick.js)
  return { results: await pickListed(items, done, await getSettings(), (rows) => fillFrames(tabId, framesOf(rows))) };
}

function framesOf(rows) {
  const byFrame = new Map();
  for (const it of rows) {
    const [frame, id] = it.id.split(':');
    if (!byFrame.has(+frame)) byFrame.set(+frame, []);
    byFrame.get(+frame).push({ ...it, id });
  }
  return byFrame;
}

/** Fill each frame's rows (page.js), the results with their "frame:field" ids. */
async function fillFrames(tabId, byFrame) {
  const done = [];
  for (const [frameId, list] of byFrame) {
    const [r] = await chrome.scripting.executeScript({ target: { tabId, frameIds: [frameId] }, func: (l) => globalThis.JWPage.fill(l), args: [list] });
    for (const res of r.result) done.push({ ...res, id: `${frameId}:${res.id}` });
  }
  return done;
}

/**
 * Add Another for each role of the work history the form lacks, and fill each new entry (grow-entries.js), unless
 * Settings turned it off. The only press the extension makes on a page (add-entry.js).
 */
async function growEntries(tabId) {
  if ((await chrome.storage.local.get('addEntries')).addEntries === false) return { added: [], stopped: '', off: true };
  const url = await tabUrl(tabId);
  const before = (await keptSkip(tabId, url)).ids;
  const got = await globalThis.JWGrow.grow({
    read: (skip) => analyze(tabId, [...before, ...(skip || [])]),
    press: async (frameId, kind) => {
      const target = { tabId, frameIds: [frameId] };
      await chrome.scripting.executeScript({ target, files: ['add-entry.js'] });
      const [r] = await chrome.scripting.executeScript({ target, func: (k) => globalThis.JWAdd.press(k), args: [kind] });
      return (r && r.result) || { ok: false, error: 'The page did not answer.' };
    },
    fill: async (items) => (await fillNow(tabId, items.map(({ id, kind, value, source, certId, key, question }) => ({ id, kind, value, source, certId, key, question })))).results,
  });
  await keepSkip(tabId, url, got);
  return got;
}

/** The form's structure with every value and name removed (structure.js), one block per frame that has fields: text for
 * the panel to put on the clipboard. Reads the page and changes nothing. */
async function structure(tabId) {
  const t = { tabId, allFrames: true };
  await chrome.scripting.executeScript({ target: t, files: ['structure.js'] });
  const got = await chrome.scripting.executeScript({ target: t, func: () => (globalThis.JWStructure ? globalThis.JWStructure.snapshot() : '') });
  const blocks = got.filter((r) => r.result).map((r) => `<!-- frame ${r.frameId} -->\n${r.result}`);
  if (!blocks.length) throw new Expected('No form fields found on this page to copy.');
  return { text: `<!-- jobwatch: what jobwatch sees. Values and names are removed. -->\n${blocks.join('\n')}` };
}

/** A certification's registered file (GET /ext/cert, by its id in the profile; jobwatch serves no other file). */
async function fetchCert(id) {
  const got = await api(`/ext/cert?${new URLSearchParams({ id: String(id || '') })}`, { raw: true });
  const named = /filename="?([^";]+)"?/i.exec(got.disposition || '');
  return { name: (named && named[1]) || `${id}.pdf`, type: got.type, b64: toBase64(got.bytes) };
}

/** Which scanned fields hold an answer now, in every frame: { "frame:field": true }, never a value. */
async function held(tabId) {
  const got = await chrome.scripting.executeScript({ target: { tabId, allFrames: true }, func: () => (globalThis.JWPage && globalThis.JWPage.held ? globalThis.JWPage.held() : {}) });
  const fields = {};
  for (const r of got) for (const [id, on] of Object.entries(r.result || {})) fields[`${r.frameId}:${id}`] = on;
  return { fields };
}

async function fetchResume(url, tabId, general) {
  const ctx = (await chrome.storage.session.get(ctxKey(tabId)))[ctxKey(tabId)] || {};
  const { company = '', title = '' } = ctx.info || {};
  const got = await api(`/ext/resume?${new URLSearchParams({ url, company, title, ...(general ? { general: '1' } : {}) })}`, { raw: true });
  const kept = ctx.resume || {};
  const named = /filename="?([^";]+)"?/i.exec(got.disposition || '');
  const name = (general ? kept.general : kept.name) || (named && named[1]) || 'resume.pdf';
  return { name, type: (!general && kept.type) || got.type, b64: toBase64(got.bytes) };
}

async function draft(tabId, question, words, others, facts) {
  const r = await api('/ext/draft', { method: 'POST', body: { ...(await where(tabId)), question, words: words || 150, others: others || [], ...(facts || {}) } });
  return { answer: r.answer, fact: r.fact || '', cites: r.cites || [], model: r.model, note: r.note || '', blocked: r.blocked || '', cues: r.cues || [], derived: r.derived === true, reason: r.reason || '' };
}

// --- the job on this page: ATS check and cover letter --------------------------------------------------

const JOB_OLD = (what) => `This jobwatch is too old for ${what}. Update jobwatch (pip install -U jobwatch), then try again.`;

/** A call an older jobwatch doesn't have answers "not found" (a job it doesn't track says so in its own words). */
const oldJobwatch = (e, what) => (e instanceof ApiError && e.message === 'not found' ? new Expected(JOB_OLD(what)) : e);

/**
 * "ATS check": jobwatch's keyword check of the resume kept for this page's job (the tailored one, else the default)
 * against the posting, with what a screener would miss. Local to jobwatch; nothing is read from the page but its
 * company and title, and nothing is changed anywhere.
 */
async function ats(tabId) {
  const settings = await pairedSettings();
  try {
    // a job checked the first time waits on a model for the posting's terms (seen live: past the 20 s every other call
    // gets, "jobwatch took too long to answer"); the answer is kept, so a check again is quick
    return await api('/ext/ats', { method: 'POST', body: await where(tabId), settings, timeout: ATS_TIMEOUT_MS });
  } catch (e) {
    throw oldJobwatch(e, 'ATS check');
  }
}

const NO_LETTER = "This form's own words rule out an AI-written cover letter: jobwatch drafts and puts in none. Write it yourself.";

/**
 * Where the form's cover letter box is, and (with `text`) puts the letter in it. Runs in every frame with the page's
 * own script. Only a textarea is filled, only an empty one unless `replace`, and nothing is pressed or sent. Answers
 * { found, file, filled, reason?, error? } for the first frame that has a box: `file` is a form that takes the letter only as
 * a file; `reason` 'has-text' is a box with something in it already.
 */
async function coverBox(tabId, text, replace) {
  let results;
  try {
    const t = { tabId, allFrames: true };
    await chrome.scripting.executeScript({ target: t, files: PAGE_SCRIPTS });
    results = await chrome.scripting.executeScript({ target: t, args: [text == null ? null : text, !!replace], func: async (letter, again) => {
      const fields = globalThis.JWPage ? globalThis.JWPage.gather() : [];
      const noAi = globalThis.JWPage ? globalThis.JWPage.aiNotice(fields) : false;
      const got = globalThis.JW.coverField(fields);
      const box = got && (got.field || got.fileField);
      // a page that says no AI, or a letter box with words of its own about AI, takes no letter from jobwatch
      if (noAi || (box && globalThis.JW.aiRule(box.question, box.help))) {
        return { found: !!(got && got.field), file: !!(got && got.file), filled: false, reason: 'no-ai', noAi,
          question: box ? box.question : '', help: box ? box.help || '' : '' };
      }
      if (!got || !got.field) return { found: false, file: !!(got && got.file), filled: false };
      const f = got.field;
      if (letter == null) return { found: true, file: false, filled: f.filled };
      if (f.filled && !again) return { found: true, file: false, filled: false, reason: 'has-text' };
      const [done] = await globalThis.JWPage.fill([{ id: f.id, kind: f.kind, value: letter }]);
      return { found: true, file: false, filled: !!done.ok, error: done.ok ? '' : done.error };
    } });
  } catch {
    return { found: false, file: false, filled: false, unreadable: true };
  }
  const got = results.map((r) => r.result).filter(Boolean);
  return got.find((r) => r.reason === 'no-ai') || got.find((r) => r.found) || { found: false, file: got.some((r) => r.file), filled: false };
}

/**
 * "Cover letter": jobwatch drafts one for this page's job with the model on its own computer and keeps it with the job
 * as its next version (the same draft the Cover letter step of Prepare makes). The answer says where it was written
 * and whether the form has a cover letter box to put it in (`box`). Nothing is put in the page until fillCover.
 * `mode` 'peek' or 'reuse' (the panel's Cover letter card, panel-cover.js): the job's own letter when it can be used,
 * never a draft with 'peek', else a draft (API.md).
 */
async function cover(tabId, tone, emphasis, mode) {
  const settings = await pairedSettings();
  const box = await coverBox(tabId, null, false);
  if (box.reason === 'no-ai') throw new Expected(NO_LETTER);
  const live = mode === 'peek' ? { peek: true } : mode === 'reuse' ? { reuse: true } : {};
  let r;
  try {
    r = await api('/ext/cover', { method: 'POST', body: { ...(await where(tabId)), tone: tone || '', emphasis: emphasis || '', ...live }, settings });
  } catch (e) {
    throw oldJobwatch(e, 'Cover letter');
  }
  return { ...r, box };
}

/**
 * Puts the (possibly edited) letter in the form's cover letter box. Never presses Submit or Next. `filled: false` comes
 * back with a `reason` (has-text: the box has something in it; none: no box on this page) or an `error` for the panel
 * to say, rather than an error.
 */
async function fillCover(tabId, text, replace) {
  const box = await coverBox(tabId, text, replace);
  if (box.filled && box.reason !== 'no-ai') return { filled: true };
  if (box.reason === 'no-ai') return { filled: false, reason: 'no-ai', error: NO_LETTER };
  if (box.unreadable) throw new Expected("This page can't be written to. Click the jobwatch icon on the application's tab, and try again.");
  if (!box.found) return { filled: false, reason: 'none', error: box.file ? 'This form takes the cover letter as a file: copy the letter and attach it yourself.' : 'No cover letter box on this page. Copy the letter instead.' };
  return { filled: false, reason: box.reason || 'failed', error: box.error || '' };
}

/**
 * For a form whose cover letter box takes a file: the (possibly edited) letter as a PDF made by jobwatch's resume-kit
 * (POST /ext/cover-pdf), attached to that box the way the resume is. Only an empty box; never presses Submit or Next.
 * Answers { attached, name } or { attached: false, reason, error }.
 */
async function fillCoverFile(tabId, text) {
  if ((await coverBox(tabId, null, false)).reason === 'no-ai') return { attached: false, reason: 'no-ai', error: NO_LETTER };
  let pdf;
  try {
    pdf = await api('/ext/cover-pdf', { method: 'POST', body: { ...(await where(tabId)), letter: text }, timeout: TAILOR_TIMEOUT_MS });
  } catch (e) {
    throw oldJobwatch(e, 'the cover letter file');
  }
  let results;
  try {
    const t = { tabId, allFrames: true };
    await chrome.scripting.executeScript({ target: t, files: PAGE_SCRIPTS });
    results = await chrome.scripting.executeScript({ target: t, args: [pdf], func: async (file) => {
      const got = globalThis.JWPage && globalThis.JW.coverField(globalThis.JWPage.gather());
      if (!got || !got.fileField) return null;
      if (got.fileField.filled) return { attached: false, reason: 'has-file' };
      const [done] = await globalThis.JWPage.fill([{ id: got.fileField.id, kind: 'file', resume: file }]);
      return { attached: !!done.ok, name: file.name, error: done.ok ? '' : done.error };
    } });
  } catch {
    throw new Expected("This page can't be written to. Click the jobwatch icon on the application's tab, and try again.");
  }
  return results.map((r) => r.result).find(Boolean) || { attached: false, reason: 'none', error: 'No cover letter file box on this page. Copy the letter instead.' };
}

// --- a LinkedIn conversation -------------------------------------------------------------------------

const REPLY_PAGE = 'Open a conversation on LinkedIn (Messaging, or a message bubble), then try again.';
const REPLY_OLD = 'This jobwatch is too old for Draft reply. Update jobwatch (pip install -U jobwatch), then try again.';

/** What reply.js read in every frame of the tab (LinkedIn has put the thread in a frame as well as in the top page). */
async function readFrames(tabId) {
  const t = { tabId, allFrames: true };
  await chrome.scripting.executeScript({ target: t, files: [...LOGIC_SCRIPTS, 'reply.js'] });
  const results = await chrome.scripting.executeScript({ target: t, func: () => (globalThis.JWReply ? globalThis.JWReply.read() : null) });
  return results.map((r) => r.result);
}

/**
 * "Draft reply": reads the one conversation that is open (reply.js, only now, because the person pressed the button),
 * sends its text to jobwatch on this computer, and returns the draft, jobwatch's warnings and "check this" notes, and
 * whether the model that wrote it was local (`local`: false means the thread went to a cloud model the person chose
 * in jobwatch's settings). Nothing is kept here and nothing is put in the page: fillReply does that, on a second press.
 */
async function draftReply(tabId, followup) {
  const settings = await pairedSettings();
  if (!JW.replyMode(await tabUrl(tabId))) throw new Expected(REPLY_PAGE);
  let reads;
  try {
    reads = await readFrames(tabId);
    // LinkedIn draws the thread a moment after the page: when nothing shows yet, look once more
    if (JW.pickRead(reads).none) {
      await new Promise((resolve) => setTimeout(resolve, 1500));
      reads = await readFrames(tabId);
    }
  } catch {
    throw new Expected("This page can't be read. Click the jobwatch icon on the LinkedIn tab, and try again.");
  }
  const got = JW.pickRead(reads);
  if (!got.ok) throw new Expected(got.error);
  let r;
  try {
    r = await api('/ext/reply', { method: 'POST', body: { thread: got.thread, sender: got.sender, last: got.last || '', followup: followup === true, company: '' }, settings });
  } catch (e) {
    if (e instanceof ApiError && /HTTP 404|not found/i.test(e.message)) throw new Expected(REPLY_OLD);
    throw e;
  }
  return { ...r, sender: got.sender, count: got.count, fingerprint: got.fingerprint };
}

/**
 * Puts the (possibly edited) draft in the open conversation's message box. Never presses Send. `filled: false` comes
 * back with a `reason` (has-text: the box has something in it; changed: another conversation is open now; gone; failed)
 * for the panel to say, rather than an error.
 */
async function fillReply(tabId, text, fingerprint, replace) {
  if (!JW.replyMode(await tabUrl(tabId))) throw new Expected(REPLY_PAGE);
  try {
    const t = { tabId, allFrames: true };
    await chrome.scripting.executeScript({ target: t, files: [...LOGIC_SCRIPTS, 'reply.js'] });
    const done = await chrome.scripting.executeScript({ target: t, args: [text, { fingerprint, replace: !!replace }],
      func: (reply, opts) => (globalThis.JWReply ? globalThis.JWReply.fill(reply, opts) : { filled: false, reason: 'gone', error: 'Reload this page, then try again.' }) });
    return JW.pickFill(done.map((r) => r.result));
  } catch {
    throw new Expected("This page can't be written to. Click the jobwatch icon on the LinkedIn tab, and try again.");
  }
}

// --- the job posting on screen ----------------------------------------------------------------------

const LINKEDIN_KEY = 'lastLinkedIn';
const LINKEDIN_MAX_MS = 30 * 60 * 1000; // a company page opened this soon after a LinkedIn job is probably that job's

const AWAITING_KEY = 'awaitingCompanyTab';
const AWAIT_MAX_MS = 2 * 60 * 1000; // how long after Apply is pressed a tab it opens is taken to be the company's
const EASY = "This job applies on LinkedIn (Easy Apply), so there's no company page to read. Use Add the posting on Today to paste it.";

/** What a tag cites, opened on the paired jobwatch's page. The address is built here, from its parts alone. */
async function openSource(cite) {
  const settings = await pairedSettings();
  const hash = JW.citeHash(cite);
  if (!hash) throw new Expected('There is nothing to open for this one.');
  await chrome.tabs.create({ url: `${settings.serverUrl}/${hash}` });
  return {};
}

async function pairedSettings() {
  const settings = await getSettings();
  if (!settings.token) throw new Expected('Pair the extension with jobwatch first: run "jobwatch", then paste its token into this extension\'s options.');
  return settings;
}

/**
 * On a LinkedIn job: presses LinkedIn's offsite Apply button, for the person who asked, so the company's site opens in
 * a new tab. Nothing is read from the LinkedIn page and nothing is sent from it: only its address is kept, for the job
 * id. The button is found by its label (JW.isOffsiteApply); Easy Apply is never pressed, nor anything that submits.
 * The tab it opens is followed by followOpened().
 */
async function openCompany(tabId) {
  await pairedSettings();
  const url = await tabUrl(tabId);
  const id = JW.linkedinJobId(url);
  if (!id) throw new Expected('Open a job on LinkedIn (its own page, or select one in the list), then try again.');
  await chrome.storage.session.set({ [AWAITING_KEY]: { opener: tabId, id, at: Date.now() },
    [LINKEDIN_KEY]: { id, at: Date.now() } });
  let pressed;
  try {
    await chrome.scripting.executeScript({ target: { tabId }, files: LOGIC_SCRIPTS });
    [pressed] = await chrome.scripting.executeScript({ target: { tabId }, func: () => {
      const JW = globalThis.JW;
      const found = [...document.querySelectorAll('a, button')].filter((el) => el.getClientRects().length)
        .map((el) => ({ el, label: el.getAttribute('aria-label') || '', text: (el.textContent || '').trim() }));
      const apply = found.find(JW.isOffsiteApply);
      if (apply) { apply.el.click(); return 'pressed'; }
      return found.some(JW.isEasyApply) ? 'easy' : 'none';
    } });
  } catch {
    await chrome.storage.session.remove(AWAITING_KEY);
    throw new Expected("This page can't be used. Click the jobwatch icon on the job's tab, and try again.");
  }
  if (pressed.result !== 'pressed') {
    await chrome.storage.session.remove(AWAITING_KEY);
    throw new Expected(pressed.result === 'easy' ? EASY : "Couldn't find LinkedIn's Apply button for the company's site on this page. Press it yourself, then use Save this posting to jobwatch on the company's page.");
  }
  return { stage: 'opened' };
}

// The tab Apply opened: remember it while it is the awaited one's child, and once it has loaded a page that isn't
// LinkedIn's (Apply goes through LinkedIn's redirect first), give jobwatch its address and the LinkedIn job id. jobwatch
// reads the posting itself when it is on a job site it supports; otherwise the person uses Save this posting there.
chrome.tabs.onCreated.addListener(async (tab) => {
  if (!tab.openerTabId) return;
  const w = (await chrome.storage.session.get(AWAITING_KEY))[AWAITING_KEY];
  if (w && w.opener === tab.openerTabId && !w.child && Date.now() - w.at < AWAIT_MAX_MS) {
    await chrome.storage.session.set({ [AWAITING_KEY]: { ...w, child: tab.id } });
  }
});

chrome.tabs.onUpdated.addListener(async (tabId, change, tab) => {
  if (change.status !== 'complete') return;
  const w = (await chrome.storage.session.get(AWAITING_KEY))[AWAITING_KEY];
  if (!w || w.child !== tabId || JW.postingMode(tab.url) !== 'site') return;
  await chrome.storage.session.remove(AWAITING_KEY);
  if (Date.now() - w.at > AWAIT_MAX_MS) return;
  try {
    const r = await api('/ext/posting', { method: 'POST', body: { linkedin: w.id, page_url: tab.url } });
    await toast(tabId, `${r.said}. See it in jobwatch's ${r.where} tab.`, true);
  } catch (e) {
    await toast(tabId, e.message, false);
  }
});

/**
 * On a company's page: sends jobwatch its address and the job text the page shows (the person pressed the button),
 * to fill in the job it has from an alert, or to add one. The LinkedIn job id goes along when the person pressed
 * Apply on LinkedIn a moment ago.
 */
async function posting(tabId) {
  const settings = await pairedSettings();
  const url = await tabUrl(tabId);
  const mode = JW.postingMode(url);
  if (mode === 'linkedin') return openCompany(tabId);
  if (mode !== 'site') throw new Expected("This page isn't a job posting. Open a job on LinkedIn, or the company's page for it, and try again.");
  let read;
  try {
    const t = { tabId };
    await chrome.scripting.executeScript({ target: t, files: PAGE_SCRIPTS });
    [read] = await chrome.scripting.executeScript({ target: t, func: () => (globalThis.JWPage && globalThis.JWPage.readPosting ? globalThis.JWPage.readPosting() : null) });
  } catch {
    throw new Expected("This page can't be read. Click the jobwatch icon on the job's tab, and try again.");
  }
  const page = read && read.result;
  if (!page) throw new Expected('Reload this page, then try again.');
  if (page.text.length < 200) throw new Expected("This page doesn't show a job posting's text. Open the posting itself and try again.");
  const body = { company: page.company, title: page.title, text: page.text, page_url: url };
  const last = (await chrome.storage.session.get(LINKEDIN_KEY))[LINKEDIN_KEY];
  if (last && Date.now() - last.at < LINKEDIN_MAX_MS) body.linkedin = last.id;
  const r = await api('/ext/posting', { method: 'POST', body, settings });
  return { stage: 'done', ...r, link: `${settings.serverUrl}/#${r.where}` };
}

/**
 * A LinkedIn or Indeed job page that jobwatch's own Read posting button opened: read-posting.js, running in that tab,
 * sends the job's description. Which job is taken from the tab's address here, not from the message, and the text goes
 * to the person's own jobwatch only (POST /ext/posting), which fills in the job it has from an alert.
 */
async function readPosting(msg, sender) {
  const settings = await pairedSettings();
  const url = sender.tab && sender.tab.url;
  const site = JWRead.siteOf(url);
  const id = site && JWRead.jobId(site, url);
  if (!id) throw new Expected("This isn't a LinkedIn or Indeed job page.");
  if (!(await openedByJobwatch(sender.tab, settings))) {
    throw new Expected("jobwatch didn't open this tab, so it reads nothing here. Press Read posting on jobwatch's page.");
  }
  const text = String(msg.text || '');
  if (text.length < 200) throw new Expected("This page doesn't show a job posting's text.");
  const body = { [site]: id, company: msg.company, title: msg.title, text, closed: !!msg.closed, closed_text: String(msg.closed_text || '').slice(0, 200), ...JWRead.cardFields(msg) };
  let r;
  try {
    r = await api('/ext/posting', { method: 'POST', body, settings, timeout: POSTING_TIMEOUT_MS, slow: POSTING_SLOW });
  } catch (e) {
    await readTabEnded(sender.tab.id, e.message);
    throw e;
  }
  await chrome.storage.session.set({ [readDoneKey(sender.tab.id)]: true });
  await readTabEnded(sender.tab.id, '', { ...r, closed: !!(r.closed || msg.closed) });
  return { ...r, link: `${settings.serverUrl}/#${r.where}` };
}

/**
 * Whether jobwatch asked for this tab to be read: this extension opened it for jobwatch's page (readInBackground), or
 * the person's own jobwatch page opened it (Read posting in front). The #jobwatch-read on a link from any other site
 * reads nothing, so another site can't have a posting of its choosing added to jobwatch and scored.
 */
async function openedByJobwatch(tab, settings) {
  if (!tab) return false;
  if ((await chrome.storage.session.get(readTabKey(tab.id)))[readTabKey(tab.id)]) return true;
  if (tab.openerTabId === undefined) return false;
  try {
    return JWRead.sameJobwatch((await chrome.tabs.get(tab.openerTabId)).url, settings.serverUrl);
  } catch {
    return false; // the tab that opened it is gone
  }
}

/**
 * read-posting.js asks for its own tab to be closed once its banner has been on screen. A page script can close only a
 * tab it opened itself with a short history (window.close), which LinkedIn's redirects defeat, so the tab is closed from
 * here. Only the asking tab, only while it is a LinkedIn or Indeed job page, and only after readPosting gave its
 * description to jobwatch: a tab that could not be read (a sign-in wall, a captcha) stays for the person.
 */
async function closeReadTab(sender) {
  const tab = sender.tab;
  const url = tab && tab.url;
  const site = JWRead.siteOf(url);
  if (!site || !JWRead.jobId(site, url)) throw new Expected("This isn't a LinkedIn or Indeed job page.");
  const key = readDoneKey(tab.id);
  if (!(await chrome.storage.session.get(key))[key]) throw new Expected("This posting was not read by jobwatch.");
  await chrome.storage.session.remove(key);
  await chrome.tabs.remove(tab.id);
  return {};
}

// --- Read posting from jobwatch's own page, in a tab behind the one the person is on -------------------------

const readTabKey = (tabId) => `readTab:${tabId}`;

/**
 * jobwatch's page (through page-bridge.js) asks for a LinkedIn or Indeed posting to be read. The tab opens behind the
 * one the person is on (never active, so their place on the page is kept), read-posting.js reads it as for any Read
 * posting, and the answer goes back to the page that asked (readTabEnded), which updates just that card. Only the
 * person's own jobwatch page may ask: the tab's address must be this computer's, on the port the extension is paired with.
 */
async function readInBackground(msg, sender) {
  const settings = await pairedSettings();
  if (!sender.tab || !JWRead.sameJobwatch(sender.origin || sender.url, settings.serverUrl)) {
    throw new Expected("Only your own jobwatch page can ask for a posting to be read.");
  }
  const url = JWRead.readUrl(String(msg.url || ''));
  if (!url) throw new Expected("That isn't a LinkedIn or Indeed job page.");
  const tab = await chrome.tabs.create({ url, active: false, windowId: sender.tab.windowId, openerTabId: sender.tab.id });
  await chrome.storage.session.set({ [readTabKey(tab.id)]: { from: sender.tab.id, key: String(msg.key || '') } });
  return { tabId: tab.id };
}

/**
 * jobwatch's page says the person pressed Apply on a job's card: the tab it opens is that job's (apply-bind.js). Only
 * the person's own jobwatch page may say so, as with Read posting.
 */
async function applyPressed(msg, sender) {
  const settings = await pairedSettings();
  if (!sender.tab || !JWRead.sameJobwatch(sender.origin || sender.url, settings.serverUrl)) return {};
  await applyBind.applyPressed(String(msg.key || ''), sender.tab.id, sender.tab.windowId);
  return {};
}

/** The posting tab's own script could not read the page (a sign-in wall, a captcha): the tab stays for the person to deal with. */
async function readFailed(msg, sender) {
  if (sender.tab) await readTabEnded(sender.tab.id, String(msg.error || "The page couldn't be read"), null, true);
  return {};
}

/** Tell the page that asked for a background read how it went, once; `result` when it worked, else `error`. */
async function readTabEnded(tabId, error, result = null, keepTab = false) {
  const stored = (await chrome.storage.session.get(readTabKey(tabId)))[readTabKey(tabId)];
  if (!stored) return;
  await chrome.storage.session.remove(readTabKey(tabId));
  const answer = result ? { ...result, key: stored.key, ok: true } : { key: stored.key, ok: false, error: keepTab ? `${error} The tab is open behind this one.` : error };
  chrome.tabs.sendMessage(stored.from, { type: 'readPostingDone', result: answer }).catch(() => {});
}

// --- a job site's list of jobs ----------------------------------------------------------------------

const LIST_PAGES_KEY = 'listPages'; // chrome.storage.local: how many pages "Read the jobs on this list" reads (the panel sets it)
const LIST_IMPORT_TIMEOUT_MS = 10 * 60 * 1000; // an older jobwatch answers only once the whole list is in: minutes for a long one
const LIST_RUN_KEY = 'listRun:'; // chrome.storage.session, then the run's id: a list jobwatch is taking in, until the panel has shown how it ended
const LIST_IMPORT_SLOW = "It may still be working: open jobwatch's Today to see what it added, then read the list again (jobs it already has are skipped).";
const PAGE_LOAD_MS = 30 * 1000;
const listImports = new Map(); // tabId -> source: the lists being read from their pages, one per tab, any number of tabs at once
const HIDDEN_CHECK_MS = 2000;

function listProgress(tabId, text) {
  chrome.runtime.sendMessage({ type: 'listProgress', tabId, text }).catch(() => {});
}

/** Wait for a tab to finish loading the page it was sent to. */
function loaded(tabId) {
  return new Promise((resolve) => {
    const done = (ok) => {
      chrome.tabs.onUpdated.removeListener(on);
      clearTimeout(timer);
      resolve(ok);
    };
    const on = (id, change) => { if (id === tabId && change.status === 'complete') done(true); };
    const timer = setTimeout(() => done(false), PAGE_LOAD_MS);
    chrome.tabs.onUpdated.addListener(on);
  });
}

/**
 * "Read the jobs on this list": reads the jobs on the LinkedIn, Indeed, Ladders or MyGreenhouse list in this tab (job-lists.js), page after
 * page up to the pages setting, and sends them to jobwatch, which counts the ones it had and tracks the rest. Only the
 * cards' title, company, place, pay and age go, with each job's id on the site (and, on Ladders, the job's page there,
 * which jobwatch keeps only as a reference); the person pressed the button. LinkedIn swaps its pages in place; Indeed
 * and Ladders load each one, and the next is read once it has loaded (if Chrome stops the reading there, what was
 * read so far is sent). Ladders has no content script: the tab is reached with activeTab (the grant of the icon click
 * that opened this panel, which a same-site page load keeps), like any other site's form.
 */
async function importList(tabId) {
  const settings = await pairedSettings();
  const maxPages = await listPages();
  const source = JW.listMode(await tabUrl(tabId));
  if (!source) throw new Expected('Open a job list on LinkedIn (Jobs, a search), Indeed (Jobs for you, a search), Ladders (Recommended Jobs, a search) or MyGreenhouse (Recommended jobs, a search, Applications), then try again.');
  const asked = await status(); // an older jobwatch is told before the pages are read, not after
  if (asked.reachable && !JW.listSupported(source, asked.features)) throw new Expected(JOB_OLD(`${JW.LIST_SITES[source]} lists`));
  if (listImports.has(tabId)) throw new Expected(JW.IMPORT_RUNNING);
  const going = await goingRun((run) => run.tabId === tabId);
  if (going) return going; // pressed again while jobwatch is still taking this tab's list in: that one is followed
  listImports.set(tabId, source);
  try {
    return await readAndImport(tabId, source, settings, maxPages);
  } finally {
    listImports.delete(tabId);
    chrome.runtime.sendMessage({ type: 'listRead', tabId }).catch(() => {}); // a panel reopened mid-read looks again
  }
}

/**
 * Chrome stops rendering a tab that isn't visible and slows its timers, so a list's lazy-loaded cards stall there.
 * While `task` runs, say so in the tab's progress line whenever the tab is hidden (and when it is back); the reading
 * itself just carries on once Chrome renders the tab again.
 */
async function whileVisible(tabId, task) {
  let hidden = false;
  const timer = setInterval(async () => {
    try {
      const [r] = await chrome.scripting.executeScript({ target: { tabId }, func: () => document.visibilityState });
      const now = r.result === 'hidden';
      if (now !== hidden) listProgress(tabId, now ? JW.IMPORT_HIDDEN : 'Reading again.');
      hidden = now;
    } catch { /* the tab is gone or moving: the reading says so itself */ }
  }, HIDDEN_CHECK_MS);
  try {
    return await task();
  } finally {
    clearInterval(timer);
  }
}

async function readAndImport(tabId, source, settings, maxPages) {
  const started = Date.now();
  const byId = new Map();
  const run = async (func) => {
    await chrome.scripting.executeScript({ target: { tabId }, files: ['job-lists.js'] });
    const [r] = await whileVisible(tabId, () => chrome.scripting.executeScript({ target: { tabId }, func, args: [source] }));
    return r.result;
  };
  let stopped = '';
  let read = 0; // pages read: the result says "read N of M pages"
  let ended = ''; // why the reading finished, for the progress card: 'end' of the list, or the pages 'limit'
  let before = ''; // the page last moved on from: where the tab goes back to when the next one shows no jobs
  const leaveEmptyPage = async () => {
    try {
      if (before && !(await run((src) => globalThis.JWList.readList(document, { source: src }).length))) await chrome.tabs.update(tabId, { url: before });
    } catch { /* the tab is gone or can't be read: it stays as it is */ }
  };
  for (let page = 1; page <= maxPages; page += 1) {
    let records;
    try {
      records = await run((src) => globalThis.JWList.readPage({ source: src }));
    } catch {
      if (page === 1) throw new Expected("This page can't be read. Click the jobwatch icon on the list's tab, and try again.");
      stopped = `Chrome stopped the reading on page ${page}: click the jobwatch icon there and import again to read on.`;
      break;
    }
    if (page > 1 && !(records || []).length) { // a page past the last one
      ended = 'end';
      await leaveEmptyPage();
      break;
    }
    for (const r of records || []) if (!byId.has(r.id)) byId.set(r.id, r);
    read = page;
    listProgress(tabId, `Read page ${page} of ${maxPages}: ${byId.size} job${byId.size === 1 ? '' : 's'} so far.`);
    if (page === maxPages) {
      ended = 'limit';
      break;
    }
    let moved;
    try {
      before = await tabUrl(tabId);
      moved = await run((src) => globalThis.JWList.next({ source: src }));
    } catch {
      break;
    }
    if (typeof moved === 'string') {
      const waiting = loaded(tabId);
      await chrome.tabs.update(tabId, { url: moved });
      if (!(await waiting)) {
        stopped = `Page ${page + 1} didn't load: what was read so far is imported.`;
        break;
      }
    } else if (moved !== true) {
      ended = 'end';
      await leaveEmptyPage(); // Next was pressed and brought no jobs: LinkedIn's "No results found"
      break;
    }
  }
  if (!byId.size) throw new Expected('No jobs found on this page. Open the list itself (not one job), and try again.');
  const applications = [...byId.values()].every((r) => r.kind === 'application');
  listProgress(tabId, applications ? `Comparing the ${byId.size} applications with jobwatch.`
    : `Looking for the ${byId.size} jobs on their companies' own boards. This can take a few minutes.`);
  return sendList([...byId.values()], settings, { tabId, source, started, stopped, ended, pages: read, asked: maxPages, passive: null });
}

// jobwatch looks for each new job on its company's board, which for a long list is many minutes: it answers at once
// with a run, and the panel asks how far that is until it ends. The run is kept in session storage, so a panel opened
// again (or a worker Chrome restarted) follows it rather than starting another.

/** Send the records. Resolves with the run to follow, or, from a jobwatch too old to have runs, with the result. */
async function sendList(records, settings, about) {
  const r = await api('/ext/import-list', { method: 'POST', body: { records, background: true }, settings, timeout: LIST_IMPORT_TIMEOUT_MS, slow: LIST_IMPORT_SLOW });
  if (!r.state) {
    if (about.passive) await forgetSeen(about.passive);
    return { ...r, stopped: about.stopped, pages: about.pages, asked: about.asked, link: `${settings.serverUrl}/#today` };
  }
  await chrome.storage.session.set({ [LIST_RUN_KEY + r.run]: { ...about, run: r.run } });
  return { ...about, run: r.run, state: r.state };
}

async function listRuns() {
  return Object.entries(await chrome.storage.session.get(null)).filter(([k]) => k.startsWith(LIST_RUN_KEY)).map(([, v]) => v);
}

/** The run `mine` picks, if jobwatch is still on it: { run, state, started }, else null (one that ended is let go). */
async function goingRun(mine) {
  const kept = (await listRuns()).find(mine);
  if (!kept) return null;
  if ((await importStatus(kept.run)).state === 'running') return { ...kept, state: 'running' };
  await importClose(kept.run);
  return null;
}

/** How far a run is, as jobwatch says: its result (once done) with what the panel shows beside it. */
async function importStatus(run) {
  const settings = await pairedSettings();
  const kept = (await chrome.storage.session.get(LIST_RUN_KEY + run))[LIST_RUN_KEY + run] || {};
  const r = await api(`/ext/import-status?run=${encodeURIComponent(run)}`, { settings });
  if (r.state !== 'done') return r;
  if (kept.passive) await forgetSeen(kept.passive);
  return { ...r, result: { ...r.result, stopped: kept.stopped || '', pages: kept.pages, asked: kept.asked, link: `${settings.serverUrl}/#today` } };
}

/** The panel has shown how a run ended. */
async function importClose(run) {
  await chrome.storage.session.remove(LIST_RUN_KEY + run);
  return {};
}

/**
 * The "Add N as applied" button after a MyGreenhouse Applications page was read: sends back the applications jobwatch
 * said it was missing (its own rows, with the day it worked out and whether that is approximate) for it to track as
 * applied. Pressed by the person; jobwatch skips any tracked since.
 */
async function addApplications(rows) {
  const list = (Array.isArray(rows) ? rows : []).slice(0, 200);
  if (!list.length) throw new Expected('No applications to add.');
  return api('/ext/add-applications', { method: 'POST', body: { applications: list } });
}

/** The pages to read, as the person set them in the panel: a whole number from 1 to JW.LIST_PAGES_MAX, else the default. */
async function listPages() {
  return JW.clampListPages((await chrome.storage.local.get(LIST_PAGES_KEY))[LIST_PAGES_KEY]);
}

// --- passive mode: cards seen while browsing (passive.js), kept here until Import ----------------------------

let passiveQueue = Promise.resolve(); // tabs report at once: one write at a time, or two would overwrite each other

function passiveSeen(records) {
  const work = passiveQueue.then(async () => {
    const { store, added } = JWPassive.merge((await chrome.storage.local.get(JWPassive.KEY))[JWPassive.KEY], records, Date.now());
    if (added) await chrome.storage.local.set({ [JWPassive.KEY]: store });
  });
  passiveQueue = work.catch(() => {});
  return work;
}

/** "Read the N jobs seen while browsing": sends the kept cards through the same call as Read the jobs on this list, then
 * forgets exactly the ones sent, once jobwatch has taken them in (cards seen meanwhile stay). Kept if it can't. */
async function importPassive() {
  const settings = await pairedSettings();
  const going = await goingRun((run) => run.passive);
  if (going) return going;
  const kept = (await chrome.storage.local.get(JWPassive.KEY))[JWPassive.KEY] || {};
  const sent = JWPassive.records(kept);
  if (!sent.length) throw new Expected('No jobs seen while browsing yet.');
  return sendList(sent, settings, { tabId: null, source: '', started: Date.now(), stopped: '', passive: sent.map(JWPassive.keyOf) });
}

function forgetSeen(keys) {
  const work = passiveQueue.then(async () => {
    const now = (await chrome.storage.local.get(JWPassive.KEY))[JWPassive.KEY] || {};
    for (const key of keys) delete now[key];
    await chrome.storage.local.set({ [JWPassive.KEY]: now });
  });
  passiveQueue = work.catch(() => {});
  return work;
}

// --- recording the application ---------------------------------------------------------------------

/**
 * What the form held as it went (page.js `sending`), at Submit or, for a form filled in steps, at Next: merged with
 * the earlier steps of the same form. Only a pressed Submit (`submitted`) can later be recorded as an application.
 */
async function captured(tabId, msg, sender) {
  if (!(await getSettings()).token) return;
  const url = (sender.tab && sender.tab.url) || sender.url || '';
  const key = pendingKey(tabId);
  await formRead(tabId, url, !!msg.applicant);
  const now = { url, info: msg.info || {} };
  const had = (await chrome.storage.session.get(key))[key];
  const fresh = had && Date.now() - had.at < PENDING_MAX_MS;
  const earlier = fresh && JW.sameForm(had, now) ? had : {};
  // a "Continue" on the page a Submit led to is not a step of another form: what was sent stays as it was
  if (msg.step && fresh && had.submitted && !JW.sameForm(had, now)) return;
  const pending = {
    ...now, ...JW.mergeSent(earlier, msg), submitted: !!earlier.submitted || !msg.step, at: Date.now(),
    before: msg.step ? earlier.before : msg.before, // the thank-you phrases the page already had at Submit
    pressedAt: msg.step ? earlier.pressedAt : Date.now(), // the panel asks "Did you submit?" some seconds after
  };
  try {
    await chrome.storage.session.set({ [key]: pending });
  } catch { // too big for the extension's storage: the files are named, not copied
    pending.files = pending.files.map((f) => ({ ...f, b64: '' }));
    await chrome.storage.session.set({ [key]: pending });
  }
  await keepAnswers(tabId, pending, msg.step);
}

/**
 * The snapshot taken when the person pressed Submit goes to jobwatch straight away, from here, so a page that
 * navigates away loses nothing. It only keeps the answers in the job's package: it never marks the job applied
 * (that waits for the page to look like a confirmation, see record). Pressing Submit again updates the same package.
 */
async function keepAnswers(tabId, pending, quiet) {
  if (!pending.pairs.length) return;
  try {
    const r = await api('/ext/answers', { method: 'POST', body: { url: pending.url, answers: pending.pairs } });
    if (r.saved && !quiet) await toast(tabId, 'Answers saved to your jobwatch application.', true);
  } catch {
    /* an older jobwatch without /ext/answers, or none running: the confirmation path still records them */
  }
}

async function toast(tabId, text, ok, recorded) {
  try {
    await chrome.action.setBadgeText({ tabId, text: ok ? '✓' : '!' });
    await chrome.action.setBadgeBackgroundColor({ tabId, color: ok ? '#0c9468' : '#d83450' });
    await chrome.runtime.sendMessage({ type: 'toast', tabId, text, ok, recorded });
  } catch {
    /* the side panel is closed; the badge still shows */
  }
}

/**
 * An application form was read (analyze) or sent (captured) on the tab, at `url`: kept as { host, at }, so a thank-you
 * page after the form's last step (a review page, with no name or resume box) still counts as an application. Any
 * later step on the same site keeps it fresh; another site's form, or no form, leaves it as it was.
 */
async function formRead(tabId, url, applicant) {
  const key = formKey(tabId);
  const had = (await chrome.storage.session.get(key))[key];
  const host = JW.hostOf(url);
  if (applicant || (had && had.host === host)) await chrome.storage.session.set({ [key]: { host, at: Date.now() } });
}

const recording = new Set();

/** Record the tab's pending application. `auto`: the page looked like a confirmation, so only where an application
 * form was read (formRead); elsewhere the pending one is held for the panel's "Did you submit?" card to ask. */
async function record(tabId, auto) {
  if (recording.has(tabId)) return;
  recording.add(tabId);
  try {
    await recordNow(tabId, auto);
  } finally {
    recording.delete(tabId);
  }
}

async function recordNow(tabId, auto) {
  const stored = await chrome.storage.session.get([pendingKey(tabId), ctxKey(tabId), formKey(tabId)]);
  const pending = stored[pendingKey(tabId)];
  if (!pending || !pending.submitted || Date.now() - pending.at > PENDING_MAX_MS) return;
  if (auto && !JW.formSeen(stored[formKey(tabId)], pending.url, Date.now())) {
    if (!pending.held) await chrome.storage.session.set({ [pendingKey(tabId)]: { ...pending, held: true } });
    return;
  }
  await chrome.storage.session.remove([pendingKey(tabId), formKey(tabId)]);
  chrome.runtime.sendMessage({ type: 'sent', tabId }).catch(() => {}); // no panel open
  const job = (stored[ctxKey(tabId)] || {}).job || {};
  const body = { url: pending.url, answers: pending.pairs, files: pending.files || [] };
  const company = pending.info.company || job.company;
  const title = pending.info.title || job.title;
  if (company) body.company = company;
  if (title) body.title = title;
  const resume = body.files.find((f) => f.kind === 'resume');
  if (resume) body.resume = resume.name;
  if (pending.cover) body.cover_text = pending.cover;
  try {
    const r = await api('/ext/submitted', { method: 'POST', body, timeout: SUBMITTED_TIMEOUT_MS });
    const lines = JW.recordedLines(r, pending.missing);
    if (r.added) lines[0] = 'Recorded in jobwatch (added as a new job).';
    await chrome.storage.session.set({ [recordedKey(tabId)]: lines }); // for a panel opened only now
    await noteLearned(tabId, r.key); // its "Learned from you" list, now that it was sent
    await toast(tabId, lines[0], true, lines);
  } catch (e) {
    await toast(tabId, `Couldn't record this in jobwatch: ${e.message}`, false);
  }
}

// A page that navigated after the person pressed Submit (Lever's thank-you page, say).
chrome.tabs.onUpdated.addListener(async (tabId, change) => {
  if (change.status !== 'complete') return;
  const pending = (await chrome.storage.session.get(pendingKey(tabId)))[pendingKey(tabId)];
  if (!pending) return;
  let seen = false;
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId, allFrames: true },
      func: () => {
        const errors = [...document.querySelectorAll('[aria-invalid="true"], [role="alert"], [class*="error" i]')]
          .some((n) => n.getClientRects().length && (n.getAttribute('aria-invalid') === 'true' || n.textContent.trim()));
        return { text: document.body ? document.body.innerText : '', errors };
      },
    });
    // at the form's own address only a phrase it didn't have at Submit counts
    const url = (await chrome.tabs.get(tabId).catch(() => ({}))).url || '';
    const moved = url.split(/[?#]/)[0] !== pending.url.split(/[?#]/)[0];
    seen = results.some((r) => r.result && !r.result.errors
      && (moved ? JW.looksSubmitted(r.result.text) : JW.newConfirmation(pending.before, r.result.text)));
  } catch {
    const tab = await chrome.tabs.get(tabId).catch(() => null);
    seen = !!tab && JW.looksSubmitted(`${tab.title || ''} ${(tab.url || '').replace(/[/_-]+/g, ' ')}`);
  }
  if (seen) await record(tabId, true);
});
