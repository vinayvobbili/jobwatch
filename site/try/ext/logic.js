/* Copied from chrome-extension/logic.js by scripts/try_demo.py build: don't edit here. */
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
    ['address_line_1', 'Address line 1', 'text'], ['address_line_2', 'Address line 2', 'text'],
    ['city', 'City', 'text'], ['state', 'State', 'text'], ['country', 'Country', 'text'], ['postal_code', 'Postal code', 'text'],
    ['linkedin', 'LinkedIn', 'text'], ['github', 'GitHub', 'text'], ['website', 'Website', 'text'],
    ['work_authorized', 'Legally allowed to work in your country', 'yesno'],
    ['needs_sponsorship', 'Needs visa sponsorship, now or later', 'yesno'],
    ['relocate', 'Willing to relocate', 'yesno'],
    ['notice_period', 'Notice period', 'text'], ['salary', 'Salary expectation', 'text'],
    ['gender', 'Gender', 'eeo'], ['race', 'Race / ethnicity', 'eeo'], ['hispanic', 'Hispanic / Latino', 'eeo'],
    ['veteran', 'Veteran status', 'eeo'], ['disability', 'Disability', 'eeo'],
  ];
  const KEYS = DETAIL_FIELDS.map((f) => f[0]);
  const YESNO = new Set(DETAIL_FIELDS.filter((f) => f[2] === 'yesno').map((f) => f[0]));
  const EEO = new Set(DETAIL_FIELDS.filter((f) => f[2] === 'eeo').map((f) => f[0]));
  // Who you are. A recorded application keeps these answers too (all but the voluntary ones), but an earlier one is
  // offered back only to the very same question: "Reference email" is not "Email".
  const IDENTITY = new Set(['first_name', 'last_name', 'preferred_name', 'full_name', 'email', 'phone', 'city', 'state',
    'address_line_1', 'address_line_2', 'country', 'postal_code', 'location', 'place', 'linkedin', 'github', 'website']);
  // Answered with the person's own legal standing, so never read off a guess.
  const LEGAL_KEYS = new Set(['work_authorized', 'needs_sponsorship']);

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

  // A question about the pay you want, on normalized text: jobwatch/paysuggest.py's PAY_ASKED_WORDS is this list word
  // for word (tests/test_askedpay.py compares them). "Pay frequency" or "are you able to pay" is no such question.
  const PAY_ASKED_WORDS = [
    '\\b(?:salary|compensation|remuneration)\\b',
    '\\b(?:desired|expected|target|preferred|requested|ideal)(?: (?:base|annual|yearly|total|hourly))? (?:pay\\b(?! (?:frequency|date|day|schedule|period|cycle|method))|rate\\b(?! of\\b))',
    '\\b(?:pay|rate) (?:expectations?|requirements?)\\b',
    '\\b(?:what|how much)(?: \\w+){0,4} (?:looking|hoping|expecting|expect|want) to (?:make|earn|be paid)(?=$| (?:per|a year|an hour|annually|yearly|hourly|salary|base|for this|in this (?:role|position|job)))',
  ];
  const PAY_ASKED = new RegExp(PAY_ASKED_WORDS.join('|'));

  // A page's own box for the phone's country (Workday's "Country Phone Code"): its phone box then takes the national number.
  const PHONE_CODE = /\b(phone|mobile|cell|telephone) (country )?code\b|\bcountry (phone |dialing |dialling |calling )?code\b|\b(dialing|dialling|calling) code\b/;

  // First hit wins, so the narrow ones come first. A null key is a question to leave alone.
  const RULES = [
    { key: 'hispanic', re: /\b(hispanic|latino|latina|latinx)\b/ },
    { key: 'veteran', re: /\bveteran\b|military service/ },
    { key: 'disability', re: /\bdisabilit(y|ies)\b/ },
    { key: 'race', re: /\b(race|ethnic\w*)\b/ },
    { key: null, re: /\bpronouns?\b|\bsexual orientation\b|\btransgender\b/ },
    { key: 'gender', re: /\b(gender|sex)\b/ },
    { legal: true }, // work authorization and sponsorship: read by readLegal, which never guesses
    { key: 'relocate', re: /\brelocat\w*/ },
    { key: 'notice_period', re: /\bnotice\b|\bearliest\b.*\bstart\b|\bstart date\b|\bwhen (can|could) you (start|join)\b|\bavailable to start\b/ },
    { key: 'salary', re: PAY_ASKED },
    { key: 'preferred_name', re: /\bpreferred (first )?name\b|\bnickname\b|\bgo by\b|\bname (you|youd|you would) prefer\b/ },
    { key: 'first_name', re: /\b(first|given) name\b|\bforename\b/ },
    { key: 'last_name', re: /\b(last|family) name\b|\bsurname\b/ },
    { key: 'full_name', re: /^(your |full |legal |candidate )*name$/ },
    { key: 'email', re: /\be ?mail\b/ },
    { key: null, re: /\b(phone|telephone) ext(ension)?\b|^ext(ension)?( number)?$/ }, // never the whole number
    { key: null, re: PHONE_CODE }, // the page's own country-code box beside the phone: the number goes in the other one
    { key: 'phone', re: /\b(phone|mobile|cell|telephone)\b/ },
    { key: 'linkedin', re: /\blinkedin\b/ },
    { key: 'github', re: /\bgithub\b/ },
    { key: 'website', re: /\b(website|portfolio|personal (site|url)|blog)\b|\bother (url|link)s?\b/ },
    { key: 'postal_code', re: /\b(zip|postal|postcode)\b/ },
    // a street line, never "email address" (the email rule is above) or "IP address"; "current address" stays a location
    { key: 'address_line_2', re: /\baddress (line )?(2|two)\b/ },
    { key: 'address_line_1', re: /\baddress (line )?(1|one)\b|^((street|mailing|home|residential) )?address$|\bstreet address\b/ },
    // one box for the whole place ("Which city and country will you work from?"): never the country alone
    { key: 'place', re: /\b(city|town)\b.*\bcountry\b|\bcountry\b.*\b(city|town)\b/ },
    { key: 'location', re: /\b(city|town)\b.*\b(state|province)\b|\b(state|province)\b.*\b(city|town)\b/ },
    { key: 'country', re: /\bcountry\b/ },
    { key: 'state', re: /\b(state|province)\b/ },
    { key: 'city', re: /\bcity\b|\btown\b/ },
    { key: 'location', re: /\blocation\b|\bwhere (are |do )?you (currently )?(based|located|live)\b|\bcurrent address\b/ },
  ];

  const AUTOCOMPLETE = { 'given-name': 'first_name', 'family-name': 'last_name', name: 'full_name', email: 'email',
    tel: 'phone', 'address-line1': 'address_line_1', 'street-address': 'address_line_1', 'address-line2': 'address_line_2',
    'postal-code': 'postal_code', 'address-level2': 'city', 'address-level1': 'state', 'country-name': 'country' };

  // --- work authorization and sponsorship ---------------------------------------------------

  // A question about the right to work. Its answer is a legal statement, and "Yes" means "I may work" to one wording
  // and "I need your help to" to the next, so only a plain one is answered. An inverted or two-part question ("can you
  // work without sponsorship?") reads like both, and is the person's to answer.
  const LEGAL_TOPIC = new RegExp([
    '\\bsponsorship\\b', '\\bvisas?\\b', '\\bimmigration\\b',
    '\\b(?:requir\\w*|need\\w*)\\b(?: \\w+){0,6} sponsor\\w*', '\\bsponsor (?:you|your)\\b',
    '\\b(?:work|employment) (?:authori[sz]ation|permit|eligibility)\\b', '\\bauthori[sz]ation to work\\b', '\\bpermit to work\\b',
    '\\bauthori[sz]ed\\b.*\\bwork\\b', '\\b(?:legally|lawfully)\\b.*\\bwork\\b', '\\beligib\\w+ to (?:\\w+ly )?work\\b',
    '\\bright to work\\b',
  ].join('|'));
  // a question about experience that only happens to say "visa" ("years with Visa's network") is no legal one
  const LEGAL_ABOUT = /\b(?:experiences?|experienced|familiar\w*|knowledge|years|describe|tell us|a time)\b/;
  const LEGAL_PLAINLY = /\b(?:sponsorship|authori[sz]\w*|eligib\w*)\b/;
  // turned around: "without", "with no sponsorship", "free of", or a "not" on what you need or may do; or an
  // instruction that says which choice means what ("select No if you will require sponsorship")
  const LEGAL_INVERTED = new RegExp([
    '\\bwithout\\b',
    '\\b(?:not|never|no longer|wont|dont|doesnt|cannot|cant|isnt|arent|neither|nor)(?: \\w+){0,3} (?:requir\\w*|need\\w*|authori[sz]ed|eligible|permitted|entitled|allowed|able)\\b',
    '\\b(?:are|re) you (?:unable|unauthori[sz]ed|ineligible)\\b',
    '\\bno (?:need|requirement)\\b', '\\b(?:requir\\w*|need\\w*) no\\b',
    '\\bno(?: \\w+){0,2} (?:sponsor\\w*|visas?)\\b', '\\bfree (?:of|from)\\b',
    '\\b(?:select|answer|choose|pick|mark|check|click|tick|respond)(?: \\w+){0,2} (?:yes|no) (?:\\w+ )?(?:if|when|unless)\\b',
  ].join('|'));
  // another kind of sponsorship, or the past: neither asks about needing this employer's help, now or later
  const LEGAL_OTHER = /\b(?:clearance|tuition|education|certification|relocation|ever|previously|in the past|have you (?:been|had|required|needed))\b/;
  // asks whether you may work ...
  const ASKS_ALLOWED = /\b(?:are|re) (?:you|u)(?: \w+){0,4} (?:authori[sz]ed|eligible|entitled|permitted|able|allowed)\b|\b(?:will|would) you(?: \w+){0,2} be (?:able|authori[sz]ed|eligible|entitled|permitted|allowed)\b|\b(?:do|will|would) you(?: \w+){0,3} have(?: \w+){0,4} (?:right|authori[sz]ation|permit|eligibility|ability)\b|\bability to work\b|\bi am(?: \w+){0,3} (?:authori[sz]ed|eligible)\b|\bcan you(?: \w+){0,4} work\b/;
  // ... or whether you will need to be sponsored
  const ASKS_SPONSOR = /\b(?:requir\w*|need\w*|seek\w*|request\w*)\b(?: \w+){0,12} (?:sponsor\w*|visas?|immigration)\b|\b(?:sponsor\w*|visas?)\b(?: \w+){0,5} (?:requir\w*|need\w*)\b/;
  const SPONSOR_LABEL = /^(?:(?:immigration|employment|work) )?(?:visa )?sponsorship(?: (?:required|needed|requirement))?(?: now or in the future)?$/;
  // "will you require work authorization": the sponsorship question without the word. You, then require, then the
  // authorization itself, with nothing but "any kind of" between ("need to show proof of" asks something else)
  const ASKS_NEEDS_PERMIT = /\b(?:you|i)(?: \w+){0,6} (?:require|requires|need|needs)(?: (?:any|a|an|new|additional|further|some|kind|type|form|sort|of|assistance|help|support|with|in|obtaining))* (?:(?:work|employment) authori[sz]ation|authori[sz]ation to work)\b(?! (?:document\w*|verification|proof|form))/;
  const OTHER_NEED = /\b(?:require|requires|requiring|need|needs|needing)\b(?: \w+){0,6} (?:authori[sz]ation|permit)\b/;
  const ASKS_PERMITTED = /\b(?:legally|lawfully)\b.*\bwork\b|\bauthori[sz]ed\b.*\bwork\b|\beligib\w+ to (?:\w+ly )?work\b|\bwork (?:authori[sz]ation|eligibility)\b|\bauthori[sz]ation to work\b|\bright to work\b/;
  const WANTS_DETAIL = /^(?:what|which|describe|explain|please (?:describe|explain|specify|list|select|state))\b|\b(?:status|type|basis|expir\w*)\b/;

  /** How a question about the right to work reads: null when it isn't one, 'work_authorized' (yes means you may work),
   * 'needs_sponsorship' (yes means you need the employer's help, now or later), or '' when that can't be told safely:
   * inverted, two questions in one, about something else, or wording not known here. '' is never answered. */
  function readLegal(question) {
    return readLegalOne(legalPart(question));
  }

  /** The words a question about the right to work is read by: the question alone when all after its question mark only
   * says what it means (plainRest), else all of it. */
  function legalPart(question) {
    const raw = String(question == null ? '' : question);
    const cut = raw.indexOf('?');
    const head = cut > 0 && raw.slice(cut + 1).trim() ? readLegalOne(raw.slice(0, cut + 1)) : '';
    return head && plainRest(head, raw.slice(cut + 1)) ? raw.slice(0, cut + 1) : raw;
  }

  // what a question's text may add after its question mark and still let the question be read alone: no second
  // question, nothing turned around, and an instruction only "answer Yes if you require sponsorship" (seen live: a
  // sponsorship question whose definition after it named "certification", and was left to the person)
  const SAYS_ANSWER = /\b(?:select|answer|choose|pick|mark|check|click|tick|respond)\w*(?: \w+){0,2} (yes|no)\b/;
  function plainRest(head, rest) {
    if (rest.includes('?')) return false;
    const t = normalize(rest);
    if (LEGAL_INVERTED.test(t)) return false;
    const says = t.match(SAYS_ANSWER);
    return !says || (head === 'needs_sponsorship' && says[1] === 'yes' && ASKS_SPONSOR.test(t));
  }

  function readLegalOne(question) {
    const t = normalize(question);
    if (!LEGAL_TOPIC.test(t) || (LEGAL_ABOUT.test(t) && !LEGAL_PLAINLY.test(t))) return null;
    if (LEGAL_INVERTED.test(t) || LEGAL_OTHER.test(t)) return '';
    const allowed = ASKS_ALLOWED.test(t);
    if (/\bsponsor\w*|\bvisas?\b|\bimmigration\b/.test(t)) {
      return !allowed && (ASKS_SPONSOR.test(t) || SPONSOR_LABEL.test(t)) ? 'needs_sponsorship' : '';
    }
    if (ASKS_NEEDS_PERMIT.test(t)) return allowed ? '' : 'needs_sponsorship';
    if (OTHER_NEED.test(t) || WANTS_DETAIL.test(t)) return '';
    return ASKS_PERMITTED.test(t) ? 'work_authorized' : '';
  }

  // Other questions about your legal standing: an earlier answer fits them only word for word.
  const LEGAL_STANDING = /\b(?:citizen\w*|permanent resident\w*|green card|clearance|felony|convict\w*|non ?compete|restrictive covenant)\b/;
  const isLegal = (question) => readLegal(question) !== null || LEGAL_STANDING.test(normalize(question));

  // --- which country's right to work -----------------------------------------------------------------------------
  // The settings say whether you may work in one country: your own (Settings > Country), or, when that isn't set, the
  // job's. Each line: a country (or region), then the other ways a question names it. A region is never one country.
  // legalanswers.py COUNTRIES is this table word for word (tests/test_legal_answers.py runs both).
  const COUNTRIES = [
    'united states|united states of america|usa|u s a|u s|the us|a us|america|new mexico|new england',
    'united kingdom|uk|u k|great britain|britain|england|scotland|wales|northern ireland',
    'canada', 'mexico', 'brazil', 'argentina', 'chile', 'colombia', 'peru', 'costa rica', 'ireland', 'germany', 'france',
    'spain', 'portugal', 'italy', 'netherlands|holland', 'belgium', 'luxembourg', 'switzerland', 'austria', 'poland',
    'czech republic|czechia', 'sweden', 'norway', 'denmark', 'finland', 'iceland', 'estonia', 'latvia', 'lithuania',
    'romania', 'bulgaria', 'hungary', 'greece', 'croatia', 'serbia', 'ukraine', 'russia', 'turkey|turkiye', 'israel',
    'united arab emirates|uae', 'saudi arabia', 'qatar', 'egypt', 'south africa', 'nigeria', 'kenya', 'ghana', 'morocco',
    'india', 'pakistan', 'bangladesh', 'sri lanka', 'nepal', 'china', 'hong kong', 'taiwan', 'japan', 'south korea|korea',
    'singapore', 'malaysia', 'indonesia', 'philippines', 'vietnam', 'thailand', 'australia|new south wales', 'new zealand',
    'european union|eu|eea|europe|emea', 'asia pacific|apac|asia', 'latin america|latam', 'north america',
    'south america', 'central america', 'the americas|americas', 'africa', 'middle east'];
  const REGIONS = new Set(['european union', 'asia pacific', 'latin america', 'north america', 'south america',
    'central america', 'the americas', 'africa', 'middle east']);
  const COUNTRY_FORMS = {};
  for (const line of COUNTRIES) for (const form of line.split('|')) COUNTRY_FORMS[form] = line.split('|')[0];
  const COUNTRY_RE = new RegExp(`\\b(?:${Object.keys(COUNTRY_FORMS).sort((a, b) => b.length - a.length).join('|')})\\b`, 'g');
  const COUNTRY_CODES = { us: 'united states', gb: 'united kingdom' };  // a setting may hold the code

  /** The countries and regions a text names, each once, by its first name in COUNTRIES. */
  const countriesIn = (text) => [...new Set((normalize(text).match(COUNTRY_RE) || []).map((m) => COUNTRY_FORMS[m]))];
  /** A country setting as the name countriesIn gives it ("USA" -> "united states"), '' when not set. */
  const countryOf = (text) => { const n = normalize(text); return COUNTRY_FORMS[n] || COUNTRY_CODES[n] || n; };
  const countryNames = (cs) => cs.map((c) => c.replace(/\b[a-z]/g, (x) => x.toUpperCase())).join(' and ');

  /** Why your settings can't answer a work authorization or sponsorship question, in words for its row, or '' when
   * they can. `own`: the country in your settings; `jobCountry`: the job's, when jobwatch knows it. A question naming a
   * country is answered only for your own, or, with no country set, for the job's; one naming none ("this country")
   * asks about the job's, so not for a job in another country than yours. `jobCountries`: every country the posting
   * lists; with yours among them, "this location" is yours (you would work from it). */
  function legalElsewhere(question, own, jobCountry, jobCountries) {
    const mine = countryOf(own);
    const job = countryOf(jobCountry);
    const named = countriesIn(question);
    if (named.length) {
      if (!mine) {
        return job && named.every((c) => c === job) ? '' : `it asks about ${countryNames(named)}, and jobwatch doesn't know your own country (set Country in jobwatch Settings)`;
      }
      const other = named.filter((c) => c !== mine);
      return other.length ? `it asks about ${countryNames(other)}, and your settings answer only for ${countryNames([mine])}` : '';
    }
    const listed = (jobCountries || []).map(countryOf);
    if (mine && listed.includes(mine)) return '';
    if (mine && job && job !== mine) return `this job is in ${countryNames([job])}, and your settings answer only for ${countryNames([mine])}`;
    if (mine && !job && listed.length && RELATIVE_COUNTRY.test(normalize(question))) return `this job lists ${countryNames(listed)}, and your settings answer only for ${countryNames([mine])}`;
    // "the country you are applying in", "this country": the job's, and with that unknown (a region, a city jobwatch
    // can't place, a job it doesn't track) a yes from your settings could be about the wrong country
    if (mine && !job && RELATIVE_COUNTRY.test(normalize(question))) return `it asks about this job's country, and jobwatch doesn't know which country this job is in`;
    return '';
  }
  const RELATIVE_COUNTRY = /\b(the|this|that) (country|countries|location|region)\b|\bcountry (of|for|where|in which|you re applying|you are applying)\b/;

  function classify(text) {
    const t = normalize(text);
    if (!t) return null;
    for (const r of RULES) {
      if (r.legal) {
        const read = readLegal(t);
        if (read !== null) return read || null;
      } else if (r.re.test(t)) return r.key;
    }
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
    // a legal question is answered by its own plain words or not at all: not from a field's name, nor a long one
    const part = q ? legalPart(q) : '';
    const legal = q ? readLegalOne(part) : null;
    const partWords = normalize(part).split(' ').filter(Boolean).length;
    if (legal === '' || (legal && partWords > limit)) return { key: null, sure: false };
    if (legal && part !== q) return { key: legal, sure: true }; // a short question, then only what it means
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
      if (key && !LEGAL_KEYS.has(key)) return { key, sure: false };
    }
    const eeo = words > limit ? eeoByOptions(q, f.options) : null;
    if (eeo) return { key: eeo, sure: true };
    return { key: null, sure: false };
  }

  // A self-identification question inside a long paragraph (seen live: the reporting law's text, then "sex" with Female
  // / Male to pick): its topic word in the text AND choices that are plainly that list say which one it is.
  const EEO_LISTS = [
    ['gender', (o) => o.some((x) => /^(male|man)\b/.test(x)) && o.some((x) => /^(female|woman)\b/.test(x))],
    ['veteran', (o) => o.filter((x) => /\bveteran\b/.test(x)).length >= 2],
    ['race', (o) => o.filter((x) => /\b(asian|white|black|american indian|pacific islander|two or more)\b/.test(x)).length >= 3],
  ];
  function eeoByOptions(question, options) {
    const opts = (options || []).map(normalize).filter((o) => o && !PLACEHOLDER.test(o));
    const t = normalize(question);
    const hit = opts.length >= 2 && EEO_LISTS.find(([key, plain]) => RULES.some((r) => r.key === key && r.re.test(t)) && plain(opts));
    return hit ? hit[0] : null;
  }

  /** "None" or "No" as your veteran status, on a list that says it in a sentence ("I am not a veteran", seen live): that
   * choice, and never "just not a protected veteran", which says you served. Any other answer is left as it is. */
  function veteranChoice(value, options) {
    if (!/^(none|no|not a veteran|non ?veteran)$/.test(normalize(value))) return value;
    const hits = (options || []).filter((o) => /\bnot an? veteran\b|^no\b(?!.*\bprotected\b)/.test(normalize(o)));
    return hits.length === 1 ? hits[0] : value;
  }

  /** The choices without a note every one of them ends with ("Asian (United States of America)", "White (United
   * States of America)", seen live): it says nothing about which is which, and hid "Asian" from your answer. */
  function withoutSharedNote(options) {
    const tail = /\s*\(([^()]*)\)\s*$/;
    const real = options.filter((o) => normalize(o) && !/^(select|choose|pick|please select|none selected)\b/.test(normalize(o)));
    const notes = new Set(real.map((o) => (String(o).match(tail) || [])[1]));
    return real.length >= 2 && notes.size === 1 && !notes.has(undefined) ? options.map((o) => String(o).replace(tail, '')) : options;
  }

  // --- fields never read -----------------------------------------------------------------

  // Passwords, passcodes and one-time codes, security answers, social security, national ID, passport and driver's
  // license numbers, bank account and payment card numbers, and dates of birth: never read, stored or offered. jobwatch/secretfields.py holds the same rules for what it is sent
  // (tests/test_secret_fields.py holds the two to the same answers).
  const SECRET_TERMS = new RegExp([
    '\\bpass ?words?\\b(?! ?less)', '\\bpasswd\\b', '\\bpwd\\b', '\\bpass ?codes?\\b', '\\bpass ?phrases?\\b',
    '\\botp\\b', '\\bone time (?:pass ?code|password|code|pin)\\b',
    '\\b(?:verification|authentication|authenticator|security|confirmation|login|sign in|sms|2fa|mfa) code\\b',
    '\\b\\d digit code\\b',
    '\\b(?:security|secret) (?:questions?|answers?)\\b',
    '^(?:(?:your|enter|create|confirm|security|new) )*pin(?: number)?$', '\\b(?:security|your) pin\\b',
    '\\bsocial security\\b', '\\bssn\\b', '\\bsocial insurance\\b', '\\bnational insurance\\b',
    '\\bnational (?:id|identity|identification) (?:number|no)\\b',
    '\\btax(?:payer)? (?:id|identification) (?:number|no)\\b', '\\bitin\\b', '\\baadhaar\\b',
    '\\bpassport (?:number|no)\\b', '\\bdrivers? licen[cs]e (?:number|no)\\b',
    '\\b(?:bank|checking|savings) account (?:number|no)\\b', '\\brouting (?:number|no)\\b', '\\biban\\b',
    '\\b(?:credit|debit|payment) card (?:number|no|details|info\\w*)\\b', '\\bcard number\\b',
    '\\bcvv2?\\b', '\\bcvc2?\\b', '\\bcard (?:security|verification)\\b', '\\bcard expir\\w*',
    '\\bdate of birth\\b', '\\bbirth ?dates?\\b', '\\bbirthday\\b', '\\bdob\\b', '\\b(?:year|month|day) of birth\\b',
    '\\bbirth (?:year|month|day)\\b',
  ].join('|'));
  // words that make a label a question about passwords and the like (a security role asks many), not a field for one
  const SECRET_ABOUT = /\b(?:experiences?|experienced|describe|explain|tell us|how|why|familiar\w*|knowledge|manag\w*|implement\w*|design\w*|built|build|years|comfortable|proficien\w*|worked|projects?)\b/;
  // a label that opens by asking for one, however long its list of rules runs
  const SECRET_ASKS = /^(?:(?:new|current|old|confirm|verify|create|choose|set|enter|re ?enter|retype|type|repeat|your|a|an|the|account) )*(?:pass ?word|pass ?code|ssn|social security number|security code|verification code)\b/;
  // in a field's name or id, where the label says nothing
  const SECRET_HINT = /\b(?:pass ?word\d*|passwd|pwd|pass ?code|ssn|social security|otp|one time code|cvv2?|cvc2?|card ?number|cc ?number|dob|birth ?date|date of birth|bday)\b/;
  const SECRET_AUTOCOMPLETE = new Set(['current-password', 'new-password', 'one-time-code']);
  const SECRET_WORDS = 15; // a field asking for one has a short label; a longer one is a question about them

  /** Whether a field ({question, type, autocomplete, hint}) holds a value never read, kept or offered. */
  function isSecretField(f) {
    if (!f) return false;
    if (String(f.type || '').toLowerCase() === 'password') return true;
    if (String(f.autocomplete || '').toLowerCase().split(/\s+/).some((t) => SECRET_AUTOCOMPLETE.has(t) || t.startsWith('cc-') || t.startsWith('bday'))) return true;
    const text = normalize(f.question);
    if (SECRET_ABOUT.test(text)) return false;
    const short = text.split(' ').filter(Boolean).length <= SECRET_WORDS;
    if (SECRET_TERMS.test(text) && (short || SECRET_ASKS.test(text))) return true;
    return short && SECRET_HINT.test(normalize(String(f.hint || '').replace(/([a-z])([A-Z])/g, '$1 $2')));
  }

  // --- values ----------------------------------------------------------------------------

  /** What to put in the form for an applicant field, or '' when the details don't say. */
  function valueFor(key, d) {
    d = d || {};
    const get = (k) => String(d[k] || '').trim();
    if (key === 'full_name') return [get('first_name'), get('last_name')].filter(Boolean).join(' ');
    if (key === 'location') return [get('city'), get('state')].filter(Boolean).join(', ');
    if (key === 'place') return get('city') ? [get('city'), get('state'), get('country')].filter(Boolean).join(', ') : '';
    const v = get(key);
    if (!v) return '';
    if (YESNO.has(key)) return /^y/i.test(v) ? 'Yes' : /^n/i.test(v) ? 'No' : '';
    if (EEO.has(key) && /^decline/i.test(v)) return 'Decline to answer';
    return v;
  }

  /** Whether a field is the page's own phone country box. */
  const isPhoneCode = (f) => PHONE_CODE.test(normalize(f && f.question));

  /** The phone without its country code (digits only), for a form with a country-code box of its own: that box shows
   * "United States of America (+1)", so a full "+1 ..." number typed beside it is a wrong format and a doubled code. */
  function nationalPhone(phone, codeField) {
    const raw = String(phone || '').trim();
    const digits = raw.replace(/\D/g, '');
    if (!digits) return raw;
    const shown = String((codeField && codeField.current) || '').match(/\+\s*(\d{1,3})/);
    const code = shown ? shown[1] : raw.startsWith('+') && /^\+\s*1\b/.test(raw) ? '1' : '';
    if (code && digits.startsWith(code) && (raw.startsWith('+') || (code === '1' && digits.length === 11))) return digits.slice(code.length);
    return raw.startsWith('+') ? raw : digits;
  }

  // --- options ---------------------------------------------------------------------------

  const DECLINE = /\b(decline|dont wish|do not wish|prefer not|rather not|choose not|not want to (answer|say|disclose|identify|state)|not to (answer|say|disclose|identify|state))\b/;
  const PLACEHOLDER = /^(select\b|please select|choose\b|pick\b|none selected|)$/;
  const ALIAS = { us: 'united states', usa: 'united states', 'united states of america': 'united states', uk: 'united kingdom',
    male: 'man', man: 'male', female: 'woman', woman: 'female' };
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
      // "springfield nc" reads "Springfield, North Carolina, United States" on the page: city plus the state, either way written
      if (v.endsWith(` ${code}`) && v.length > code.length + 1) out.add(`${v.slice(0, -code.length)}${name}`);
      if (v.endsWith(` ${name}`)) out.add(`${v.slice(0, -name.length)}${code}`);
    }
    return [...out];
  }

  /** Index of the option that says what `value` says, or -1. */
  function optionIndex(value, options) {
    const opts = withoutSharedNote(options).map(normalize);
    const find = (test) => opts.findIndex((o) => !PLACEHOLDER.test(o) && test(o));
    const v = normalize(value);
    if (!v) return -1;
    if (/^(decline|prefer not|dont wish|do not wish|i do not wish)/.test(v)) return find((o) => DECLINE.test(o));
    const yn = v.match(/^(yes|no)\b/);
    if (yn) {
      const begins = new RegExp(`^${yn[1]}\\b`);
      const starting = opts.map((o, i) => (begins.test(o) ? i : -1)).filter((i) => i >= 0);
      if (v === yn[1]) { // a bare yes or no picks the option that is just that, else the only one that starts so
        const exact = find((o) => o === v);
        return exact >= 0 ? exact : starting.length === 1 ? starting[0] : -1;
      }
      if (starting.length) return starting[0];
    }
    // "Man/Male" is one answer written two ways: an option that says either one is it
    for (const f of [v, ...String(value).split('/').map(normalize)].flatMap((p) => (p ? forms(p) : []))) {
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

  // --- dates, and what shape an answer must have ----------------------------------------------

  // One box of a split date (Workday's From: [MM] / [YYYY]), by its own label or, failing that, its name or id.
  const PART_WORDS = { month: /^(month|mm|mon)$/, year: /^(year|yyyy|yy)$/, day: /^(day|dd)$/ };

  /** 'month', 'year' or 'day' for one box of a split date, else null. */
  function datePart(question, hint) {
    const q = normalize(question);
    for (const [part, re] of Object.entries(PART_WORDS)) if (re.test(q)) return part;
    const m = String(hint || '').match(/datesection(month|day|year)/i);
    return m ? m[1].toLowerCase() : null;
  }

  // A sub-label that names a part of something, never a question of its own: no earlier answer is ever matched to it.
  const GENERIC = /^(month|year|day|date|mm|yyyy|yy|dd|from|to|start|end|start date|end date|from date|to date|select|select one|other|please specify|specify|n a|none|title|name|number|value|answer|details|description)$/;

  const MONTH_NAMES = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
  const pad2 = (n) => String(n).padStart(2, '0');

  /** { month: '04', year: '2023', day: '' } from "04/2023", "4/2023", "Apr 2023", "2023-04", "04/15/2023" or "2023-04-15";
   * null when the text is not one month (a range like "04/2023-Present" is not). */
  function parseDate(text) {
    const t = String(text == null ? '' : text).trim();
    const year = (y) => (/^(19|20)\d\d$/.test(y) ? y : null);
    const month = (m) => (Number(m) >= 1 && Number(m) <= 12 ? pad2(Number(m)) : null);
    let m = t.match(/^(\d{1,2})\s*[/.-]\s*(\d{4})$/);
    if (m && month(m[1]) && year(m[2])) return { month: month(m[1]), year: m[2], day: '' };
    m = t.match(/^(\d{4})\s*[/.-]\s*(\d{1,2})(?:\s*[/.-]\s*(\d{1,2}))?$/);
    if (m && year(m[1]) && month(m[2]) && (!m[3] || (Number(m[3]) >= 1 && Number(m[3]) <= 31))) return { month: month(m[2]), year: m[1], day: m[3] ? pad2(Number(m[3])) : '' };
    m = t.match(/^(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})$/);
    if (m && month(m[1]) && year(m[3]) && Number(m[2]) >= 1 && Number(m[2]) <= 31) return { month: month(m[1]), year: m[3], day: pad2(Number(m[2])) };
    m = t.match(/^([A-Za-z]{3,9})\.?,?\s+(\d{4})$/);
    if (m && MONTH_NAMES.includes(m[1].slice(0, 3).toLowerCase()) && year(m[2])) return { month: pad2(MONTH_NAMES.indexOf(m[1].slice(0, 3).toLowerCase()) + 1), year: m[2], day: '' };
    return null;
  }

  /** What shape a field's answer must have: 'date' (a split date), 'month', 'year', 'day' (one box of one), 'number',
   * 'email', 'tel', 'url', 'isodate' (a date input), 'yearmonth' (a month input), or '' for any text. */
  function shapeOf(f) {
    if (f.kind === 'date') return 'date';
    if (f.datebox) return 'datebox';
    if (f.monthbox) return 'monthyear'; // one text box asking MM/YYYY (placeholder "MM/YYYY")
    const part = datePart(f.question, f.hint);
    if (part) return part;
    return { number: 'number', email: 'email', tel: 'tel', url: 'url', date: 'isodate', month: 'yearmonth' }[f.type] || '';
  }

  /** Whether `value` can go in a field of this shape: a date part only ever gets a valid date part. */
  function fitsShape(shape, value) {
    const v = String(value == null ? '' : value).trim();
    if (!shape) return true;
    if (!v) return false;
    switch (shape) {
      case 'date': return !!parseDate(v);
      case 'month': return /^(0?[1-9]|1[0-2])$/.test(v) || (MONTH_NAMES.includes(v.slice(0, 3).toLowerCase()) && /^[a-z]{3,9}\.?$/i.test(v));
      case 'year': return /^(19|20)\d\d$/.test(v);
      case 'day': return /^(0?[1-9]|[12]\d|3[01])$/.test(v);
      case 'number': return /^-?\d[\d,]*(\.\d+)?$/.test(v);
      case 'email': return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v);
      case 'tel': return /^[+\d][\d\s().-]{5,}$/.test(v) && v.replace(/\D/g, '').length >= 7;
      case 'url': return /^(https?:\/\/)?[\w-]+(\.[\w-]+)+(\/\S*)?$/i.test(v);
      case 'isodate': return /^\d{4}-\d{2}-\d{2}$/.test(v);
      case 'datebox': return /^\d{4}-\d{2}-\d{2}$/.test(v) || /^\d{1,2}\/\d{1,2}\/\d{4}$/.test(v);
      case 'yearmonth': return /^\d{4}-\d{2}$/.test(v);
      case 'monthyear': return !!parseDate(v) && /^\d{1,2}\s*\/\s*\d{4}$/.test(v);
      default: return true;
    }
  }

  // --- work experience entries -----------------------------------------------------------------

  /** The work experience entry a field sits in, from the headings around it (nearest first): { n } (1 for "Work
   * Experience 1" or an entry with no number), else null. */
  // A heading that names a section of the step other than work experience. The nearest heading of a kind decides: on
  // Workday every section is a group under the step, so the step's first heading ("Work Experience") is among the
  // headings around an Education field too, farther off than its own "Education 1" (seen live: the school, degree and
  // field of study were read as work experience boxes with no answer, and left to the person).
  const OTHER_SECTION = /^(education|school|college|university|languages?|skills|websites?|social networks?|certifications?|licen[cs]es?|references?|awards?|projects?|volunteer\w*|publications?)( history)?( \d+)?$/;
  const WORK_SECTION = /\b(work|employment|professional|job) (experience|history)\b|^(experience|employment|employer|previous employer|position)( \d+)?$/;

  function workEntry(sections, hint) {
    let found = null;
    for (const s of sections || []) {
      const t = normalize(s);
      // nearer than any work heading: another section's field ("Professional Certifications & Required Documentation" too)
      if (!found && (OTHER_SECTION.test(t) || /\bcertifications?\b/.test(t))) return null;
      if (WORK_SECTION.test(t)) {
        const n = t.match(/(\d+)$/);
        if (n) return { n: Number(n[1]) }; // the heading's own number: the entry as the person sees it
        found = found || { n: 1 };
      }
    }
    // Workday's ids: workExperience-2--jobTitle. Its counter is not the entry's place on the page (it goes on after one is
    // removed or added), so the heading comes first and the id only numbers an entry whose heading has no number.
    const id = String(hint || '').match(/\bwork\s*experience\s*(\d+)\b/i);
    return id ? { n: Number(id[1]) } : found;
  }

  // --- education entries ---------------------------------------------------------------------

  /** The education entry a field sits in, from the headings around it: { n }, else null. Workday's ids number it too
   * ("education-3--schoolName"), but the heading's own number comes first (the id's counter goes on after a delete). */
  function educationEntry(sections, hint) {
    for (const s of sections || []) {
      const t = normalize(s);
      if (/^(education|school|college|university)( history)?( \d+)?$/.test(t)) return { n: Number((t.match(/(\d+)$/) || [0, 1])[1]) };
      if (WORK_SECTION.test(t)) break; // nearer than any education heading: a work entry's field
    }
    const id = String(hint || '').match(/\beducation\s*(\d+)\b/i);
    return id ? { n: Number(id[1]) } : null;
  }

  /** Which part of an education entry a question asks for: 'school', 'degree', 'field', else null (the average, the
   * years: yours to give). */
  function educationKey(question, hint) {
    const q = normalize(question);
    if (/\b(school|university|college|institution)\b/.test(q) && !/\b(country|state|city|location)\b/.test(q)) return 'school';
    if (/^degree( type| level)?$|\bdegree\b/.test(q) && !/\b(field|major)\b/.test(q)) return 'degree';
    if (/\b(field of study|major|discipline|area of study|subject)\b/.test(q)) return 'field';
    if (/\b(gpa|grade point|overall result|grade average|cumulative grade)\b/.test(q)) return 'gpa';
    const h = String(hint || '');
    if (/gradeaverage/i.test(h)) return 'gpa';
    if (/schoolname/i.test(h)) return 'school';
    if (/--degree\b|\bdegree\b/i.test(h)) return 'degree';
    if (/fieldofstudy/i.test(h)) return 'field';
    return null;
  }

  /** The option of a Degree list that is `level` ("Bachelor's", "Master's", "Doctorate"): one naming that level and no
   * "in progress" or "associate" word; the only one when several do, so a list that tells apart a "Bachelor of Arts" from
   * a "Bachelor of Science" is left to the person. -1 when none or not just one. */
  function degreeOption(level, options, degree) {
    const word = { "Bachelor's": /\bbachelor/i, "Master's": /\bmaster/i, Doctorate: /\b(doctor|ph\.?\s?d)/i }[level];
    if (!word) return -1;
    const hits = (options || []).map((o, i) => [o, i]).filter(([o]) => word.test(o) && !/\b(in progress|associate|incomplete|non[- ]?degree)\b/i.test(o));
    if (hits.length === 1) return hits[0][1];
    // several at that level ("Bachelor of Arts", "Bachelor of Science"): the one of the profile's own kind, when it names one
    const kind = degreeKind(degree);
    const mine = kind ? hits.filter(([o]) => kind.test(o)) : [];
    return mine.length === 1 ? mine[0][1] : -1;
  }

  /** What kind of degree the profile's own words name ("BS in Computer Science", "B.Sc.", "Master of Business
   * Administration"), as a test for a list entry, else null. */
  function degreeKind(degree) {
    const d = String(degree || '');
    if (/\bm\.?\s?b\.?\s?a\b|business administration/i.test(d)) return /\b(m\.?b\.?a|business administration)\b/i;
    if (/\b(b|m)\.?\s?(s|sc)\b\.?|\bscience\b/i.test(d)) return /\b(science|b\.?\s?sc?|m\.?\s?sc?)\b/i;
    if (/\b(b|m)\.?\s?a\b\.?|\barts\b/i.test(d)) return /\b(arts|b\.?\s?a|m\.?\s?a)\b/i;
    if (/\b(b|m)\.?\s?(e|eng|tech)\b\.?|\bengineering\b|\btechnology\b/i.test(d)) return /\b(engineering|technology|b\.?\s?(e|tech)|m\.?\s?(e|tech))\b/i;
    return null;
  }

  /** {value, note} for a field of an education entry, from that entry's schooling in the profile. */
  function educationValue(key, edu, f) {
    if (key === 'school') return { value: edu.school || '', note: edu.school ? '' : 'Your profile gives no school for this degree.' };
    if (key === 'field') return { value: edu.field || '', note: edu.field ? '' : 'Your profile gives no field of study for this degree.' };
    if (key === 'gpa') return { value: edu.gpa || '', note: edu.gpa ? '' : 'Your profile gives no GPA for this degree (gpa: under it in profile.yaml).' };
    // a list of options: the one at this level; a list not read yet (a button that opens it) is handed the level to match
    if (f.options && f.options.length) {
      const i = degreeOption(edu.level, f.options, edu.degree);
      if (i >= 0) return { value: f.options[i], note: '' };
      const j = optionIndex(edu.degree, f.options);
      if (j >= 0) return { value: f.options[j], note: '' };
      // none or several by their words: which one is the profile's degree is a judgement, asked of a model (POST
      // /ext/pick, background.js pickChoices); the note stands only if no model picks one
      const want = [edu.degree, edu.level && !String(edu.degree || '').includes(edu.level) ? `(${edu.level})` : ''].filter(Boolean).join(' ');
      return { value: '', pick: want || null, note: edu.level ? `No single choice in the list is a ${edu.level} degree: pick it yourself.` : 'Your profile names no degree level: pick it yourself.' };
    }
    return { value: edu.level || '', note: edu.level ? '' : 'Your profile names no degree level: pick it yourself.' };
  }

  /** Whether a field of a work, education or reference entry asks for something that is the entry's, never yours: an
   * employer's phone or website, a school's city, the year you started there. */
  function entryOwn(question, sections, hint) {
    const entry = workEntry(sections, hint) || (sections || []).some((s) =>
      /^(education|school|college|references?|emergency contact)( history)?( \d+)?$/.test(normalize(s)));
    return !!entry && /\b(address|street|city|state|province|county|country|zip|postal|phone|website|url|e ?mail|name)\b|^(from|to|start|end)( date| month| year)?$/.test(normalize(question));
  }

  /** Which part of a work experience entry a question asks for: 'title', 'company', 'location', 'current', 'start',
   * 'end', 'description', else null. `hint` (the field's name or id) settles a date's end when its label doesn't. */
  function workKey(question, hint) {
    const q = normalize(question);
    if (/\b(website|url|phone|e ?mail)\b/.test(q)) return null; // the employer's: no profile holds it
    if (/\b(currently work|currently employed|current (job|role|position|employer)|i work here|still work|present (job|employer))\b/.test(q)) return 'current';
    if (/\b(description|responsibilit\w*|duties|summary|achievements?)\b/.test(q)) return 'description';
    if (/^(from|start|start date|date from|from date|started|starting|start month)\b/.test(q)) return 'start';
    if (/^(to|end|end date|date to|to date|until|ended|ending|end month)\b/.test(q)) return 'end';
    if (/\b(job title|title|position|role|designation)\b/.test(q)) return 'title';
    if (/\b(company|employer|organi[sz]ation|business name)\b/.test(q)) return 'company';
    if (/\b(location|city|where)\b/.test(q)) return 'location';
    const h = String(hint || '');
    if (/startdate/i.test(h)) return 'start';
    if (/enddate/i.test(h)) return 'end';
    if (/currentlyworkhere/i.test(h)) return 'current';
    if (/jobtitle/i.test(h)) return 'title';
    if (/companyname/i.test(h)) return 'company';
    if (/roledescription/i.test(h)) return 'description';
    if (/\blocation\b/i.test(h)) return 'location';
    return null;
  }

  /** A month as the field takes it: "04/2023" for a split or text date, "2023-04" for a month input; '' when the
   * profile doesn't give the month (a role dated by years only), so nothing is made up. */
  function monthValue(point, f) {
    if (!point || !point.year || !point.month) return '';
    return f.type === 'month' ? `${point.year}-${point.month}` : `${point.month}/${point.year}`;
  }

  /**
   * Which role in the work history each entry on the form is: the one whose company (and title) the page already shows
   * there (a resume the site read itself), else the entry's number in the profile's order. `null` for an entry whose
   * page values name a job the profile doesn't have: nothing of another job is filled in beside them.
   */
  function entryRoles(fields, history) {
    const out = new Map();
    const shown = new Map(); // entry n -> { title, company } the page already has
    for (const f of fields) {
      const e = workEntry(f.sections, f.hint);
      if (!e) continue;
      if (!shown.has(e.n)) shown.set(e.n, { title: '', company: '' });
      const k = workKey(f.question, f.hint);
      if ((k === 'title' || k === 'company') && f.filled && f.current) shown.get(e.n)[k] = f.current;
    }
    for (const [n, s] of shown) {
      if (!s.company && !s.title) { out.set(n, history[n - 1] || null); continue; }
      const found = history.find((r) => (!s.company || sameCompany(r.company, s.company)) && (!s.title || similarity(r.title, s.title) >= 0.5));
      out.set(n, found || null);
    }
    return out;
  }

  /**
   * Which degree on file each Education entry on the form is: the one whose school the page already shows there (by
   * its name, or the list's own shorter or longer name for it), else the next degree no entry shows, in the profile's
   * order. A site may sort the entries when it saves them (seen live: the second degree came back as Education 1, so
   * the first degree's GPA would have gone beside the other school). Values are indexes into `education`: -1 for an
   * entry showing a school the profile doesn't have, null for one beyond the degrees on file.
   */
  function entrySchools(fields, education) {
    const shown = new Map(); // entry n -> the school the page shows ('' for none)
    for (const f of fields) {
      const e = f.kind !== 'date' ? educationEntry(f.sections, f.hint) : null;
      if (!e) continue;
      if (!shown.has(e.n)) shown.set(e.n, '');
      if (educationKey(f.question, f.hint) === 'school' && f.filled && f.current) shown.set(e.n, f.current);
    }
    const same = (a, b) => {
      const x = normalize(a);
      const y = normalize(b);
      return !!x && !!y && (x === y || x.startsWith(`${y} `) || y.startsWith(`${x} `) || similarity(a, b) >= 0.8);
    };
    const out = new Map();
    const used = new Set();
    for (const [n, school] of shown) {
      if (!school) continue;
      const i = education.findIndex((d, k) => !used.has(k) && same(d.school, school));
      out.set(n, i); // -1: a school the profile doesn't have
      if (i >= 0) used.add(i);
    }
    const free = education.map((_, k) => k).filter((k) => !used.has(k));
    for (const n of [...shown.keys()].sort((a, b) => a - b)) if (!out.has(n)) out.set(n, free.length ? free.shift() : null);
    return out;
  }

  // --- files the page lists as uploaded ------------------------------------------------------------------

  const FILE_EXT = '(?:pdf|docx?|rtf|txt|odt|pages)';

  /** The files an upload box's page lists as uploaded: [{ name, size }] (size in bytes, 0 when not shown) from the text
   * pieces of each row ("Resume.pdf", "91.69 KB", "Successfully Uploaded!"), as a site shows the files it holds
   * (Workday keeps them as rows: no file input holds them). */
  function uploadedFiles(rows) {
    const out = [];
    for (const pieces of rows || []) {
      let name = '';
      let size = 0;
      for (const p of pieces) {
        const n = String(p).match(new RegExp(`^\\s*(.+?\\.${FILE_EXT})(?=\\s|$)`, 'i'));
        if (n && !name) name = n[1].trim();
        const s = String(p).match(/(\d+(?:\.\d+)?)\s*(KB|MB|bytes?)\b/i);
        if (s && !size) size = Math.round(Number(s[1]) * (/^k/i.test(s[2]) ? 1024 : /^m/i.test(s[2]) ? 1048576 : 1));
      }
      if (name && !out.some((o) => o.name === name)) out.push({ name, size });
    }
    return out;
  }

  /** The listed file that is `name` (the one to attach): the same name (any case, a " (2)" copy mark aside), or the same
   * name stem with sizes that agree within 2% (a site renames an upload, or shows the size only). '' when none is. */
  function uploadedAlready(listed, name, size) {
    const bare = (n) => String(n || '').toLowerCase().replace(/\s*\(\d+\)(?=\.\w+$)/, '').trim();
    const stem = (n) => bare(n).replace(/\.\w+$/, '');
    for (const l of listed || []) {
      const item = typeof l === 'string' ? { name: l, size: 0 } : l;
      if (item.name && bare(item.name) === bare(name)) return item.name;
      if (item.name && stem(item.name) === stem(name) && size && item.size && Math.abs(item.size - size) / size < 0.02) return item.name;
    }
    return '';
  }

  const SEARCH_PICK =/\b(school|university|college|field of study|major|degree)\b/;

  /** {value, note} for a field in a work experience entry, from that entry's role. */
  function workValue(key, role, f) {
    if (key === 'title') return { value: role.title || '' };
    if (key === 'company') return { value: role.company || '' };
    // a box for the city alone takes "Golden" of "Golden, CO"
    if (key === 'location') return { value: (/^(city|town)$/.test(normalize(f.question)) ? String(role.location || '').split(',')[0] : role.location) || '', note: role.location ? '' : 'Your profile gives no place for this job.' };
    if (key === 'current') return { value: role.current ? 'Yes' : 'No' };
    // only what the profile wrote for the job: a description is never made up from its title
    if (key === 'description') return { value: String(role.description || '').trim(), note: role.description ? '' : 'Your profile has no description for this job: yours to write.' };
    if (key === 'start' || key === 'end') {
      if (key === 'end' && role.current) return { value: '', leave: true, note: 'You work here now, so it has no end date.' };
      const point = key === 'start' ? role.start : role.end;
      const value = f.kind === 'date' && (f.parts || []).includes('day') ? '' : monthValue(point, f);
      // a month is never made up: the person types it (the panel's box shows MM/year), and Fill puts it in
      const note = value ? '' : point && point.year ? `Your profile gives only the year (${point.year}) for this job: type the month here (MM/${point.year}) and press Fill.` : 'Your profile has no date for this job.';
      return { value, note, year: !value && point && point.year ? String(point.year) : '' };
    }
    return { value: '' };
  }

  // --- past answers ----------------------------------------------------------------------

  /** The earlier answer whose question reads most like `question`, or null. A sub-label (Month, Year, From) is never
   * matched, and a one-word question, a legal one and one about who you are only to the same words: "Year" is not
   * "Years", and an answer about one country's right to work says nothing of another's. `shape` (shapeOf) drops an
   * answer that can't go in the field. */
  function matchPastAnswer(question, answers, shape) {
    const q = normalize(question);
    if (!q || GENERIC.test(q) || isSecretField({ question })) return null;
    const wordForWord = tokens(question).size <= 1 || isLegal(question);
    let best = null;
    for (const a of answers || []) {
      // an older jobwatch may still send a password it saved: never offered
      if (!a || !a.question || !String(a.answer || '').trim() || isSecretField({ question: a.question })) continue;
      if (normalize(a.question) !== q && (wordForWord || isLegal(a.question) || IDENTITY.has(classify(a.question)))) continue;
      if (shape && !fitsShape(shape, String(a.answer).trim())) continue;
      const score = similarity(question, a.question);
      if (score >= SHOW_MIN && (!best || score > best.score)) best = { ...a, score };
    }
    return best;
  }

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
    const x = urlOf(a.url), y = urlOf(b.url);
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
        // where certificate files may go (certs.js documents)
        Object.assign(item, { multiple: !!f.multiple, asksCerts: !!(root.JWCerts && root.JWCerts.asksCerts(f)), onBox: [...(f.listed || []), ...(f.held || [])] });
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
        Object.assign(item, { note: got.note || '', leave: !!got.leave });
        if (got.value && fitsShape(shapeOf(f), got.value) && !(isChoice(f) && optionIndex(got.value, f.options) < 0)) Object.assign(item, { source: 'cert', value: got.value, checked: true });
        else if (got.value && isChoice(f)) item.note = `None of the choices is "${got.value}": pick it yourself.`;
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
      const school = !entry && f.kind !== 'date' ? educationEntry(f.sections, f.hint) : null;
      const ek = school ? educationKey(f.question, f.hint) : null;
      // the entry's own detail no profile field holds (a GPA, "Overall Result"): never an earlier form's answer or a
      // draft, which would make one up (seen live: a drafted "Overall Result" on a live form's Education entry)
      if (school && !ek) return Object.assign(item, { edu: school.n, note: f.required ? `Education ${school.n}: jobwatch has no answer for this on file.` : '' });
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
        if (got.value && !(isChoice(f) && optionIndex(got.value, f.options) < 0)) Object.assign(item, { source: 'education', value: got.value, checked: true });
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
      item.legal = isLegal(f.question);
      const { key, sure } = classifyField(f);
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
      // a date picker asking when you can start gets no notice period ("2 weeks"): the page would empty it
      const value = given && fitsShape(f.datebox ? 'datebox' : '', given) ? given : '';
      if (given && !value) item.note = 'A date box: pick the date yourself.';
      if (value && !(isChoice(f) && optionIndex(value, f.options) < 0)) {
        Object.assign(item, { key, source: 'details', value });
      } else if (!away && f.kind !== 'checkbox' && !(key && EEO.has(key)) && !(item.noDraft && f.kind === 'textarea')) {
        const m = matchPastAnswer(f.question, answers, shapeOf(f));
        const words = m ? String(m.answer).trim().split(/\s+/).length : 0;
        if (m && !isChoice(f) && (f.kind === 'textarea' || words > ESSAY_WORDS)) {
          // an essay written for another employer is never copied in word for word: it may name them, or hold a claim
          // since corrected. It is shown to start from, and a draft rewrites from it (jobwatch sends it as support).
          item.earlier = { answer: String(m.answer).trim(), question: m.question, company: m.company || '', title: m.title || '' };
        } else if (m && !(isChoice(f) && !pickedOptions(m.answer, f.options, f.kind === 'checkboxes').length)) {
          Object.assign(item, { source: 'past', value: String(m.answer).trim(),
            matched: { question: m.question, company: m.company || '', title: m.title || '',
              applied_at: m.applied_at || '', score: m.score } });
        }
      }
      item.checked = !f.filled && !ASK_FIRST.has(key) &&
        ((item.source === 'details' && sure) || (item.source === 'past' && !item.legal && item.matched.score >= HIGH));
      if (!item.checked && item.value && !f.filled) item.why = whyCheck(item, key, sure);
      if (item.legal && !f.filled && item.source !== 'details') item.note = away ? `Left to you: ${away}.` : legalNote(f, key, details);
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
    if (!isChoice(f)) return String(Math.round(n));
    const i = payOption(n, f.options);
    return i < 0 ? '' : f.options[i];
  }

  /** Why an answer is offered but not filled until accepted, in words for the row. */
  function whyCheck(item, key, sure) {
    if (ASK_FIRST.has(key)) return 'Pay: check the number before it goes in.';
    if (item.source === 'past' && item.legal) return `Your answer to "${item.matched.question}" on an earlier application: a legal answer, so check it before it goes in.`;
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
      return `Resume score not ready yet: scoring${Number.isNaN(since) ? '' : ` for ${elapsedLabel((nowMs - since) / 1000)}`} (often 10 minutes or more)`;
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
   * on the page and nothing Fill will put there. */
  function leftBlank(items) {
    return (items || []).filter((it) => (it.required || it.legal) && !it.filled && !it.byHand && !it.leave && !it.waiting && !(it.result && it.result.ok) && !willFill(it));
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

  // --- a finished submission -------------------------------------------------------------

  const SUCCESS = new RegExp('\\b(thank you for (applying|your application|your interest|submitting)|thanks for applying|' +
    'application (has been |was )?(successfully )?(submitted|received|sent)|(we have|weve) received your application|' +
    'received your application|successfully submitted|application complete)\\b');

  function looksSubmitted(text) {
    return SUCCESS.test(normalize(text));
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

  const JW = { citeHash, markTone,answeredOnPage,icimsNames,holdChoice,waitsForClick, holdsValue, isSecretField, readLegal, isLegal, COUNTRIES, countriesIn, legalElsewhere, isVoluntary, sentKind, sameForm, mergeSent, pickSent, nextStep, leftBlank, recordedLines, tierOf, willFill, resumeLabel, scoreLine, datePart, parseDate, shapeOf, fitsShape, workEntry, workKey, entryRoles, entrySchools, educationEntry, educationKey, degreeOption, didntTake, uploadedFiles, uploadedAlready, GENERIC, panelHome, panelBounds, elapsedLabel, coverField, pageContext, titleJob, pageNames, workdayNames, stepButton, threadName, themeChoice, textScale, TEXT_SIZES, chipLabel, payHeld, PAY_ASKED_WORDS, payOption, payValue, replyMode, pickRead, pickFill, formatThread, fingerprint, formReplaced, DETAIL_FIELDS, KEYS, YESNO, EEO, IDENTITY, ASK_FIRST, SHOW_MIN, HIGH, normalize, tokens, similarity, classify, classifyField, entryOwn,
    valueFor, optionIndex, pickedOptions, placeIndex, autoDraftable, asksOwnWords, speaksToModel, aiRule, formNoAi, unseenFrames, matchPastAnswer, buildPlan, isResume, looksSubmitted, successPhrases, newConfirmation, isSubmitLabel,oneLine,
    linkedinJobId, postingMode, listMode, listSupported, LIST_SITES, LIST_PAGES_MAX, LIST_PAGES_DEFAULT, clampListPages, checkListPages, listPagesLine, listFinishedText,importOnTab, progressIsMine, importStageText, IMPORT_RUNNING, IMPORT_HIDDEN, isOffsiteApply, isEasyApply, sameCompany, tidyText };
  if (typeof module !== 'undefined' && module.exports) module.exports = JW;
  root.JW = JW;
})(typeof globalThis !== 'undefined' ? globalThis : this);
