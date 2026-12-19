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
      // "springfield co" reads "Springfield, Colorado, United States" on the page: city plus the state, either way written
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


  const JW = { isSecretField, readLegal, isLegal, COUNTRIES, countriesIn, legalElsewhere, PAY_ASKED_WORDS, PAY_ASKED,
    DETAIL_FIELDS, KEYS, YESNO, EEO, IDENTITY, LEGAL_KEYS, ASK_FIRST, SHOW_MIN, HIGH, normalize, tokens, similarity, classify,
    classifyField, veteranChoice, valueFor, isPhoneCode, nationalPhone, optionIndex };
  root.JW = JW;
  // The rest of JW is in the parts, each adding to this object: loaded after this file in this order wherever logic.js
  // is (background.js PAGE_SCRIPTS and LOGIC_SCRIPTS, manifest.json, sidepanel.html, options.html). Node gets them here.
  const PARTS = ['logic-entries.js', 'logic-match.js', 'logic-rows.js', 'logic-plan.js', 'logic-pages.js'];
  if (typeof module !== 'undefined' && module.exports) {
    for (const part of PARTS) require(`./${part}`);
    module.exports = JW;
  }
})(typeof globalThis !== 'undefined' ? globalThis : this);
