/* Copied from chrome-extension/page-sites.js by scripts/try_demo.py build: don't edit here. */
/** page.js's part: one object per supported system, saying how to read its title and where its labels sit. */
(function () {
  'use strict';
  const P = globalThis.JWPageParts;
  if (!P) return; // a live copy of page.js is already on this page (page-see.js)
  const JW = globalThis.JW;
  const { clean } = P; // page-see.js

  // --- one object per supported system: how to read its title and where its field labels sit --------

  const ADAPTERS = [
    { name: 'greenhouse', match: (h) => /(^|\.)greenhouse\.io$/.test(h),
      wrapper: '.field, .select, .text-input-wrapper, [class*="field-wrapper" i], [class*="question" i]',
      label: 'label, .label, [class*="label" i]',
      title: () => pick('.app-title, .job__title h1, h1.section-header, h1'),
      company: () => pick('.company-name', /^at\s+/i),
      // an Education entry (School, Degree): a block of its own under a plain "Education" line, no heading or number
      // (its ids count on after a remove), so it is numbered by its place: unnumbered, every School was read as no
      // entry's, matched to nothing, and left to the person (seen live)
      section: (el) => {
        const entry = el.closest('.education--form');
        return entry ? `Education ${[...document.querySelectorAll('.education--form')].indexOf(entry) + 1}` : '';
      } },
    { name: 'lever', match: (h) => h === 'jobs.lever.co',
      wrapper: '.application-question',
      label: '.application-label, label',
      title: () => pick('.posting-header h2, .posting-headline h2'),
      company: () => (document.title.match(/^(.+?)\s+-\s+/) || [])[1] || '' },
    { name: 'ashby', match: (h) => h === 'jobs.ashbyhq.com',
      wrapper: '.ashby-application-form-field-entry, [class*="fieldEntry" i]',
      label: '.ashby-application-form-question-title, label, [class*="label" i]',
      title: () => (document.title.match(/^(.+?)\s+@\s+/) || [])[1] || pick('h1'),
      company: () => (document.title.match(/\s+@\s+(.+)$/) || [])[1] || '' },
    // Breezy: the job in the hero banner, the company in the header's brand; no wrapper, its labels read the plain way
    { name: 'breezy', match: (h) => /(^|\.)breezy\.hr$/.test(h),
      title: () => pick('.banner h1, .hero h1'),
      company: () => pick('.brand h1, a.brand') },
    // Workday: a dash in the job title is a team, so neither name is split off the title (JW.workdayNames)
    { name: 'workday', match: (h) => /(^|\.)myworkday(jobs|site)\.com$/.test(h), names: () => JW.workdayNames(location.href,
      pick('[data-automation-id="jobPostingHeader"]'), clean(document.title),
      (document.querySelector('meta[property="og:site_name"]') || {}).content || '') },
    // Paylocity: the page's title is "<company> - <job> Application", and the job's own dashes would split it wrong
    { name: 'paylocity', match: (h) => h === 'recruiting.paylocity.com',
      title: () => pick('.job-apply-title, .job-preview-title'),
      company: () => pick('#LayoutLogoName') || (document.title.match(/^(.+?)\s+-\s+/) || [])[1] || '' },
    { name: 'icims', match: (h) => /(^|\.)icims\.com$/.test(h), names: () => JW.icimsNames(location.href) },
  ];
  const adapter = () => ADAPTERS.find((a) => a.match(location.hostname)) || {};

  function pick(selector, strip) {
    const el = document.querySelector(selector);
    const t = el ? clean(el.textContent) : '';
    return strip ? t.replace(strip, '') : t;
  }

  /** The title in the page's schema.org JobPosting (JSON-LD), when it carries exactly one. */
  function postingTitle() {
    const titles = new Set();
    const walk = (x) => {
      if (Array.isArray(x)) x.forEach(walk);
      else if (x && typeof x === 'object') {
        if ([].concat(x['@type']).includes('JobPosting') && x.title) titles.add(clean(String(x.title)));
        walk(x['@graph']);
      }
    };
    for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
      try { walk(JSON.parse(s.textContent)); } catch { /* not JSON */ }
    }
    return titles.size === 1 ? [...titles][0] : '';
  }

  /** The most specific heading: the first h1 that isn't just a section's name ("Jobs"). */
  function headingTitle() {
    return JW.chooseTitle([...document.querySelectorAll('h1')].map((h) => clean(h.textContent)));
  }

  function info() {
    const a = adapter();
    const named = a.names && a.names();
    if (named) return { system: a.name, ...named };
    const og = (p) => (document.querySelector(`meta[property="${p}"]`) || {}).content || '';
    let title = (a.title && a.title()) || '';
    let company = (a.company && a.company()) || '';
    // the posting's own title, best source first: its JobPosting markup, then og:title, then the most specific h1; the
    // page's own title ("Jobs - Initech") is last, and a section name in any of them ("Jobs", "Careers") is no title
    const og0 = clean(og('og:title'));
    const named0 = JW.pageNames(og0, og('og:site_name'), false);
    title = JW.chooseTitle([title, postingTitle(), named0.title, og0 && !/\s[-|–]\s/.test(og0) ? og0 : '', headingTitle()]);
    // og:title is often the job title alone (Greenhouse's new boards); the page's own title names the company
    // an og:title's "Engineer - Payments" is a team, never the company: only the page's own title may be guessed from
    for (const [pageTitle, guess] of [[clean(og('og:title')), false], [clean(document.title), true]]) {
      if (title && company) break;
      const named = JW.pageNames(pageTitle, og('og:site_name'), guess);
      title = title || named.title;
      company = company || named.company;
    }
    company = company || clean(og('og:site_name'));
    return { system: a.name || 'other', title, company };
  }

  Object.assign(P, { adapter, info });
})();
