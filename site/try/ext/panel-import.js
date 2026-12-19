/* Copied from chrome-extension/panel-import.js by scripts/try_demo.py build: don't edit here. */
/** The side panel's Draft reply, Save posting, Read profile and job list imports. Loaded before sidepanel.js (sidepanel.html), sharing its top-level names. */
'use strict';

  async function draftReply(followup) {
    if (busy) return;
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    if (!tabId) return failed('No tab to read. Open a conversation on LinkedIn and try again.');
    busy = true;
    replyState = null;
    const readId = tabId;
    showWorking('Reading the open conversation and drafting a reply...',
      h('div', { class: 'msg small', textContent: 'A local model can take a minute.' }));
    const r = await send({ type: 'draftReply', tabId: readId, followup: followup === true });
    busy = false;
    if (readId !== tabId) return;
    if (!r.ok) return failed(r.error);
    replied(r);
  }

  async function savePosting() {
    if (busy) return;
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    if (!tabId) return failed('No tab to read. Open a job posting and try again.');
    busy = true;
    const readId = tabId;
    showWorking('Reading the posting...');
    const r = await send({ type: 'posting', tabId: readId });
    busy = false;
    if (readId !== tabId) return;
    if (!r.ok) return failed(r.error);
    if (r.stage === 'opened') return opened();
    posted(r);
  }

  /** Read this profile: the interviewer's profile in this tab goes to jobwatch (profile-keep.js), which says what it kept. */
  async function readProfile() {
    if (busy) return;
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    if (!tabId) return failed('No tab to read. Open their LinkedIn profile and try again.');
    busy = true;
    const readId = tabId;
    showWorking('Reading the profile...');
    const r = await send({ type: 'readProfile', tabId: readId });
    busy = false;
    if (readId !== tabId) return;
    if (!r.ok) return failed(r.error);
    $('where').textContent = r.name || 'Interviewer';
    view(globalThis.JWProfilePanel.result(r, h));
  }

  const SITE = JW.LIST_SITES;
  const pct = (x) => (x == null ? '-' : `${Math.round(x * 100)}%`);

  /** What Read the jobs on this list did: per site, how many jobwatch had (its coverage), what it added, what it couldn't place. */
  function imported(r) {
    $('where').textContent = 'Job list imported';
    const sites = Object.entries(r.by_source || {}).map(([src, c]) => h('div', { class: 'row' },
      h('div', { class: 'q', textContent: `${SITE[src] || src}: ${c.seen} jobs` }),
      // coverage leaves out what an import added: said in words, or it reads as wrong beside "already tracked" below
      h('span', { class: 'badge details', textContent: `jobwatch found ${pct(c.coverage)} itself`,
        title: `${c.tracked} of ${c.seen} were in jobwatch from its own sources, not from a list import` }),
      c.note ? h('div', { class: 'meta', textContent: c.note }) : null,
      h('div', { class: 'meta', textContent: `${c.tracked + c.earlier} already tracked${c.earlier ? ` (${c.earlier} by an earlier import)` : ''}, ${c.added} added from the company's board, ${c.unplaced} couldn't place${c.repost ? `, ${c.repost} reposted by a job site` : ''}.` })));
    const reposts = (r.reposts || []).map((j, i) => h('div', { class: 'row', style: `animation-delay:${Math.min(i, 12) * 25}ms` },
      h('div', { class: 'q', textContent: `${j.company}: ${j.title}` }),
      h('div', { class: 'meta', textContent: j.location })));
    const unplaced = (r.unplaced || []).map((j, i) => h('div', { class: 'row', style: `animation-delay:${Math.min(i, 12) * 25}ms` },
      h('div', { class: 'q', textContent: `${j.company}: ${j.title}` }),
      h('div', { class: 'meta', textContent: [j.location, j.why].filter(Boolean).join(' · ') })));
    const boards = (r.unwatched || []).map((b) => h('div', { class: 'row' },
      h('div', { class: 'q', textContent: `${b.company}: ${b.jobs} job${b.jobs === 1 ? '' : 's'}` }),
      h('div', { class: 'meta', textContent: `Board ${b.entry} isn't on your watchlist.` })));
    const added = (r.added || []).length;
    const pagesText = JW.listPagesLine(r.pages, r.asked); // "Read 4 of 30 pages", with the way to change how many
    const pagesLine = pagesText ? h('div', { class: 'meta', id: 'list-pages-read' }, `${pagesText}. `,
      h('a', { href: '#', textContent: 'Change how many pages', onclick: (e) => { e.preventDefault(); chrome.runtime.openOptionsPage(); } })) : null;
    view(h('div', { class: 'scroll' },
      r.stopped ? h('div', { class: 'note', textContent: r.stopped }) : pipNote(added ? 'celebrating' : 'relaxed',
        added ? `${added} new job${added === 1 ? '' : 's'} in jobwatch!` : 'All read. Here is how it compares with jobwatch.'),
      pagesLine,
      h('div', { class: 'rows' }, sites),
      unplaced.length ? h('div', { class: 'note', textContent: "Couldn't place these on their company's board. They're tracked from the list; watch the company's board in jobwatch and they're filled in." }) : null,
      unplaced.length ? h('div', { class: 'rows' }, unplaced) : null,
      reposts.length ? h('div', { class: 'note', textContent: "Reposts by job sites, not the employer. They're tracked from the list; find the employer's own posting before applying." }) : null,
      reposts.length ? h('div', { class: 'rows' }, reposts) : null,
      boards.length ? h('div', { class: 'note', textContent: "These companies' boards aren't on your watchlist. They're offered under suggested boards in jobwatch, where one step adds each." }) : null,
      boards.length ? h('div', { class: 'rows' }, boards) : null,
      r.applications ? applications(r.applications) : null),
    h('footer', {}, h('span', { class: 'count', textContent: r.applications && !(r.added || []).length ? `${r.applications.counts.seen} applications` : `${(r.added || []).length} added` }),
      h('a', { class: 'go linkbtn', href: r.link, target: '_blank', rel: 'noopener', textContent: 'See them in jobwatch' })));
  }

  /** MyGreenhouse's Applications page against jobwatch: the counts, the applications jobwatch is missing (with a button to
   * add them as applied, on the day worked out from the page's "Last week"; approximate ones say so) and the ones it has
   * under another status. */
  function applications(a) {
    const c = a.counts;
    const when = (x) => `applied ${x.applied}${x.approximate && x.applied_on ? `, about ${x.applied_on}` : ''}`;
    const rows = (list, tail) => list.map((x, i) => h('div', { class: 'row', style: `animation-delay:${Math.min(i, 12) * 25}ms` },
      h('div', { class: 'q', textContent: `${x.company}: ${x.title}` }),
      h('div', { class: 'meta', textContent: tail(x) })));
    const addable = (a.missing || []).filter((x) => x.applied_on);
    const done = h('span', { class: 'meta', id: 'apps-done' });
    const add = h('button', { id: 'apps-add', class: 'go', textContent: `Add ${addable.length} as applied`, disabled: !addable.length,
      title: 'Tracks each as applied on the day worked out from the page (approximate, and said so in its note). No reminders are made.' });
    add.addEventListener('click', async () => {
      const finish = busyButton(add, 'Adding...');
      const r = await send({ type: 'addApplications', applications: addable });
      finish(`Add ${addable.length} as applied`, !r.ok);
      if (!r.ok) return toast(r.error, false);
      add.hidden = true;
      done.textContent = `${r.added.length} added as applied${r.skipped.length ? `, ${r.skipped.length} skipped (already tracked or no day)` : ''}.`;
    });
    return h('div', { id: 'applications' },
      h('div', { class: 'rows' }, h('div', { class: 'row' },
        h('div', { class: 'q', textContent: `MyGreenhouse applications: ${c.seen}` }),
        h('div', { class: 'meta', textContent: `${c.same + c.repeated} same in jobwatch, ${c.other} with another status, ${c.missing + c.added} missing${c.added ? ` (${c.added} added)` : ''}.` }))),
      (a.missing || []).length ? h('div', { class: 'note', textContent: 'jobwatch is missing these:' }) : null,
      (a.missing || []).length ? h('div', { class: 'rows' }, rows(a.missing, (x) => `${when(x)}${x.why ? ` · ${x.why}` : ''}`)) : null,
      (a.missing || []).length ? h('div', { class: 'row' }, add, done) : null,
      (a.other || []).length ? h('div', { class: 'note', textContent: 'jobwatch has these under another status:' }) : null,
      (a.other || []).length ? h('div', { class: 'rows' }, rows(a.other, (x) => `${when(x)} · jobwatch: ${x.jobwatch_status}`)) : null);
  }

  async function importList() {
    if (busy) return;
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    if (!tabId) return failed('No tab to read. Open a job list on LinkedIn, Indeed, Ladders or MyGreenhouse and try again.');
    busy = true;
    const readId = tabId;
    importing = readId;
    showWorking('Reading the list...',
      h('div', { id: 'progress', class: 'msg small', textContent: 'Each page is scrolled to its end, then the next one is opened.' }));
    const r = await send({ type: 'importList', tabId: readId });
    busy = false;
    importing = null;
    if (!r.ok) return failed(r.error);
    if (readId !== tabId) return idle(DEFAULT_IDLE); // followed once the list's tab is in front again
    if (r.run) return follow(r);
    imported(r);
  }

  /**
   * jobwatch has the list and is taking it in ({ run, started }): asks how far it is until it ends, then shows what it
   * did. Not reaching jobwatch is not a failure (it may well be working): it is said, and asked again. Leaving the
   * view stops the asking; home() takes it up again.
   */
  async function follow({ run, started, ...read }) {
    const finished = JW.listFinishedText(read); // the pages are done with: the tab is the person's again
    showWorkingSince(started, 'jobwatch is taking in the list...',
      finished ? h('div', { id: 'list-finished', class: 'note', textContent: finished }) : null,
      h('div', { id: 'progress',class: 'msg small', textContent: JW.importStageText() }),
      h('div', { class: 'importbar', 'aria-hidden': 'true' }, h('span', { id: 'import-bar' })),
      h('div', { class: 'msg small', textContent: "Each new job is looked for on its company's own board, so a long list takes many minutes. It carries on if you close this panel." }));
    const mine = {};
    watching = mine;
    for (;;) {
      const r = await send({ type: 'importStatus', run });
      if (watching !== mine) return;
      if (!r.ok) {
        $('progress').textContent = `${r.error} Still asking.`;
      } else if (r.state === 'running') {
        $('progress').textContent = JW.importStageText(r);
        $('import-bar').style.width = `${r.total ? Math.round((100 * r.done) / r.total) : 0}%`;
      } else {
        await send({ type: 'importClose', run });
        if (watching !== mine) return;
        if (r.state === 'error') return failed(`jobwatch couldn't finish reading the list: ${r.error}`);
        return imported(r.result);
      }
      await new Promise((resolve) => setTimeout(resolve, IMPORT_ASK_MS));
      if (watching !== mine) return;
    }
  }

  /** Import the jobs passive mode noted while browsing (nothing is read from any page now). */
  async function importSeen() {
    if (busy) return;
    busy = true;
    showWorking('Sending the jobs you saw to jobwatch...',
      h('div', { class: 'msg small', textContent: 'Looking for each on its company\'s own board. This can take a few minutes.' }));
    const r = await send({ type: 'importPassive' });
    busy = false;
    if (!r.ok) return failed(r.error);
    if (r.run) return follow(r);
    imported(r);
  }

