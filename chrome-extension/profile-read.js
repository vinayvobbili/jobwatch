/**
 * Put into the LinkedIn profile tab by profile-keep.js when the person presses "Read this profile" in the side panel
 * (with the access the toolbar click gave that tab, activeTab, as Read posting is): nothing of it runs otherwise. It
 * gives back the name, the headline and the Experience part's text; profile-keep.js sends them to the person's own
 * jobwatch (/ext/interviewer-profile), which keeps only the title and what it makes the person (recruiter, hiring
 * manager...) for the interview rounds that name them. Nothing is sent anywhere else.
 */
(() => {
  if (globalThis.JWProfile) return; // put in again by a second press
  const MAX_TEXT = 60000;
  const clean = (s) => String(s || '').replace(/\s+/g, ' ').trim();

  /** The person's name: the page's heading, or (on the Experience page, whose heading is "Experience") the title's. */
  function nameOf() {
    const h1 = clean(document.querySelector('main h1') && document.querySelector('main h1').textContent);
    if (h1 && !/^experience$/i.test(h1)) return h1;
    const parts = document.title.split('|').map(clean).filter((p) => p && !/^(linkedin|experience)$/i.test(p));
    return parts[0] || '';
  }

  /** The line under the name: "Talent Acquisition Advisor at Globex". */
  function headlineOf() {
    const h1 = document.querySelector('main h1');
    const card = h1 && (h1.closest('section') || h1.parentElement);
    const line = card && card.querySelector('.text-body-medium');
    return clean(line && line.textContent);
  }

  /** The Experience part's text, as profile.py reads it: its own section on the profile, or the whole Experience page. */
  function experienceOf() {
    const anchor = document.getElementById('experience');
    const section = anchor && anchor.closest('section');
    const main = section || document.querySelector('main');
    return String((main && main.innerText) || '').slice(0, MAX_TEXT);
  }

  function read() {
    if (location.hostname !== 'www.linkedin.com' || !/^\/in\/[^/]+/.test(location.pathname)) {
      return { error: 'Open their LinkedIn profile (linkedin.com/in/...) in this tab first.' };
    }
    return { name: nameOf(), headline: headlineOf(), text: experienceOf(), url: location.origin + location.pathname };
  }

  globalThis.JWProfile = { read };
})();
