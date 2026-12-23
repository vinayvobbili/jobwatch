/* Copied from chrome-extension/logic-entries.js by scripts/try_demo.py build: don't edit here. */
/** Dates and answer shapes, work and education entries, uploaded files, and past answers. Part of logic.js's `JW`. */
(function (root) {
  'use strict';
  const JW = root.JW;
  const { classify, IDENTITY, isLegal, isSecretField, normalize, optionIndex, SHOW_MIN, similarity, tokens } = JW;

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

  /** A date with a day ({month, year, day}) written the way a box's own format reads ("DD MMM YYYY", "MM/DD/YYYY",
   * "yyyy-mm-dd"), the way a US form reads when it has none. '' for a date with no day: a day is never made up. */
  function formatDate(d, format) {
    if (!d || !d.month || !d.year || !d.day) return '';
    const fmt = /y{2,4}/i.test(format || '') && /d{1,2}/i.test(format || '') ? String(format) : 'MM/DD/YYYY';
    const words = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
    return fmt.replace(/yyyy|yy|mmmm|mmm|mm|dd|m|d/gi, (t) => {
      switch (t.toLowerCase()) {
        case 'yyyy': return d.year;
        case 'yy': return d.year.slice(2);
        case 'mmmm': return words[Number(d.month) - 1];
        case 'mmm': return words[Number(d.month) - 1].slice(0, 3);
        case 'mm': return d.month;
        case 'm': return String(Number(d.month));
        case 'dd': return d.day;
        default: return String(Number(d.day));
      }
    });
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

  /** 'start' or 'end' for an education entry's From / To (Actual or Expected) box, else null. */
  function educationDateKey(question) {
    const q = normalize(question);
    if (/^(from|start|start date|start year|date from|from date|from year|started|attended from)\b/.test(q)) return 'start';
    if (/^(to|end|end date|end year|date to|to date|to year|ended|graduation( date| year)?|year (of )?graduat\w*)\b/.test(q)) return 'end';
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
    if (key === 'start' || key === 'end') {
      const year = String((key === 'start' ? edu.start_year : edu.end_year || edu.year) || '');
      // only a year is on file: a box that also wants a month is the person's (a month is never made up)
      if (year && (f.parts || []).some((p) => p !== 'year')) return { value: '', note: `Your profile gives only the year (${year}) for this degree: yours to type with its month.` };
      return { value: year, note: year ? '' : `Your profile gives no ${key === 'start' ? 'start' : 'end'} year for this degree (${key}_year: under it in profile.yaml).` };
    }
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
      const found = history.find((r) => (!s.company || JW.sameCompany(r.company, s.company)) && (!s.title || similarity(r.title, s.title) >= 0.5));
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
    const levels = new Map(); // entry n -> the degree the page shows chosen
    for (const f of fields) {
      const e = f.kind !== 'date' ? educationEntry(f.sections, f.hint) : null;
      if (!e) continue;
      if (!shown.has(e.n)) shown.set(e.n, '');
      const key = educationKey(f.question, f.hint);
      if (key === 'school' && f.filled && f.current) shown.set(e.n, f.current);
      if (key === 'degree' && f.filled && f.current) levels.set(e.n, f.current);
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
    // an entry with no school yet whose Degree is chosen (by the person, or an earlier Fill) is the degree on file at
    // that level, so its School gets that degree's school, never the other one's
    for (const [n, level] of levels) {
      if (out.has(n)) continue;
      const hits = education.map((d, k) => k).filter((k) => !used.has(k) && degreeOption(education[k].level, [level], education[k].degree) === 0);
      if (hits.length === 1) { out.set(n, hits[0]); used.add(hits[0]); }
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

  /** The entry of a searched list (a School dropdown's results) that is `want`: the one that says it exactly (case,
   * marks, "&" for "and" and a leading "The" aside), else the only one that starts with it as whole words ("Globex
   * University - Springfield" for "Globex University"), else the only one holding all its words in order. -1 when
   * none, or several at the first test that finds any: which one is a judgement, never a guess. */
  function listedIndex(texts, want) {
    const n = (s) => normalize(String(s || '').replace(/&/g, ' and ')).replace(/^the /, '');
    const w = n(want);
    if (!w) return -1;
    const all = (texts || []).map(n);
    for (const test of [(t) => t === w, (t) => t.startsWith(`${w} `), (t) => ` ${t} `.includes(` ${w} `)]) {
      const hits = all.map((t, i) => (test(t) ? i : -1)).filter((i) => i >= 0);
      if (hits.length) return hits.length === 1 ? hits[0] : -1;
    }
    return -1;
  }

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
  // --- "have you ever worked for this company?" ----------------------------------------------------

  const WORKED_FOR = /\b(?:employed|worked|working|employee|contractor|consultant|intern)\b/;
  // about someone else, or the government, or a referral: no answer of the person's own work history
  const NOT_MINE = /\b(?:relative|relatives|family|spouse|partner|friend|friends|member|referred|referral|know|anyone|someone|related|parent|sibling|child|government|federal|public official|military)\b/;
  const COMPANY_SUFFIX = /\b(?:inc|incorporated|llc|ltd|limited|corp|corporation|co|company|group|holdings|plc|gmbh|the)\b/g;
  const bare = (name) => normalize(name).replace(COMPANY_SUFFIX, ' ').replace(/\s+/g, ' ').trim();

  /** A yes or no question asking whether you have worked for this job's company ("Have you ever been employed by
   * Initech?", "Are you a current or former employee of Initech?"): { value: 'No' } when the profile's roles name no such
   * employer, { left } (to answer yourself) when one does, null when the question isn't that or the company is not
   * known. The company comes from the page's job, never from a list. */
  function priorEmployer(question, company, history) {
    const q = normalize(question);
    const name = bare(company);
    if (!name || !WORKED_FOR.test(q) || NOT_MINE.test(q) || !/\b(?:ever|previously|formerly|former|current|currently|prior|before|past|been)\b/.test(q)) return null;
    const first = name.split(' ')[0];
    const asked = ` ${q} `.includes(` ${name} `) || (first.length >= 4 && ` ${q} `.includes(` ${first} `)) ||
      /\b(?:us|our (?:company|organi[sz]ation)|this (?:company|organi[sz]ation)|the company)\b/.test(q);
    if (!asked) return null;
    const listed = (history || []).some((r) => { const n = bare(r.company); return !!n && (n === name || n.split(' ')[0] === first); });
    return listed ? { left: `Your profile lists ${company} as an employer: this one is yours to answer.` } : { value: 'No' };
  }

  Object.assign(JW, { datePart, parseDate, formatDate, priorEmployer, GENERIC, shapeOf, fitsShape, workEntry, educationEntry, educationKey, educationDateKey, degreeOption,
    educationValue, entryOwn, workKey, entryRoles, entrySchools, uploadedFiles, uploadedAlready, SEARCH_PICK, listedIndex, workValue,
    matchPastAnswer });
})(typeof globalThis !== 'undefined' ? globalThis : this);
