/**
 * Service worker half of "Read this profile" (profile-read.js is the page half): the LinkedIn profile open in the
 * person's own tab is read there, with the access the toolbar click gave that tab (activeTab, as Read posting reads a
 * job), and its name, headline and Experience text go to their own jobwatch (POST /ext/interviewer-profile), which works
 * out what the person does for the interview rounds that name them. jobwatch itself never opens LinkedIn, and no new
 * permission or site access is asked for.
 */
import { api } from './lib.js';

/** Read the profile in this tab and give it to jobwatch: its answer says what they do and which applications kept it. */
export async function readProfile(tabId, settings, Expected) {
  let page;
  try {
    await chrome.scripting.executeScript({ target: { tabId }, files: ['profile-read.js'] });
    const [r] = await chrome.scripting.executeScript({ target: { tabId }, func: () => (globalThis.JWProfile ? globalThis.JWProfile.read() : null) });
    page = r && r.result;
  } catch {
    throw new Expected('This tab changed since the panel opened: click the jobwatch icon on it again, then Read this profile.');
  }
  if (!page) throw new Expected("This page couldn't be read: reload it and try again.");
  if (page.error) throw new Expected(page.error);
  if (!page.name) throw new Expected("The profile's name isn't on the page yet: wait for it to load and try again.");
  const r = await api('/ext/interviewer-profile', { method: 'POST', body: page, settings });
  return { ...r, link: `${settings.serverUrl}/` };
}
