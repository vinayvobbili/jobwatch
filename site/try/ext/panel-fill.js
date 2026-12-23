/* Copied from chrome-extension/panel-fill.js by scripts/try_demo.py build: don't edit here. */
/** The side panel's Fill, Draft and Add entry presses, and the card saying what was recorded. Loaded before sidepanel.js (sidepanel.html), sharing its top-level names. */
'use strict';

  async function draft(item, btn) {
    if (item.noDraft) return;
    const was = btn.textContent;
    const done = busyButton(btn, 'Drafting...');
    const mine = state;
    const r = await askDraft(item);
    done(was);
    if (state !== mine) return;
    if (!r.ok || !r.answer) { // said on the row, not only in a toast that goes
      item.draftError = r.ok ? r.reason || NOTHING : draftFailed(item, r.error);
      return redraw(item);
    }
    // straight into the form, marked there for the person to check
    const wasOn = item.onPage;
    drafted(item, r.answer, r.fact, r.cites, r.derived);
    keepWritten(item, { value: r.answer, fact: r.fact || '', cites: r.cites, derived: !!r.derived });
    await place(item, wasOn);
    if (state === mine) render();
  }

  /** Put every sure or chosen answer in the form (or only these): on Fill this application, straight after reading
   * it, or on Fill. */
  async function fill(only) {
    const chosen = (only || state.items).filter(JW.willFill);
    const go = $('fill');
    if (busy || !go) return;
    busy = true;
    const mine = state;
    filledPage = writtenAt;
    // pressed: what the press covered goes in by itself when it is ready (a resume still being built)
    Object.assign(mine, { pressed: true, filling: Date.now(), fillStage: { answers: chosen.length } }); // when it started: its seconds show on the card
    if ($('fill-foot')) $('fill-foot').disabled = true;
    const done = busyButton(go, 'Filling...');
    $('next')?.replaceChildren(h('b', { textContent: 'Next: ' }), JW.nextStep({ filling: true }));
    if ($('summary-line')) $('summary-line').textContent = JWFill.still(mine.fillStage);
    // a draft the person hasn't changed goes in marked, as a suggestion to check
    const marked = (it) => it.source === 'draft' && !it.mine;
    // the cover letter (panel-cover.js): drafted now if needed, beside this fill, and put in once the fill is over
    let fillOver = () => {};
    if (!Array.isArray(only)) coverOnFill(mine, new Promise((ok) => { fillOver = ok; }));
    const r = await send({ type: 'fill', tabId, items: chosen.map(({ id, kind, value, source, which, fact, cites, certId, cert, key, question }, i) => ({ id, kind, value, source, which, certId, cert, key, question,
      suggest: marked(chosen[i]) ? { tone: JW.markTone(chosen[i]), fact: fact || '', cites: cites || [], essay: kind === 'textarea' } : undefined })) });
    const stop = () => { busy = false; mine.filling = false; mine.fillStage = null; done('Fill'); fillOver(); };
    if (state !== mine) return stop();
    if (!r.ok) {
      stop();
      count();
      toast(r.error, false);
      return;
    }
    const byId = new Map(r.results.map((x) => [x.id, x]));
    for (const it of chosen) {
      it.result = byId.get(it.id) || null;
      if (marked(it) && it.result && it.result.ok) it.onPage = true;
    }
    // certifications the form's list lacks, passed over for the next one on file: named in Not filled (every read
    // after this gives them again, from what the background kept)
    if (r.notInList && r.notInList.length) {
      mine.addedEntries = { added: [], stopped: '', notInList: r.notInList };
      mine.leftOut = [...(mine.leftOut || []), ...r.notInList.filter((n) => !(mine.leftOut || []).some((k) => k.id === n.id))];
    }
    // still filling while Add Another adds the profile's other entries and fills them: the panel says so, and only
    // says how it went once that is over too (it said "Filled! Nicely done." here before, with entries still going in)
    const adding = only ? 0 : entriesToAdd(mine);
    if (adding) {
      mine.fillStage = { adding };
      render();
      await addEntries(mine);
      await fillLate(mine);
    }
    if (state) await keptCheck(state);
    stop();
    const now = state;
    if (!now) return;
    if (now === mine) render();
    const said = JWFill.outcome(now.items, { going: !!(now.run && !now.run.end), lacking: now.lacking || [] });
    const list = document.querySelector('#view .scroll');
    if (list && chosen.length) {
      list.prepend(pipNote(said.mood, said.text));
      list.scrollTop = 0;
    }
    const waiting = resumeItem() && now.res && now.res.build === 'running' ? ' The resume is still being built: it goes in when it is ready.' : '';
    toast(`${said.text} Review the form, then submit it yourself.${waiting}`, said.mood === 'cheering');
    const later = now.attachAfter;
    now.attachAfter = null;
    if (later) attachPressed(later);
    // a form read by itself, for a job jobwatch doesn't track: this press saves its posting and builds the resume (one
    // whose name fits several jobs waits for the person to say which, on the resume card)
    const res = resumeItem();
    if (res && res.hold && !now.job && now.kitReady && now.res && !now.res.build && !now.res.choose) trackThenBuild();
  }

  /** At the end of a press, the page asked which fields still hold an answer (JWFill.kept): one Fill put in that the
   * page has emptied since is not counted as filled, and a required one nobody filled is in Need you. */
  async function keptCheck(now) {
    const got = await send({ type: 'held', tabId });
    if (state === now && got.ok && got.fields) JWFill.kept(now.items, got.fields);
  }

  /** After Add Another, the form read again: an entry's boxes it shows with an answer and nothing in them (one the page
   * drew too late for the add's own fill) are filled in the same press, so no entry is left blank behind a cheer. */
  async function fillLate(mine) {
    const now = state;
    if (!now || now === mine) return;
    const late = JWFill.late(now.items);
    if (!late.length) return;
    Object.assign(now, { filling: Date.now(), fillStage: { answers: late.length } });
    render();
    busy = true;
    const r = await send({ type: 'fill', tabId, items: late.map(({ id, kind, value, source, which, certId, cert, key, question }) => ({ id, kind, value, source, which, certId, cert, key, question })) });
    busy = false;
    Object.assign(now, { filling: false, fillStage: null });
    if (state !== now || !r.ok) return;
    const byId = new Map(r.results.map((x) => [x.id, x]));
    for (const it of late) it.result = byId.get(it.id) || { ok: false, error: 'The page did not answer.' };
    render();
  }

  /** How many entries Add Another would add after Fill: the profile's roles the form has no entry for yet (the
   * background decides for itself; this is only what the panel says while it works). */
  function entriesToAdd(mine) {
    if (!mine || mine.addOff) return 0; // Settings turned Add Another off
    return JWFill.toAdd(mine.items, entryCounts(mine)).reduce((n, s) => n + s.want - s.have, 0);
  }
  const entryCounts = (mine) => ({ workCount: mine.workCount, eduCount: mine.eduCount, certCount: mine.certCount, langCount: mine.langCount, siteCount: mine.siteCount, addable: mine.addable });

  /** "Copy what jobwatch sees": this form's structure, every value and name removed (structure.js), on the clipboard. */
  async function copyStructure() {
    const got = await send({ type: 'structure', tabId });
    if (got.ok === false || !got.text) return toast(got.error || 'Nothing to copy on this page.', false);
    try {
      await navigator.clipboard.writeText(got.text);
      toast(`Copied the form's structure (${Math.round(got.text.length / 1024)} KB), with every value and name removed. Paste it where you send it.`, true);
    } catch {
      toast("The browser wouldn't put it on the clipboard.", false);
    }
  }

  /** After Fill: the page's Add Another for each role of the work history the form lacks, each new entry filled (the
   * background does it, see grow-entries.js; Settings can turn it off). The form is read again so the rows show it. */
  async function addEntries(mine) {
    if (state !== mine || !entriesToAdd(mine)) return;
    busy = true;
    const sent = await send({ type: 'growEntries', tabId });
    busy = false;
    if (state !== mine || sent.off) return;
    // a run that broke off still read the form (each read numbers its fields anew) and may have pressed Add: the form is
    // read again and the reason said. Before, the panel kept its first read, so the check of what the page kept looked
    // up the old numbers among the new fields and called Skills "emptied again" (an entry's box had its number), and the
    // entries left to add were never named (seen live: one blank certification entry, the rest silently not added)
    const got = sent.ok ? sent : { added: [], tried: [], pressed: 1, notInList: [], stopped: `Adding entries stopped: ${sent.error || 'the page did not answer'}.` };
    // read again after any press, not only after an entry was filled: one it pressed and couldn't fill shows as to fill;
    // and after certifications the form's list lacks were found, which the read before counted (seen live: every one on
    // file missing from the list, and the panel still said "your profile has 3, the form 1" and offered to add 2)
    const passed = (mine.addedEntries && mine.addedEntries.notInList) || [];
    if (got.pressed || got.added.length || passed.length || (got.notInList || []).length) await scan();
    if (state) {
      // what the page refused on the first pass stays refused (Need you, with why), not "to fill" again after the read
      if (state !== mine) JWFill.carry([...mine.items, ...(got.tried || [])], state.items);
      state.addedEntries = { added: got.added, stopped: got.stopped, notInList: [...passed, ...(got.notInList || [])] };
      // entries the profile has that the form still lacks: in Need you, with why, and no cheer
      state.lacking = [...JWFill.missing(state.items, entryCounts(state), got.stopped), ...(state.certNeeds || [])];
      render();
    }
  }

  // --- what was recorded -----------------------------------------------------------------------------

  const recordedKey = () => `recorded:${tabId}`;

  /** The card saying what jobwatch kept of the application just sent: it stays, whatever the page does, until closed. */
  function recordedCard(lines) {
    const box = $('recorded');
    box.hidden = !(lines && lines.length);
    if (box.hidden) return box.replaceChildren();
    if ($('blanks')) $('blanks').hidden = true; // the form has gone: the card says what was still empty on it
    document.querySelector('#view .scroll > .pipnote')?.remove(); // and "Submit is yours to press" has been done
    const [head, ...rest] = lines;
    const close = () => { chrome.storage.session.remove(recordedKey()); recordedCard(null); };
    box.replaceChildren(
      h('div', { class: 'top' }, h('span', { class: 'tick', 'aria-hidden': 'true', textContent: '✓' }), pip('celebrating', 56), h('div', { class: 'q', textContent: head }),
        h('button', { id: 'recorded-close', class: 'link', textContent: 'Close', onclick: close })),
      h('ul', {}, rest.map((line) => h('li', { class: /^(Required and still empty|Resume: the form had|No resume)/.test(line) ? 'warn' : '', textContent: line }))));
  }

  async function showRecorded() {
    JWUnsure.follow(tabId);
    JWLearned.follow(tabId);
    const got = tabId ? (await chrome.storage.session.get(recordedKey()))[recordedKey()] : null;
    recordedCard(got);
  }

