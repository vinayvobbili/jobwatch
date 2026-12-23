/* Copied from chrome-extension/panel-rows.js by scripts/try_demo.py build: don't edit here. */
/** The side panel's rows: one per question of the form, with its answer and where it came from. Loaded before sidepanel.js (sidepanel.html), sharing its top-level names. */
'use strict';

  // a School or Field of Study dropdown's list is a search: what the scan read is only its first page (page.js searchCombo)
  const searched = (item) => item.kind === 'combobox' && /^education\.(school|field)$/.test(item.key || '');
  const pick = (item) => {
    if (!item.options.length || !item.value) return '';
    if (searched(item)) return JW.listedIndex(item.options, item.value) >= 0 ? item.options[JW.listedIndex(item.options, item.value)] : '';
    const i = JW.optionIndex(item.value, item.options);
    return i < 0 ? null : item.options[i];
  };

  // The review: Fill this application fills every sure answer as soon as it has read the form (Fill, for any chosen
  // after). Answers that may not fit wait for Use (or an edit), fields with no answer sit folded under "Need you" (typing
  // in one includes it), and any row can be skipped and brought back. Drafted answers go straight into the form,
  // marked there for the person to check.
  const TIERS = {
    ready: ['Ready to fill', 'Your sure answers: filled when you press Fill this application, or Fill for any added after.'],
    drafted: ['Suggested: check them on the form', 'Drafted by jobwatch and put in the form, each marked ✓ From you (green: a line of yours backs it) or ! Check (orange: none does). Change any on the page; its Undo empties the field.'],
    check: ['Check these', 'Not filled unless you press Use or edit the answer.'],
    need: ['Need you', 'No answer in jobwatch. Type one and it is filled with the rest.'],
    left: ['Left as they are', 'The page has these already, or they stay empty. Nothing here is changed unless you press Use ours.'],
  };

  const CHECK = { green: '✓ From you',amber: '! Check' }; // the words on the form's tags (page.js TONES)

  function resultLine(item) {
    if (!item.result || (!item.result.ok && JW.holdsValue(item))) return null;
    const done = item.result.already ? 'Already on the page' : item.onPage ? `In the form, marked "${CHECK[JW.markTone(item)]}"` : item.seen ? 'In the form: you checked it' : 'Filled';
    return h('div', { class: `meta ${item.result.ok ? 'good' : 'bad'}`, textContent: item.result.ok ? `${done}${item.result.picked ? `: ${item.result.picked}` : ''}` : item.result.error });
  }

  /** Put a row back in place after a press, so the list keeps its scroll and nothing else moves. */
  function redraw(item) {
    const old = document.querySelector(`[data-row="${CSS.escape(item.id)}"]`);
    if (old) old.replaceWith(row(item));
    count();
  }

  /** What a file row says: the cover letter's way in (a button when this jobwatch and job allow it, else why not), an
   * unlabeled upload left alone, else the person's own to attach. */
  function fileNote(item) {
    if (item.source === 'cert') return h('div', { class: 'meta', textContent: `Fill uploads ${item.value}, the certificate file registered in your profile (jobwatch certs).` });
    if (item.resumeField) return h('div', { class: 'meta', textContent: 'Attach this file yourself.' });
    if (!String(item.question || '').trim()) return h('div', { class: 'meta', textContent: "Not needed: an upload with no label (the page's own autofill box), left alone." });
    if (!JW.coverField([{ ...item, hint: '' }])) return h('div', { class: 'meta', textContent: 'Attach this file yourself.' });
    if (!features.includes('cover')) return h('div', { class: 'meta warnline', textContent: 'jobwatch on this Mac needs updating to draft a cover letter. Update it (pip install -U jobwatch), or attach one yourself.' });
    if (!state || !state.job) return h('div', { class: 'meta warnline', textContent: "No matching job in jobwatch, so no letter can be drafted. Save this posting to jobwatch first, or attach one yourself." });
    if (item.aiRule || (state && state.noAi)) return h('div', { class: 'meta warnline', textContent: 'Write this letter yourself and attach it: the form rules out an AI-written one.' });
    return h('div', { class: 'acts' }, h('button', { id: 'row-cover', class: 'small go', textContent: 'Draft the cover letter', title: 'jobwatch drafts it, you edit it, then Attach as a PDF puts it in this box', onclick: () => draftCover() }));
  }

  /** A radio or checkbox group's own choices, to pick one or several. */
  function choices(item) {
    const many = item.kind === 'checkboxes';
    const on = new Set(JW.pickedOptions(item.value, item.options, many));
    return h('fieldset', { class: 'choices', disabled: !!item.skipped, 'aria-label': item.question || 'Answer' },
      h('div', { class: 'meta', textContent: many ? 'Pick all that apply' : 'Pick one' }),
      item.options.map((o, i) => h('label', {},
        h('input', { type: many ? 'checkbox' : 'radio', name: `pick-${item.id}`, value: o, checked: on.has(i) }),
        h('span', { textContent: o }))));
  }

  function row(item, i = 0) {
    const t = item.tier;
    const long = item.kind === 'textarea' || item.value.length > 70;
    // a Yes / No pair (kind 'buttons') is picked like any other group, never typed into a free-text box
    const listed = (item.kind === 'radio' || item.kind === 'checkboxes' || item.kind === 'buttons') && item.options.length > 0;
    const edit = listed ? choices(item) : h(long ? 'textarea' : 'input', { class: 'val', value: item.value, rows: long && item.source === 'draft' ? 8 : 3, disabled: !!item.skipped,
      placeholder: item.dateHint || (item.yearOnly ? `MM/${item.yearOnly}` : item.kind === 'date' ? 'MM/YYYY' : 'Type an answer'), 'aria-label': item.question || 'Answer' });
    const meta = h('div', { class: 'meta' });
    const will = h('span', { class: 'will' });
    const refresh = () => {
      const p = pick(item);
      meta.className = `meta${p === null ? ' bad' : ''}`;
      if (listed) meta.className = 'meta';
      meta.textContent = listed ? '' : p === null ? 'No option on the page reads like this.'
        : p ? `Will pick: ${p}` : searched(item) && item.value ? `Will search the page's list for "${item.value}" and pick it` : item.kind === 'combobox' && item.value ? `Will pick the option that reads "${item.value}"` : '';
      if ((JW.holdsValue(item) || item.onPage) && !item.skipped) { meta.className = 'meta'; meta.textContent = ''; }
      will.textContent = item.skipped ? 'Skipped' : item.byHand && !JW.willFill(item) ? 'Answered on the page' :item.onPage ? 'Suggested' : item.seen ? 'Checked' : JW.holdsValue(item) || (item.result && item.result.ok) ? 'Filled' : JW.willFill(item) ? 'Will fill' : '';
    };
    edit.addEventListener('input', () => {
      item.value = listed ? [...edit.querySelectorAll('input:checked')].map((b) => b.value).join('\n') : edit.value;
      // changed here, it is the person's own answer: the page's mark goes, and Fill puts this in
      item.mine = true;
      if (item.onPage) { item.onPage = false; send({ type: 'unmark', tabId, id: item.id }); drawSummary(); }
      item.result = null;
      if (t !== 'ready') item.accepted = !!item.value.trim(); // typing or picking an answer is choosing it
      if (item.kind !== 'file') keepWritten(item, item.value);
      refresh();
      count();
    });
    refresh();
    const actions = [];
    if (item.skipped) {
      actions.push(h('button', { class: 'link', textContent: 'Undo', title: 'Fill this one again', onclick: () => { item.skipped = false; redraw(item); } }));
    } else {
      if (item.onPage) actions.push(h('button', { class: 'small', textContent: 'Show on the form', onclick: () => reveal(item) }));
      if ((t === 'check' || t === 'drafted' || t === 'left') && item.value && !item.onPage && !item.seen) {
        actions.push(h('button', { class: `small use${item.accepted ? ' on' : ''}`, textContent: item.accepted ? 'Using it · Undo' : t === 'left' ? 'Use ours' : 'Use',
          title: item.accepted ? "Don't fill this one" : 'Fill this answer with the rest', onclick: () => { item.accepted = !item.accepted; redraw(item); } }));
      }
      if (!item.key && !item.legal && !item.noDraft && (item.kind === 'text' || item.kind === 'textarea') && t !== 'ready' && !item.drafting) {
        actions.push(h('button', { class: 'small', textContent: item.source === 'draft' ? 'Draft again' : 'Draft with jobwatch', onclick: (e) => draft(item, e.currentTarget) }));
      }
      if (t !== 'left' && item.kind !== 'file') actions.push(h('button', { class: 'link skip', textContent: 'Skip', title: "Don't fill this one", onclick: () => { item.skipped = true; redraw(item); } }));
    }
    const m = item.matched;
    const tone = item.onPage || t === 'drafted' ? ` tone-${JW.markTone(item)}` : '';
    return h('div', { class: `row t-${t}${tone}${item.skipped ? ' skipped' : ''}`, 'data-row': item.id, style: `animation-delay:${Math.min(i, 12) * 25}ms` },
      h('div', { class: 'top' }, h('div', { class: 'q', textContent: (item.question || '(no label)') + (item.required ? ' *' : '') }), will),
      h('span', { class: `badge ${item.source}`, textContent: SOURCE[item.source] }),
      item.filled ? h('div', { class: 'meta', textContent: `On the page now${item.current ? `: ${item.current.slice(0, 60)}` : ''}` }) : null,
      item.kind === 'file' ? fileNote(item) : edit,
      item.drafting ? h('div', { class: 'meta working drafting', role: 'status' }, h('span', { class: 'spinner', 'aria-hidden': 'true' }),
        h('span', { textContent: item.drafting.since ? 'Drafting...' : 'Next to be drafted' }),
        item.drafting.since ? h('span', { class: 'elapsed', 'data-since': String(item.drafting.since), textContent: JW.elapsedLabel((Date.now() - item.drafting.since) / 1000) }) : null) : null,
      item.entry || item.edu ? h('div', { class: 'meta', textContent: `${item.edu ? 'Education' : 'Work experience'} ${item.entry || item.edu}${item.note ? `: ${item.note}` : ', from your profile'}` }) : null,
      item.why ? h('div', { class: 'meta why', textContent: item.why }) : null,
      item.fact && item.source === 'draft' ? h('div', { class: 'meta fact', textContent: `Based on: ${item.fact}` }) : null,
      item.draftError ? h('div', { class: 'meta bad', textContent: item.draftError }) : null,
      item.earlier && !item.value ? h('div', { class: 'meta earlier', title: item.earlier.answer,
        textContent: `From your application to ${item.earlier.company || 'another company'}${item.earlier.title ? ` (${item.earlier.title})` : ''}: "${item.earlier.answer}". Never pasted as it is: a draft rewrites from it, or write your own.` }) : null,
      aiLines(item),
      item.postingNote ? h('div', { class: 'meta warnline own', textContent: item.postingNote }) : null,
      (item.legal || item.typeahead) && item.note && !item.entry && !item.edu ?h('div', { class: 'meta why legal', textContent: item.note }) : null,
      item.left && !item.value ? h('div', { class: 'meta why left', textContent: item.left }) : null,
      m && !item.why ? h('div', { class: 'meta', textContent: `From your answer to "${m.question}"${[m.company, m.title, m.applied_at].some(Boolean) ? ` (${[m.company, m.title, m.applied_at].filter(Boolean).join(', ')})` : ''}.` }) : null,
      meta,
      resultLine(item),
      actions.length ? h('div', { class: 'acts' }, actions) : null);
  }

