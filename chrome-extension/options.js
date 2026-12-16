/** Options page: the pairing with jobwatch (server address and token), and the page's look. */
import { getSettings } from './lib.js';

const result = document.getElementById('result');
const root = document.documentElement;

/** The line beside the buttons; `paired`: Pip cheers under it, or looks worried (nothing while checking). */
function say(text, ok, paired) {
  result.textContent = text;
  result.className = ok ? 'ok' : 'bad';
  const hello = document.getElementById('hello');
  if (paired === undefined) hello.replaceChildren();
  else hello.replaceChildren(globalThis.JWPip.mascot(paired ? 'celebrating' : 'worried', 120));
}

// Theme (System first) and Width, remembered in the browser

function look(name, fallback) {
  try {
    return localStorage.getItem(name) || fallback;
  } catch {
    return fallback;
  }
}

// The theme is kept in chrome.storage.local so the side panel follows it (look.js applies it to both pages)
const theme = document.getElementById('theme');
chrome.storage.local.get('theme').then(({ theme: kept }) => {
  theme.value = globalThis.JW.themeChoice(kept === undefined ? look('theme', 'system') : kept);
}, () => {});
theme.addEventListener('change', () => chrome.storage.local.set({ theme: globalThis.JW.themeChoice(theme.value) }));

// Wait for my click: pay waits unless turned off, self-identification only when turned on (the side panel reads it)
const holdPay = document.getElementById('hold-pay');
const holdSelfId = document.getElementById('hold-self-id');
chrome.storage.local.get('hold').then(({ hold }) => {
  const kept = globalThis.JW.holdChoice(hold);
  holdPay.checked = kept.pay;
  holdSelfId.checked = kept.selfId;
}, () => {});
for (const box of [holdPay, holdSelfId]) {
  box.addEventListener('change', () => chrome.storage.local.set({ hold: { pay: holdPay.checked, selfId: holdSelfId.checked } }));
}

// Pages to read from a job list (the side panel's list card has the same box)
const listPages = globalThis.JWListPages.field('list-pages');
const listPagesLabel = Object.assign(document.createElement('label'), { className: 'inline', htmlFor: 'list-pages', textContent: `Pages to read (1 to ${globalThis.JW.LIST_PAGES_MAX}) ` });
listPages.input.style.width = '72px';
document.getElementById('list-pages-box').append(listPagesLabel, listPages.input, listPages.note);
listPages.load().catch(() => {});

// Text size, for the side panel, this page (look.js) and the tags on a form (page.js)
const textSize = document.getElementById('text-size');
chrome.storage.local.get('textSize').then(({ textSize: kept }) => {
  textSize.value = kept in globalThis.JW.TEXT_SIZES ? kept : 'default';
}, () => {});
textSize.addEventListener('change', () => chrome.storage.local.set({ textSize: textSize.value }));

// Drafting written answers by itself: off until ticked here (the side panel reads it)
const autoDraft = document.getElementById('auto-draft');
chrome.storage.local.get('autoDraft').then((s) => { autoDraft.checked = s.autoDraft === true; }, () => {});
autoDraft.addEventListener('change', () => chrome.storage.local.set({ autoDraft: autoDraft.checked }));

// Remembering what is typed by hand (learn.js): on until unticked here (the service worker reads it)
const learnTyped = document.getElementById('learn-typed');
chrome.storage.local.get('learnTyped').then((s) => { learnTyped.checked = s.learnTyped !== false; }, () => {});
learnTyped.addEventListener('change', () => chrome.storage.local.set({ learnTyped: learnTyped.checked }));

// Add Another for work history entries after Fill: on unless turned off here (background.js growEntries reads it)
const addEntries = document.getElementById('add-entries');
chrome.storage.local.get('addEntries').then((s) => { addEntries.checked = s.addEntries !== false; }, () => {});
addEntries.addEventListener('change', () => chrome.storage.local.set({ addEntries: addEntries.checked }));

{
  const select = document.getElementById('width');
  const apply = (v) => (v === 'standard' ? root.removeAttribute('data-width') : root.setAttribute('data-width', v));
  select.value = look('width', 'standard');
  apply(select.value);
  select.addEventListener('change', () => {
    apply(select.value);
    try {
      localStorage.setItem('width', select.value);
    } catch {
      /* private window: the choice just isn't remembered */
    }
  });
}

const server = document.getElementById('serverUrl');
const token = document.getElementById('token');

async function save() {
  await chrome.storage.local.set({ settings: { serverUrl: server.value.trim(), token: token.value.trim() } });
  return getSettings();
}

document.getElementById('form').addEventListener('submit', async (e) => {
  e.preventDefault();
  say('Checking...', true);
  const settings = await save();
  const r = await chrome.runtime.sendMessage({ type: 'test', settings });
  say(r.ok ? `Saved. Connected to jobwatch ${r.version}.` : `Saved, but ${r.error}`, r.ok, r.ok);
});

document.getElementById('test').addEventListener('click', async () => {
  say('Checking...', true);
  const settings = await save();
  const r = await chrome.runtime.sendMessage({ type: 'test', settings });
  say(r.ok ? `Connected to jobwatch ${r.version}.` : r.error, r.ok, r.ok);
});

getSettings().then((s) => {
  server.value = s.serverUrl;
  token.value = s.token;
});

// The kill switch for reading postings by itself: off here wins over jobwatch's own setting (auto-reader.js keeps it)
{
  const allow = document.getElementById('auto-allow');
  const state = document.getElementById('auto-state');
  const show = (r) => {
    if (!r || r.ok === false || !r.paired) {
      allow.disabled = true;
      state.textContent = 'Pair with jobwatch first.';
      return;
    }
    allow.disabled = false;
    allow.checked = r.state !== 'off';
    state.textContent = globalThis.JWAuto.statusLine(r, Date.now());
  };
  chrome.runtime.sendMessage({ type: 'autoReadStatus' }).then(show, () => show(null));
  allow.addEventListener('change', async () => {
    show(await chrome.runtime.sendMessage({ type: 'autoReadCommand', command: allow.checked ? 'on' : 'off' }).catch(() => null));
  });
}
