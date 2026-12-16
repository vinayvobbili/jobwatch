/* Copied from chrome-extension/panel-profile.js by scripts/try_demo.py build: don't edit here. */
/**
 * The side panel's "Read this profile" (Interviews group): on someone's LinkedIn profile, the person's own jobwatch is
 * told what they do (profile-keep.js reads the tab), for the interview rounds that name them. sidepanel.js draws the
 * tile and calls `result` with jobwatch's answer.
 */
globalThis.JWProfilePanel = (() => {
  /** A LinkedIn profile, where the tile is lit. */
  const isProfile = (url) => /^https:\/\/www\.linkedin\.com\/in\/[^/]+/.test(String(url || ''));

  /** What jobwatch kept: their title and kind, the applications whose rounds name them, and a link to jobwatch. */
  function result(r, h) {
    const kept = r.matched || [];
    return h('div', { class: 'empty done' },
      h('div', { class: kept.length ? 'msg good' : 'msg', id: 'profile-said', textContent: r.message || '' }),
      kept.map((m) => h('div', { class: 'msg small', textContent: `${m.company}: ${m.title}` })),
      kept.length ? h('a', { class: 'go linkbtn', href: r.link, target: '_blank', rel: 'noopener', textContent: 'See it in jobwatch' }) : null);
  }

  return { isProfile, result };
})();
