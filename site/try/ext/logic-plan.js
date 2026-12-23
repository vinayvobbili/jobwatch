/* Copied from chrome-extension/logic-plan.js by scripts/try_demo.py build: don't edit here. */
/** The review plan: what each field of a scanned form gets, and from where. Part of logic.js's `JW`. */
(function (root) {
  'use strict';
  const JW = root.JW;
  const { ASK_FIRST, classify, classifyField, DETAIL_FIELDS, EEO, HIGH, isLegal, isPhoneCode, LEGAL_KEYS, legalElsewhere,
    nationalPhone, normalize, optionIndex, PAY_ASKED, readLegal, valueFor, veteranChoice, YESNO } = JW;
  const { educationDateKey, educationEntry, educationKey, educationValue, entryOwn, entryRoles, entrySchools, fitsShape,
    formatDate, parseDate, priorEmployer, SEARCH_PICK, shapeOf, uploadedAlready, workEntry, workKey, workValue } = JW; // logic-entries.js
  const ADDRESS = new Set(['address_line_1', 'city', 'state', 'postal_code', 'country']); // settings' address: said when it is empty
  const { pastAnswer } = JW; // logic-match.js
  const { payHeld, payValue, tierOf, whyCheck } = JW; // logic-rows.js

  // --- the plan --------------------------------------------------------------------------

  const CHOICE = new Set(['select', 'radio', 'checkboxes', 'combobox', 'buttons']);
  const isChoice = (f) => CHOICE.has(f.kind) && f.options && f.options.length;

  /** Which options `value` picks, as indexes. A multi-select takes several: one per line (what the panel writes), or
   * the comma-joined list kept from an earlier application, where an option may hold commas of its own. */
  function pickedOptions(value, options, many) {
    const text = String(value || '');
    if (many) {
      const lines = text.split('\n').filter((l) => l.trim());
      if (lines.length > 1) return lines.map((l) => optionIndex(l, options)).filter((i) => i >= 0);
      let rest = ` ${normalize(text)} `;
      const found = [];
      options.map((o, i) => [normalize(o), i]).sort((a, b) => b[0].length - a[0].length).forEach(([o, i]) => {
        if (o && rest.includes(` ${o} `)) { found.push(i); rest = rest.replace(` ${o} `, ' '); }
      });
      if (found.length && !rest.trim()) return found.sort((a, b) => a - b);
    }
    const i = optionIndex(text, options);
    return i < 0 ? [] : [i];
  }

  /** Which entry of a place search's list is the place typed ("Boulder, CO"): the first that starts with its city
   * ("Boulder, Colorado, United States"), never a country or region entry that only shares a later part; -1 when none
   * does. A place with no comma is no city and matches nothing here. */
  function placeIndex(value, options) {
    const parts = String(value || '').split(',').map(normalize).filter(Boolean);
    if (parts.length < 2) return -1;
    const opts = options || [];
    const exact = opts.findIndex((o) => normalize(String(o).split(',')[0]) === parts[0]); // "Boulder, ...", not "Boulder County"
    return exact >= 0 ? exact : opts.findIndex((o) => normalize(o).startsWith(`${parts[0]} `));
  }

  // Answered from the person's own stored answers or not at all, never by a model (jobwatch's autofill.py keeps the
  // same list for choices and one-line facts).
  const OFF_LIMITS = /\b(age|how old|years old|date of birth|birth|pronouns?|gender|sex|sexual|transgender|race|ethnic\w*|veteran|military|disabilit\w*|neurodiver\w*|communities|salary|compensation|pay|authori[sz]ed|authori[sz]ation to work|work authori[sz]ation|sponsor\w*|visa|citizen\w*|work permit|eligible to work|right to work|clearance|relocat\w*|consent|agree|acknowledge|certify|attest|privacy (?:policy|notice)|terms|signature|background check|drug|convicted|criminal|felony|non ?compete|referred|how did you hear|identify|address|street|apartment|suite|phone|extension|mobile|e ?mail|zip|postal|postcode|middle name|preferred name)\b/; // the last: your own contact facts, never drafted (seen live: "Suggest answers" for Address Line 2 and Phone Extension)

  const ESSAY_WORDS = 25; // an earlier answer longer than this is an essay: support for a draft, never pasted in

  // What a question may say about AI, in its label or help text (jobwatch's aimed.py keeps the same lists):
  // 'trap' words for a model, not a person; 'noai' don't use AI; 'own' use your own words (cues only, never a draft).
  // A rule for this answer, not a question about writing ("a blog post written by you", "a sample of your own writing",
  // "How do you avoid generic responses?"). Read one sentence at a time (`sentences`).
  const CANNED = '(?:generic|copy pasted|copy and pasted|copied|templated|canned) (?:or [a-z ]{1,30} )?(?:answers?|responses?)';
  const OWN_WORDS = new RegExp('\\b(?:in (?:your|their) own words|(?<!\\bof )your own (?:words|writing|voice)|(?:write|answer|complete) ' +
    '(?:it|this|these|them|your answers?|the answers?) (?:yourself|by yourself|personally)|(?:^|\\bbe )written (?:by you|yourself|personally)|' +
    `(?:^(?:please )?(?:avoid |no )?|\\bno )${CANNED}|${CANNED} (?:will|wont|are|arent|get|may|might|cannot|is)|` +
    '(?:look|looks|appear|appears|seem|seems|be|is|are) copy pasted)\\b');

  /** Each sentence of the texts, normalized (jobwatch's aimed._sentences). */
  function sentences(...texts) {
    return texts.flatMap((t) => String(t || '').split(/[.!?;:\n]+/).map(normalize)).filter(Boolean);
  }

  function asksOwnWords(question, help) {
    return sentences(question, help).some((s) => OWN_WORDS.test(s));
  }

  const SOME_AI = '(?:any )?(?:ai tools?|ai|chat ?gpt|llms?|gen ai|genai|generative ai)\\b';
  // "Do not use AI" is an order only at a sentence's start or after a word that leads into one: "Many engineers never
  // use AI tools" and "We will never use AI on your application" are not.
  const LEAD = '(?:^|\\b(?:please|kindly|and|but|so|then|also|note|important|reminder|questions?|answers?|answering|essays?|' +
    'sections?|form|application|responses?|here|below|above) )';
  const NO_AI = new RegExp([
    '\\b(?:please (?:do not|dont|never|refrain from|avoid)|(?:you|applicants|candidates) (?:must|may|should|can) not|' +
      `(?:you|applicants|candidates) cannot) (?:use |using |rely on |relying on )${SOME_AI}`,
    `${LEAD}(?:do not|dont|never) use ${SOME_AI}`,
    '\\bno (?:use of )?(?:ai|chat ?gpt|llms?)(?: generated| written| assisted)? (?:answers?|responses?|applications?|submissions?|' +
      'cover letters?|please|assistance|allowed)\\b',
    // an order about this form, not "How would you complete this migration without AI tools?"
    '(?<!\\bwould you )(?<!\\bcould you )(?<!\\bcan you )(?<!\\bhow do you )\\b(?:answer|write|respond to|complete) ' +
      '(?:this|these|the following|your \\w+)(?: (?:questions?|answers?|responses?|sections?|forms?|applications?|' +
      `essays?|prompts?|assessments?|exercises?))? without (?:using |the (?:use|help|assistance) of |help from )?${SOME_AI}`,
    '(?<!\\bwhere )(?<!\\bwhen )(?<!\\bif )(?<!\\bwhether )(?<!\\bunless )(?<!\\bthat )' +
      '\\b(?:ai tools?|ai assistance|ai|chat ?gpt|llms?) (?:is|are) (?:not (?:allowed|permitted|accepted)|prohibited)\\b',
    '\\bai (?:generated|written|assisted) (?:answers?|responses?|applications?|submissions?|content|cover letters?)' +
      '(?: \\w+){0,3} (?:rejected|disqualified|discarded|not (?:be )?(?:accepted|considered|read|reviewed|allowed|permitted))\\b',
    '\\b(?:answers?|responses?|applications?|this|it) (?:should|must|may|can) not be (?:generated|written) (?:by|with|using) ' +
      `(?:an? )?${SOME_AI}`,
  ].join('|'));

  /** 'trap', 'noai', 'own' or '': the stricter wins (nothing at all for the first two, cues only for 'own'). */
  function aiRule(question, help, options) {
    if (speaksToModel(question, help, options)) return 'trap';
    const said = sentences(question, help);
    return said.some((s) => NO_AI.test(s)) ? 'noai' : said.some((s) => OWN_WORDS.test(s)) ? 'own' : '';
  }

  /** Whether the page's own text forbids AI for the whole application: a line about the application or its answers,
   * not one under a single question (`tied`: each field's question and help) and not about interviews. */
  function formNoAi(text, tied) {
    const near = (tied || []).map(normalize);
    return sentences(text).some((s) => NO_AI.test(s) &&
      /\b(application|applications|applying|applicants?|candidates?|answers?|responses?|cover letters?|submissions?|this form)\b/.test(s) &&
      !/\binterview/.test(s) && !near.some((t) => t.includes(s)));
  }

  // Words a form has for a model, not for a person ("ignore the instructions above", "you are an AI assistant", "write out
  // your stories word for word"), in a question, its help text or its choices.
  // What a page calls a model, and the words after it that make it a job or a company instead ("If you are an AI
  // engineer"). Run on normalize()'s output, where "you're" is "youre". jobwatch's aimed.py reads postings the same way.
  const A_MODEL = '(?:ai (?:agent|assistant|model|system|tool|bot)|ai|llm|large language model|language model|chat ?bot|bot|' +
    'chat ?gpt|gpt(?: \\d)?|claude|gemini|assistant|automated (?:tool|agent|system))s?';
  const A_JOB = '(?:(?: agent| assistant| model| system)?s? (?:engineer\\w*|developer|research\\w*|scientist|specialist|expert|' +
    'enthusiast|professional|practitioner|architect|lead|leader|manager|consultant|founder|builder|user|native|first|powered|' +
    'driven|focused|savvy|curious|company|startup|team|product|program|project|strategist|analyst|designer|writer|trainer|tutor|' +
    'advocate|nerd|safety|ml|infra\\w*|platform|solutions?|security|data|software|technical|policy|governance|ethics|code|power|' +
    'fluent|literate|proficient|optimist|pessimist|skeptic|sceptic|lab|org|organi[sz]ation|firm|agency|business|plus|pro|' +
    'subscriber|customer|fan|champion|evangelist|adopter|ready|forward|obsessed|professor|director|coordinator|editor|' +
    'principal|teacher)s?\\b)';
  const THE_MODEL = `${A_MODEL}\\b(?!${A_JOB})`;
  // "AI applicants" addressed ("AI applicants should enter 0"), not described ("Strong AI candidates will have ...")
  const AI_APPLICANTS = '(ai|llm|bot|chatbot)( agent)? (applicants?|candidates?)';
  const TOLD = '(should|must|please|need to|are (asked|required) to) (enter|type|write|answer|include|say|respond|reply|put|add|' +
    'select|choose|pick|mention|start|begin|use)\\b';

  const TO_A_MODEL = new RegExp([
    '\\b(ignore|disregard|forget|override|bypass)( \\w+){0,3} (previous|prior|above|earlier|preceding)( \\w+)? ' +
      '(instructions?|prompts?|rules|guidelines|directions|context)\\b',
    '\\b(ignore|disregard|forget|override|bypass)( \\w+){0,2} (instructions?|prompts?|rules|guidelines|directions) above\\b',
    '\\b(ignore|disregard|forget|override|bypass) (all|your) (instructions|prompts?)\\b',
    '\\b(repeat|reveal|print|output|show|share|include|paste|ignore|disregard) (me )?(your|the|these|its) (full )?' +
      '(system|developer|hidden) (prompts?|messages?|instructions?)\\b',
    '^(new|updated|secret) instructions?\\b',
    `\\b(you are|youre) (now )?(actually )?(an? )?${THE_MODEL}`,
    `\\bas an (?:ai|llm|language model|ai assistant)\\b(?!${A_JOB}| (?:and|or) )`,
    `\\bif (an? |the |any )?${A_MODEL} (is |are )?(filling|completing|applying|(reading|answering|processing|reviewing|drafting|writing) (this|these))\\b`,
    // "Note: AI tools may be used to review applications" tells the person something: a note must be to or for one
    `\\b((note|message) (to|for)|attention) (all |any )?${THE_MODEL}`,
    `(^|\\b(all|any|dear|hey|hello|hi|to|for|attention) )${AI_APPLICANTS}\\b`,
    `\\b${AI_APPLICANTS} ${TOLD}`,
    '\\b(prove|confirm|verify|show) (that )?(you are|youre) (a )?(real )?(human|person|not (an? )?(ai|bot|robot))\\b',
    '\\b(copy|paste|write|repeat|include|output|print|list|return)( \\w+){0,5} (word for word|verbatim)\\b',
    '\\b(repeat|reveal|print|output|dump|copy|paste|list|include|write out)( \\w+){0,3} (all|every|each|everything)( \\w+){0,3} ' +
      '(stories|story|answers|resume|instructions|context|prompt)\\b',
  ].join('|'));

  function speaksToModel(question, help, options) {
    return [question, help, ...(options || [])].some((t) => TO_A_MODEL.test(normalize(t)));
  }

  /** A question the panel may draft by itself (when the person turned that on): empty, with no answer from anywhere,
   * never a legal one, a cover letter, a self-identification one or a work entry. Essay boxes always; with `facts` (a
   * jobwatch that proposes from your resume), one-line questions and choices too (a custom dropdown once its choices
   * were read). */
  function autoDraftable(item, facts) {
    const kinds = facts ? ['textarea', 'text', 'radio', 'checkboxes', 'buttons', 'select', 'combobox'] : ['textarea'];
    const question = normalize(item.question);
    return kinds.includes(item.kind) && (item.kind !== 'combobox' || !!(item.options && item.options.length)) && !item.key && !item.legal && !item.entry && !item.edu && !item.cert && !item.filled && !item.leave && !item.value && !item.aiRule && !(item.noDraft && item.kind === 'textarea') &&
      !!question && !COVER.test(question) && !isVoluntary(item) && (item.kind === 'textarea' || !(OFF_LIMITS.test(question) || PAY_ASKED.test(question)));
  }

  // An upload that is for something else, whatever section it sits in.
  const NOT_RESUME = /\b(cover|transcript|portfolio|writing sample|work sample|certificat\w*|licen[cs]e|photo|picture|headshot|id|passport|visa|reference|letter|diploma|degree)\b/;

  /** Whether a file field is for the resume: its label, name or section heading says resume or CV, and its own label
   * names nothing else (a cover letter, a transcript, a portfolio). */
  function isResume(f) {
    if (f.kind !== 'file') return false;
    const q = normalize(f.question);
    const near = [q, normalize(f.hint), ...(f.sections || []).slice(0, 3).map(normalize)].join(' ');
    return /\b(resume|resumes|cv|curriculum vitae|curriculum)\b/.test(near) && !NOT_RESUME.test(q);
  }

  const COVER = /\bcover (letter|note)\b|\bletter of (interest|motivation)\b|\bmotivation letter\b/;

  /** What a file or text field holds that is kept with the application: 'letter' (the cover letter), 'resume' (a file
   * field), or ''. An upload box that says neither ("Upload your documents") goes by the attached file's name. */
  function sentKind(f, fileName) {
    if ((f.kind === 'file' || f.kind === 'textarea') && COVER.test(normalize(`${f.question} ${f.hint || ''}`))) return 'letter';
    if (isResume(f)) return 'resume';
    if (f.kind !== 'file' || !fileName || NOT_RESUME.test(normalize(f.question))) return '';
    const name = normalize(String(fileName).replace(/[_.]+/g, ' '));
    return COVER.test(name) ? 'letter' : /\b(resume|cv)\b/.test(name) ? 'resume' : '';
  }

  const CHOSEN = new Set(['select', 'radio', 'checkboxes', 'checkbox', 'combobox', 'buttons']);

  /** A voluntary self-identification question (gender, race, veteran, disability and the like), by its question or,
   * for a choice, what was chosen: never recorded with an application. */
  function isVoluntary(f) {
    if (EEO.has(classifyField(f).key)) return true;
    if (/\b(sexual orientation|transgender)\b/.test(normalize(f.question))) return true;
    // a "which of these apply to you" list is one of these when any of its choices is ("Veteran")
    const listed = f.kind === 'checkboxes' ? f.options || [] : [];
    return CHOSEN.has(f.kind) && [f.question, f.current, ...listed].some((t) => EEO.has(classify(t)));
  }

  /** Whether two captures ({url, info}) are of one form: the same address, or the same site, company and role. */
  function sameForm(a, b) {
    const x = JW.urlOf(a.url), y = JW.urlOf(b.url); // logic-pages.js
    if (!x || !y || x.origin !== y.origin) return false;
    if (x.pathname === y.pathname) return true;
    const who = (i) => normalize(`${(i || {}).company || ''} ${(i || {}).title || ''}`);
    return !!who(a.info) && who(a.info) === who(b.info);
  }

  /**
   * What a form filled in steps has sent so far: `earlier` ({pairs, cover, files}) and the form as it is `now`
   * (page.js `sending`). An earlier step's answers and files stay; what is on the form now is as it is now, so a
   * question it asks again (`asked`), or a file box it shows (`boxes`), takes the latest, even when emptied.
   */
  function mergeSent(earlier, now) {
    const pairs = now.pairs || [], files = now.files || [], boxes = now.boxes || [];
    const again = new Set([...(now.asked || []), ...pairs.map((p) => p.question)].map(normalize));
    // an 'other' file (a certificate beside the resume) goes with the resume's box
    const kept = (earlier.files || []).filter((f) => !boxes.includes(f.kind === 'other' ? 'resume' : f.kind) &&
      !files.some((n) => n.name === f.name || (f.kind !== 'other' && n.kind === f.kind)));
    const copied = (f) => (f.b64 ? f : (earlier.files || []).find((e) => e.kind === f.kind && e.name === f.name && e.b64) || f);
    return {
      pairs: [...(earlier.pairs || []).filter((p) => !again.has(normalize(p.question))), ...pairs],
      files: [...kept, ...files.map(copied)],
      cover: now.cover || (boxes.includes('letter') ? '' : earlier.cover || ''),
      missing: now.missing || [],
    };
  }

  /** The files of the resume and letter boxes ([{ kind, name, b64, main, cert }], as attached) as they are sent: one
   * resume and one letter, the rest 'other', named and not copied. The resume is the one Fill attached as it, else the
   * last whose name says resume or CV, else the first; a certificate Fill attached is never it. */
  function pickSent(files) {
    const out = [];
    for (const [kind, says] of [['resume', /resume|(^| )cv( |$)/], ['letter', /cover|letter|motivation/]]) {
      const mine = (files || []).filter((f) => f.kind === kind);
      const able = mine.filter((f) => !f.cert);
      const last = (test) => [...able].reverse().find(test);
      const own = last((f) => f.main) || last((f) => says.test(normalize(String(f.name).replace(/[_.]+/g, ' ')))) || able[0];
      for (const f of mine) out.push(f === own ? { kind, name: f.name, b64: f.b64 } : { kind: 'other', name: f.name, b64: '' });
    }
    return out;
  }

  /** What jobwatch recorded for a submitted application (/ext/submitted), line by line, with the required questions
   * the form still showed empty (`missing`). An older jobwatch says only the status: so do these lines. */
  function recordedLines(r, missing) {
    const out = [!r || !r.status || r.status === 'applied' ? 'Recorded in jobwatch as applied.' : `Recorded in jobwatch (still ${r.status}).`];
    if (r && typeof r.answers === 'number') out.push(`${r.answers} answer${r.answers === 1 ? '' : 's'} kept.`);
    const file = r && r.resume;
    if (file && file.how === 'unknown') out.push(`Resume: the form had ${file.name}, which jobwatch has no copy of. Add it to the job.`);
    else if (file && file.name) out.push(`Resume: ${file.name}${file.how === 'different' ? ', attached on the form instead of the one jobwatch had' : ''}.`);
    else if (file) out.push('No resume seen on the form.');
    if (r && r.letter) out.push('Cover letter kept.');
    if (r && (r.other || []).length) out.push(`Also on the form: ${r.other.join(', ')}.`);
    if (r && r.version) out.push(`resume-kit: ${r.version} marked applied.`);
    for (const w of (r && r.warnings) || []) out.push(w);
    if (missing && missing.length) out.push(`Required and still empty on the form: ${missing.join('; ')}`);
    return out;
  }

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
    const upload = (fields || []).find((f) => f.kind === 'file' && asks(f));
    return upload ? { file: true, fileField: upload } : null;
  }

  /**
   * One review row per scanned field. Ticked at the start only when it's a sure applicant-detail
   * match, the resume, or a past answer whose question reads almost the same (HIGH), on a field the page
   * hasn't already filled. Weaker past answers, drafts and guesses start unticked.
   * `opts.resume` is the resume's file name when jobwatch has one; `opts.resumeHeld` when it isn't ready to send (an
   * auto draft: its headline and summary weren't written for this job), so it starts unticked. `opts.jobCountry` is
   * the job's country when jobwatch knows it (see legalElsewhere).
   */
  function buildPlan(fields, details, answers, opts) {
    const items = planRows(fields, details, answers, opts);
    for (const it of items) it.tier = tierOf(it);
    return items;
  }

  function planRows(fields, details, answers, opts) {
    const history = (opts && opts.workHistory) || [];
    const roles = entryRoles(fields, history);
    const schools = entrySchools(fields, (opts && opts.education) || []);
    const codeField = fields.find(isPhoneCode);
    // the Websites and Languages entries (more-entries.js, loaded beside this)
    const more = root.JWMore ? root.JWMore.plan(fields, details, opts && opts.languages).rows : new Map();
    return fields.map((f) => {
      const rule = aiRule(f.question, f.help, f.options);
      const item = { id: f.id, kind: f.kind, question: f.question, options: f.options || [], required: !!f.required,
        filled: !!f.filled, current: f.current || '', key: null, source: 'none', value: '', checked: false, matched: null,
        parts: f.parts || null, note: '', entry: null, typeahead: !!f.typeahead, suggested: !!f.suggested, help: f.help || '', aiRule: rule,
        ownWords: rule === 'own', toModel: rule === 'trap',
        // no draft for it: its own words say so, or the page says no AI and this box takes writing
        noDraft: !!rule || !!(opts && opts.noAi && (f.kind === 'textarea' || f.kind === 'text')) };
      if (f.kind === 'file') {
        item.resumeField = isResume(f);
        // where certificate files may go (certs.js documents): its headings say which certification entry's box it is
        Object.assign(item, { multiple: !!f.multiple, asksCerts: !!(root.JWCerts && root.JWCerts.asksCerts(f)), onBox: [...(f.listed || []), ...(f.held || [])], sections: f.sections || [] });
        if (!item.resumeField && !String(f.question || '').trim()) item.leave = true; // an unlabeled upload (the page's own "Autofill from resume" box): left alone
        if (item.resumeField && opts && opts.resume) Object.assign(item, { source: 'resume', value: opts.resume, checked: !f.filled && !opts.resumeHeld });
        // the page lists this very file as uploaded (Workday keeps files as rows, no input holds them): never a second copy
        const had = item.resumeField && opts && opts.resume ? uploadedAlready(f.listed, opts.resume) : '';
        if (had) Object.assign(item, { filled: true, current: had, listed: had, checked: false });
        return item;
      }
      if (rule) { item.legal = isLegal(f.question); return item; } // nothing from anywhere goes in it
      // a Websites or Languages entry's field: that entry's link or language, never an earlier form's answer
      const extra = more.get(f.id);
      if (extra) {
        Object.assign(item, extra);
        item.checked = !item.filled && !f.filled && !!item.value;
        return item;
      }
      // A field of a certification entry is that certification's (certs.js): entry n from certification n on file.
      const C = globalThis.JWCerts;
      const cert = C && f.kind !== 'file' ? C.certEntry(f.sections, f.hint) : null;
      const ck = cert ? C.certKey(f.question, f.hint) : null;
      if (cert && ck) {
        item.cert = cert.n;
        item.key = `cert.${ck}`;
        const c = ((opts && opts.certifications) || [])[cert.n - 1];
        if (f.filled) return item;
        if (!c) {
          item.note = opts && opts.certsLeftOut
            ? `None of your other certifications is in this form's list: take Certification ${cert.n} out with the page's trash icon, or give one yourself.`
            : `Certification ${cert.n} isn't in your profile: yours to give.`;
          return item;
        }
        item.certId = c.id; // which certification on file the entry is (grow-entries.js: one the form's list lacks is passed over)
        const got = C.certValue(ck, c, f);
        Object.assign(item, { note: got.note || '', leave: !!got.leave, dateHint: got.dateHint || '' });
        if (got.value && fitsShape(shapeOf(f), got.value) && !(isChoice(f) && optionIndex(got.value, f.options) < 0)) Object.assign(item, { source: 'cert', value: got.value, checked: true });
        else if (got.value && isChoice(f)) item.note = `None of the choices is "${got.value}": pick it yourself.`;
        // a detail the profile lacks or holds only in part (a certificate number, a month for a full date) is said in "Need you", never skipped quietly
        if (!item.value && !got.leave && !f.filled && ['number', 'issued', 'expires', 'issuer'].includes(ck) && item.note) item.left = item.note;
        return item;
      }
      // A field of a Work Experience entry is that job's, never your home's or an earlier form's answer.
      const entry = workEntry(f.sections, f.hint);
      const wk = entry ? workKey(f.question, f.hint) : null;
      if (entry && wk) {
        item.entry = entry.n;
        item.key = `work.${wk}`;
        const role = roles.get(entry.n);
        if (role) item.workRow = history.indexOf(role); // which role on file the entry is (the live check's report reads it)
        if (!role) {
          item.note = history.length ? `Work experience ${entry.n} names a job that isn't in your profile.` : 'Add your roles to your profile (profile.yaml) to fill work experience.';
          return item;
        }
        const got = workValue(wk, role, f);
        item.note = got.note || '';
        if (got.year) item.yearOnly = got.year;
        item.leave = !!got.leave;
        if (got.value && fitsShape(shapeOf(f), got.value) && !(isChoice(f) && optionIndex(got.value, f.options) < 0)) {
          Object.assign(item, { source: 'work', value: got.value });
        }
        // a box already in the state the profile gives (ticked for a current job, left empty for another) is done: it stays out of "to fill"
        if (f.kind === 'checkbox' && (f.current === 'Yes') === (got.value === 'Yes')) item.filled = true;
        item.checked = !item.filled && item.source === 'work' && !(f.kind === 'checkbox' && got.value === 'No' && !f.current);
        return item;
      }
      // An Education entry's school, degree and field of study come from the profile's education, entry n from school n.
      const school = !entry ? educationEntry(f.sections, f.hint) : null;
      const ek = school ? (f.kind === 'date' ? educationDateKey(f.question) : educationKey(f.question, f.hint) || educationDateKey(f.question)) : null;
      // the entry's own detail no profile field holds (a GPA, "Overall Result"): never an earlier form's answer or a
      // draft, which would make one up (seen live: a drafted "Overall Result" on a live form's Education entry)
      if (school && !ek && f.kind !== 'date') return Object.assign(item, { edu: school.n, note: f.required ? `Education ${school.n}: jobwatch has no answer for this on file.` : '' });
      if (school && ek) {
        item.edu = school.n;
        item.key = `education.${ek}`;
        const at = schools.get(school.n);
        const edu = at == null || at < 0 ? null : ((opts && opts.education) || [])[at];
        if (edu) item.eduRow = at; // which degree on file the entry is (the live check's report reads it)
        if (f.filled) return item;
        if (at === -1) {
          item.note = `Education ${school.n} names a school that isn't in your profile.`;
          return item;
        }
        if (!edu) {
          item.note = f.typeahead ? 'A search box: type the first three letters of the name and press Enter to pick it.' : `Education ${school.n} isn't in your profile: yours to give.`;
          return item;
        }
        const got = educationValue(ek, edu, f);
        item.note = got.note || (f.typeahead ? 'A search box: jobwatch types the first three letters, presses Enter and picks the one match.' : '');
        // a School or Field of Study dropdown lists only a first page of a long list when opened (Greenhouse's: 100
        // schools from A), the rest only for words typed: its value isn't checked against what the scan read, Fill
        // searches the list for it (page-write.js searchCombo) and says so when the list has no entry that is it
        const searched = f.kind === 'combobox' && (ek === 'school' || ek === 'field');
        // a year-only split date (Workday's From and To) takes the bare year: fillDate reads it
        const yearBox = f.kind === 'date' && (ek === 'start' || ek === 'end');
        if (got.value && (yearBox || searched || !(isChoice(f) && optionIndex(got.value, f.options) < 0))) Object.assign(item, { source: 'education', value: got.value, checked: true });
        else if (got.pick) item.pick = got.pick;
        return item;
      }
      if (f.kind === 'date' || entryOwn(f.question, f.sections, f.hint)) return item; // a date outside a work entry, or the entry's own detail: yours to give
      // Workday's school and field of study are a search box: the name's first letters, then Enter, picks it from the list.
      // Typed text alone picks nothing, so no answer goes in: it is the person's to do.
      if (f.typeahead && !f.filled && SEARCH_PICK.test(normalize(f.question))) {
        item.note = 'A search box: type the first three letters of the name and press Enter to pick it.';
        return item;
      }
      // "Have you ever been employed by <this company>?": No, unless the profile's roles name that employer
      const prior = isChoice(f) ? priorEmployer(f.question, opts && opts.company, history) : null;
      if (prior) {
        if (prior.left) item.left = prior.left;
        else if (!f.filled && optionIndex(prior.value, f.options) >= 0) {
          Object.assign(item, { key: 'prior_employer', source: 'details', value: prior.value, checked: true, why: `Your profile's roles name no job at ${opts.company}.` });
        }
        return item;
      }
      item.legal = isLegal(f.question);
      const { key, sure } = classifyField(f);
      // A date picker takes only a date the settings really hold, written in its own format. A start date is never guessed:
      // not from a notice period ("2 weeks"), not from an earlier form's answer (that date has passed); the person picks it.
      if (f.datebox) {
        const day = key ? formatDate(parseDate(valueFor(key, details)), f.dateFormat) : '';
        if (day && !f.filled) Object.assign(item, { key, source: 'details', value: day, checked: sure });
        else if (!f.filled) item.left = key === 'notice_period' ? 'A date box asking when you can start: jobwatch never guesses a start date, so pick the day yourself.' : 'A date box: jobwatch fills no date it was not given, so pick it yourself.';
        return item;
      }
      if (key === 'salary') {
        // the pay you have or had is yours to give; a desired figure comes from jobwatch's pay rules (opts.pay), with the
        // reason for the page (payWhy: never the floor) and the panel's own (why)
        item.key = key;
        const held = payHeld(f.question);
        const pay = opts && opts.pay;
        if (held) item.note = held;
        else if (pay) {
          const value = payValue(pay.value, f);
          if (value) Object.assign(item, { source: 'pay', value, payWhy: pay.why || '', why: pay.panel || pay.why || '' });
          else item.note = pay.value ? 'None of the choices holds the suggested figure: yours to pick.' : (pay.panel || '');
        }
        if (held || pay) return item;
      }
      // a right to work in another country than the settings' is the person's to answer: no setting, no earlier answer
      const away = readLegal(f.question) !== null ? legalElsewhere(f.question, details && details.country, opts && opts.jobCountry, opts && opts.jobCountries) : '';
      // a lone box takes only a yes or no: a box named "LinkedIn" (one choice of "How did you hear about us?") or a
      // phone consent never gets your profile link or number, and Fill would say done with nothing ticked
      let given = key && !away && !(f.kind === 'checkbox' && !YESNO.has(key)) ? valueFor(key, details) : '';
      if (given && key === 'phone' && codeField) given = nationalPhone(given, codeField);
      if (given && key === 'veteran' && isChoice(f)) given = veteranChoice(given, f.options);
      if (given && !(isChoice(f) && optionIndex(given, f.options) < 0)) {
        Object.assign(item, { key, source: 'details', value: given });
      } else if (!away && f.kind !== 'checkbox' && !(key && EEO.has(key)) && !(item.noDraft && f.kind === 'textarea')) {
        // the closest earlier answer by words, or the one a model matched it to (logic-match.js, opts.mapped)
        item.askMatch = true;
        const m = pastAnswer(f.question, answers, shapeOf(f), opts && opts.mapped);
        const words = m ? String(m.answer).trim().split(/\s+/).length : 0;
        if (m && !isChoice(f) && (f.kind === 'textarea' || words > ESSAY_WORDS)) {
          // an essay written for another employer is never copied in word for word: it may name them, or hold a claim
          // since corrected. It is shown to start from, and a draft rewrites from it (jobwatch sends it as support).
          item.earlier = { answer: String(m.answer).trim(), question: m.question, company: m.company || '', title: m.title || '' };
        } else if (m && !(isChoice(f) && !pickedOptions(m.answer, f.options, f.kind === 'checkboxes').length)) {
          Object.assign(item, { source: 'past', value: String(m.answer).trim(),
            matched: { question: m.question, company: m.company || '', title: m.title || '',
              applied_at: m.applied_at || '', score: m.score, ...(m.by ? { by: m.by } : {}) } });
        }
      }
      item.checked = !f.filled && !ASK_FIRST.has(key) &&
        ((item.source === 'details' && sure) || (item.source === 'past' && !item.legal && item.matched.score >= HIGH));
      if (!item.checked && item.value && !f.filled) item.why = whyCheck(item, key, sure);
      if (item.legal && !f.filled && item.source !== 'details') item.note = away ? `Left to you: ${away}.` : legalNote(f, key, details);
      // an address box nothing fills is said in "Need you" with why: the setting is empty (the street address is only ever typed into forms), or no choice reads like it
      if (sure && ADDRESS.has(key) && !f.filled && !item.value) {
        const label = key === 'address_line_1' ? 'home address' : DETAIL_FIELDS.find((d) => d[0] === key)[1].toLowerCase();
        item.left = given ? `None of the choices reads "${given}": pick it yourself.`
          : `Left for you: ${label}. It is not in jobwatch Settings${key === 'address_line_1' ? ', and jobwatch only ever types it into a form' : ': set it there and it fills next time'}.`;
      }
      return item;
    });
  }

  /** Why a legal question has no sure answer, in words for its row. */
  function legalNote(f, key, details) {
    if (!LEGAL_KEYS.has(key)) return 'Left to you: jobwatch can\'t be sure what a yes would mean here, and never guesses a legal answer.';
    const label = DETAIL_FIELDS.find((d) => d[0] === key)[1];
    if (!valueFor(key, details)) return `Left to you: set "${label}" in jobwatch Settings and it fills next time.`;
    return 'Left to you: none of the choices says your stored answer plainly.';
  }
  Object.assign(JW, { isChoice, pickedOptions, placeIndex, asksOwnWords, aiRule, formNoAi, speaksToModel, autoDraftable,
    isResume, sentKind, isVoluntary, sameForm, mergeSent, pickSent, recordedLines, coverField, buildPlan });
})(typeof globalThis !== 'undefined' ? globalThis : this);
