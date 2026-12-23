# Chrome Web Store Listing: jobwatch: Application Filler

> Last Updated: 2026-12-16

Live: https://chromewebstore.google.com/detail/jobwatch-application-fill/abackmpdpfflgiaccgfkababjplgolfi
(item ID `abackmpdpfflgiaccgfkababjplgolfi`; **published: 0.15.1**, approved and live 2026-12-06)

**In review: 0.15.3** (`dist/jobwatch-extension-0.15.3.zip`): 0.15.1 plus "What's new (0.15.3)" below, with no new
permission, host permission, content script or data type. 0.15.2 was a build on branch `ext-0.15.2` (0.15.1 plus two
security fixes, which 0.15.3 carries) and was never submitted, so the number is not used again.

**Next: 0.17.0** (`dist/jobwatch-extension-0.17.0.zip`, built with `tools/package.py`, prepared 2026-12-16): everything
since 0.15.3; the manifest is already 0.17.0 (matches the jobwatch package). **Permissions, host permissions, content
script matches and data types are unchanged from 0.15.3.** Dashboard text that changes: the detailed description (the
Read this profile line, written in "Store Listing" above), the scripting justification, the "Why" under data types and
the privacy policy (`PRIVACY.md`, "LinkedIn profile"); all already edited in this file. The paste text for the
dashboard is "What's new (0.17.0)" below. 0.16.0 was never submitted.

**Which jobwatch it needs:** it works with the jobwatch released on PyPI (checked 2026-12-10 against 0.15.1 with
`tools/released_check.py`; run it before every submission). Suggested choices and short facts, source links on a "From
you" tag, the pay figure from a posting's range and the cover letter as a PDF appear only with a newer jobwatch.

Everything the [Developer Dashboard](https://chrome.google.com/webstore/devconsole) asks for, in the order it asks.
This file is for the developer and is not packaged (`tools/package.py` leaves out `.md` files). Build the upload and
the images first:

```bash
python chrome-extension/tools/package.py        # dist/jobwatch-extension-<version>.zip
python chrome-extension/tools/store_assets.py   # dist/store/: screenshots, promo tiles, icon
python chrome-extension/tools/released_check.py # the extension still works with the jobwatch released on PyPI
```

## Store Listing

**Extension Name**

jobwatch: Application Filler

**Short Description**

Fills job application forms from your details and your earlier answers. You review every field, and you submit!

(Comes from `manifest.json` "description"; it is under 132 characters.)

**Detailed Description**

Fill job applications from your own details and earlier answers in one press, and check every field before you send it. jobwatch fills it in. You review and you submit!

jobwatch for Chrome is the browser half of jobwatch, a free, open-source job search tracker that runs on your own computer. Open an application, click the jobwatch icon and press Fill this application: it fills what it is sure of, and Chrome's side panel shows each field marked with where the value came from, and what is left for you.

It needs the jobwatch app on the same computer: install it (https://github.com/vinayvobbili/jobwatch) and run `jobwatch`, or install its Claude Desktop extension and say "open jobwatch" in Claude. Without it the extension does nothing.

How it works
• Click the jobwatch icon on an application page, then Fill this application.
• Each field is a row with a badge: Your details (name, email, phone, links, work authorization), Past answer (an answer you gave on an earlier application, with the question and company it came from), Draft (written by jobwatch for a question nothing matched) or Resume (the file jobwatch keeps for that job).
• A suggested answer goes into its empty field with a small tag on the form: "From you" when something in your resume, stories or past answers backs it, "Check" when nothing quoted does. Hover it to see why, then Looks right or Undo. A desired-pay box can get a figure worked out from the posting's range and your target. Suggestions are off until you turn them on, and "Wait for my click" keeps pay (and, if you tick it, self-identification) off the page until you press Put in form. Some of this needs an up-to-date jobwatch.
• That one press reads the form and fills the sure answers and the resume. One line at the top says what was filled, what is suggested to check and what needs you, each a press away on the form, and Next says what is left before the page's own button; every row sits under Details. Matches to check say why and wait for you to press Use; typing an answer includes it, and Fill puts in what you add. Skip any row, with Undo.
• Work authorization and sponsorship questions are answered only when their wording is plain. One asked another way round, or two questions in one, is left blank and listed as yours to answer, with any required question still empty.
• The Resume/CV card attaches the resume tailored for that job, or has your jobwatch build one and attaches it when ready (one labeled Auto draft waits for you), and shows its keyword score and resume score before you apply. Open it to read it, swap it or remove it.
• Review the form and submit it! The only button the extension presses is Add Another, to add list entries (one press per role in your profile that a Work Experience list lacks, at most 10, and you can turn it off in the options page). Save, Continue, Next and Submit are yours.
• When you press the form's own Submit, jobwatch keeps the answers as they stood (your edits included) in that job's application package, and the panel says so. That alone never marks the job applied: only a confirmation page does. Your jobwatch then records the application with the resume and cover letter you attached, and the panel says what was recorded. Your answers are kept for the next form and for interview prep.
• An answer you type or choose yourself in a field the extension left to you is kept with the application a moment after you leave the box, so the next form's same question is offered from it. It goes only to your own jobwatch, never a password, a private number, a date of birth or a self-identification question, and Settings > "Remember what I type by hand" (on by default) turns it off.
• On a LinkedIn job, press Open the company's posting and the extension presses LinkedIn's Apply button for you, so the company's own page opens. jobwatch reads the posting there. On a company page it can't read, press Save this posting to jobwatch.
• On a LinkedIn, Indeed, Ladders or MyGreenhouse list of jobs, press Read the jobs on this list to send the list's job cards to your jobwatch. While you browse LinkedIn and Indeed, the job cards you see are also noted on your computer (not on Ladders or MyGreenhouse), and nothing leaves it until you press Import. A checkbox in the side panel turns this off.
• On MyGreenhouse's Applications page, the same button sends your applications (job title, company, status and how long ago you applied) to your jobwatch, which shows which ones it is missing or has under another status. Adding the missing ones to jobwatch as applied is a separate button you press.
• When your jobwatch holds a LinkedIn or Indeed job with no posting text, its Read posting button opens that job in a tab behind the one you are on. The extension reads the job's description there (on LinkedIn also the pay shown above it and how long ago it was posted), gives it to your jobwatch and closes the tab. It reads only a page your own jobwatch opened.
• On a LinkedIn conversation with a recruiter, press Draft reply to this conversation. The extension reads that one open conversation and gives it to your jobwatch, which writes a draft with the model on your computer. The panel shows the draft, warnings and what to check, and says where it was written. Put in the message box types it into LinkedIn's box. You read it, and you send it!
• On the LinkedIn profile of someone who will interview you, press Read this profile (side panel, Interviews). Your jobwatch learns their current title and what it makes them (recruiter, hiring manager, peer or executive) for the interview rounds that name them. It reads that one tab only when you press the button, and keeps the title, not the page.
• On a job's page, press ATS check to see which of the posting's keywords the resume jobwatch keeps for that job doesn't show (checked by jobwatch on your computer, with no model, and nothing is changed). Press Cover letter to have jobwatch draft one with the model on your computer and keep it with the job. The panel shows the letter to edit and copy. Fill the cover letter box puts it in the form's own cover letter box only if that box is empty (Replace is a second, separate press), and Submit stays yours. Where the form takes the letter as a file, Attach as a PDF does that instead (with an up-to-date jobwatch).

Works with
• Greenhouse, Lever and Ashby application forms, including a Greenhouse form embedded in a company's own page.
• Other single-page application forms, on a best-effort basis.
• LinkedIn, Indeed, Ladders and MyGreenhouse lists of jobs, and MyGreenhouse's Applications page.
• Fields another tool (Chrome autofill, a password manager) already filled are left alone, and nothing is written into a field the page hides from you.

Privacy
• On application forms it reads only the tab where you click the icon, and only when you press Fill this application.
• Page content, your answers and, after you submit, a copy of the resume and cover letter you attached go only to the jobwatch on your own computer (127.0.0.1). The authors run no server and receive nothing.
• A draft is written by the model you chose in jobwatch's settings: one on your own computer, or a cloud API you set up with your own key.
• On LinkedIn, Indeed, Ladders and MyGreenhouse it reads only the job cards of a list (job number, title, company, place, pay, how long ago it was posted, and on Ladders the job's page address), and on a LinkedIn job page only the address. On MyGreenhouse's Applications page it reads only each application's card (title, company, status, how long ago). It reads Ladders and MyGreenhouse only on the tab where you click the icon. It presses LinkedIn's Apply button only when you ask, and never Easy Apply or Submit.
• Only when you press Draft reply, it reads the one LinkedIn conversation that is open (the messages already on screen, no scrolling, no other conversation) and gives it to your jobwatch. It never presses Send. If you set jobwatch to use a cloud model for replies, jobwatch (not the extension) sends the conversation to it, and the panel says so.
• When you press Fill this application, ATS check or Cover letter, the extension sends your jobwatch the page's address and the company and job title the page shows, so it can tell which job you mean. It reads nothing else for them; the page's fields are looked at for a cover letter box only to offer to fill it, and nothing from them is kept or sent.
• No analytics, tracking or advertising.

Support: https://github.com/vinayvobbili/jobwatch/issues

**Category**

Productivity › Workflow & Planning

**Single Purpose** (the dashboard wording is in "Paste blocks for 0.13.0" below)

Connect the user's browser to their own local jobwatch app for job applications: fill application forms with the user's details and earlier answers after they review each field, and send the jobs on a LinkedIn, Indeed, Ladders or MyGreenhouse list (and MyGreenhouse's applications) they have open to that app.

**Primary Language**

English

## Graphics & Assets

| Asset | Dimensions | Status | Filename |
|-------|-----------|--------|----------|
| Store Icon | 128×128 PNG | ✅ Ready | `dist/store/icon128.png` |
| Screenshot 1 (on-form suggestions) | 1280×800 | ✅ Ready | `dist/store/screenshot-1-on-form.png` |
| Screenshot 2 (a tag's why) | 1280×800 | ✅ Ready | `dist/store/screenshot-2-why.png` |
| Screenshot 3 (Looks right / Undo) | 1280×800 | ✅ Ready | `dist/store/screenshot-3-check.png` |
| Screenshot 4 | 1280×800 | ✅ Ready | `dist/store/screenshot-4-pairing.png` |
| Screenshot 5 (list import) | 1280×800 | ✅ Ready | `dist/store/screenshot-5-list-import.png` |
| Screenshot 6 (import result) | 1280×800 | ✅ Ready | `dist/store/screenshot-6-imported.png` |
| Small Promo Tile | 440×280 | ✅ Ready | `dist/store/promo-small.png` |
| Marquee Promo Tile (optional, shown only if the store features the item) | 1400×560 | ✅ Ready | `dist/store/promo-marquee.png` |

YouTube promo (1:42, "Your job hunt shouldn't be a full-time job | jobwatch Chrome extension"): https://youtu.be/BdyNR44Nl8k

On-form suggestions video (new, 2026-12-07, refilmed 12-08 night for the one-press flow; not uploaded): `dist/store/jobwatch-on-form-suggestions.mp4`,
about 90 s, 1920×1200, filmed from a real Chrome window with the unpacked extension and its real side panel on the
made-up demo form (`demo/suggest.html`: Jordan Rivera, Initech, a posted $150K to $190K): the panel's one button, Fill
this application, puts in the sure answers and tags the rest "From you" or "Check"; Wait for my click as it comes (pay
waits for Put in form), the essay drafted close up, a tag's why, a green tag's source link opening the cited story on
jobwatch's page (made-up demo, since 12-10; not yet refilmed), Looks right / Undo, and the one question left to the person, which
leaves "Need you" once answered on the page; then the job's "What you sent" afterwards (the demo's
jobwatch page). The earlier cut is kept beside it as `*.old.*`. Then "Your edits teach the next draft": a drafted short answer changed before Submit, and a later
made-up application (`demo/suggest-next.html`, Globex) whose draft comes from that version, its tag naming the earlier
answer (headless close-ups; the fake jobwatch's `draft_rules` stands in for the model). Screenshots 1 to 3 untick Wait for my click's Pay, so the figure shows on the form. Make it with
`chrome-extension/tools/record-suggestions-video` when nobody is using the Mac (it opens a visible window and films the
screen; about 2 minutes of filming, then rendering). `python chrome-extension/tools/suggest_video.py rehearse` plays the
same story headless and writes a preview from stills. A candidate for the listing's YouTube promo once uploaded.

All images were regenerated 2026-12-10 from 0.15.3 with `tools/store_assets.py` (headless; screenshots 1 to 3 from a real
Chromium with the real side panel). Upload them with 0.15.3, replacing the listing's older ones. The store takes at most
five screenshots: upload 1, 2, 3, 5 and 6, and drop 4 (pairing). All data in the images is made up (the demo server's
Jordan Rivera and Initech). The listing's promo video is unchanged.

The toolbar icons (`icons/icon16.png` to `icon128.png`) are Pip too, drawn by `python chrome-extension/tools/make_icons.py`;
check them at 16px with `tools/icon_sheet.py`.

### Screenshot Notes

1. After Fill: the sure answers in the form, and jobwatch's suggestions (pay, an essay, two choices) in it too, each
   outlined and tagged "✓ From you" (green) or "! Check" (orange) beside its field; the slim panel's one line ("N filled, N suggested
   to check, N need you") on the right.
2. Hovering the pay figure's tag: "The posting's range is $150K to $190K, so I chose the midpoint, $170K, which is
   within your target." (made-up figures).
3. Looks right and Undo on the tags; the panel's Details with each row's reason, the pay floor named only there.
4. The pairing step on the options page (server address and token).
5. (0.10.0) A LinkedIn list of made-up jobs (Initech, Globex, Umbrella), with Read the jobs on this list, the pages
   setting, the passive-mode checkbox and "Read the 8 jobs seen while browsing".
6. (0.10.0) What the import did: jobs seen and coverage.

Regenerate with `python chrome-extension/tools/store_assets.py`. The demo list page is `demo/linkedin-jobs.html`.

Optional extra shots of the redesigned side panel (not in the 1280×800 set; the lead card is not shown in 1 to 6): the panel
leading with the page it is on. Capture them with `python chrome-extension/tools/panel_states.py --out DIR`, which makes
`panel-<form|thread|list|posting|idle>-<light|dark>-narrow.png`, the wide list panel, the not-paired state and the
settings page. Suggested store shots, composed with `store_assets.compose` beside the page: (a) the application-form
lead card with the Apply / Messages / Jobs tiles, (b) the LinkedIn conversation card with Draft reply, (c) the job-list
card with Pages to read, Note jobs while I browse and the seen-while-browsing badge, (d) the dark theme. All data is made
up (Jordan Rivera, Initech, Dana Whitfield).

## Paste blocks for 0.17.0

The blocks for 0.16.0 are the ones 0.15.3 was submitted with: the manifest moved with the jobwatch release, nothing else.

0.15.3 changes no dashboard text block or image: it is 0.15.1 plus one fix ("What's new (0.15.3)"), with no new
permission, host permission, content script or data type.

0.15.0 changes no dashboard text block or image: it is 0.14.4 plus one fix ("What's new (0.15.0)"), with no new
permission, host permission, content script or data type. It makes the existing words true: a job page is read only
when the user's own jobwatch opened it.

0.14.4 changes no dashboard text block: it is 0.14.3 plus Pip, jobwatch's mascot ("What's new (0.14.4)"), with no new
permission, host permission, content script or data type. What changes in the dashboard is the images: the store icon,
the screenshots and the promo tiles.

0.14.3 asks for no new permission, host permission or content script, and ticks no new data type. On a job page it
already reads (Read posting and the opt-in automatic reading), it now also sends the user's own jobwatch two lines the
page shows above the description: the pay LinkedIn shows and how long ago the job was posted. Changed blocks: the
detailed description (the Read posting line), the content-script justification, the "Why" under data types, the Website
content row, and the privacy policy. See "What's new (0.14.3)".

0.14.2 asks for no new permission, host permission or content script, and ticks no new data type. It sends the user's own
jobwatch more of what the user just submitted: every answered question (contact details included; never the voluntary
self-identification ones), a cover letter typed into the form, and a copy of the resume and cover letter files attached on
it. Changed blocks: the detailed description (two lines and the first privacy line), the `storage` justification, the
Personally identifiable information and Website content rows, and the privacy policy. See "What's new (0.14.2)".

0.14.1 changes no dashboard block: it is 0.14.0 plus a security fix, with no new permission, host permission, content
script or data type, and one paragraph more in the privacy policy ("What it never reads"). See "What's new (0.14.1)".

0.14.0 changes no permission block: it is 0.13.8 plus the review without checkboxes and the Resume/CV card ("What's new
(0.14.0)"). The resume it attaches, builds and scores comes from and stays with the user's own jobwatch (new local
endpoint `POST /ext/resume-score`), so no data type, permission, host permission or content script changes. The listing's
"How it works" gains two lines (above), and the Fill selected wording in the sidePanel justification reads "the Fill
button".

0.13.8 changes no dashboard block: it is 0.13.7 plus Workday's split dates and work experience entries ("What's new
(0.13.8)"), filled from what the user's own jobwatch already sends, with no new permission, host permission or content script.

0.13.7 changes no dashboard block either: it is 0.13.6 plus a fix for the scripts a reload or update leaves on open pages and an
Indeed posting's header pay ("What's new (0.13.7)"), with no new permission, host permission or content script, so the blocks
below stand as they are for it.

0.13.6 changes no dashboard block either: it is 0.13.5 plus removed postings and a stop's list of pages ("What's new
(0.13.6)"), with no new permission, host permission or content script.

0.13.5 adds **MyGreenhouse** (my.greenhouse.io: its job lists, "Recommended jobs", and its Applications page) to Read the jobs on
this list. It is read through `activeTab` on the tab where the user clicked the icon, exactly like Ladders: **no new permission,
no host permission, no content script** (a test guards that `greenhouse` is not in the manifest). Changed blocks: the host
box (its Ladders paragraph now names MyGreenhouse; still under 1,000 characters), Single purpose (below), activeTab, scripting and
tabs (below), the Website content row, the test instructions (step 8) and the privacy policy. The Applications page is read-only on
the site: the extension scrolls the list to load its cards and reads each card's title, company, status and "applied" age; the
user's jobwatch compares them with its own records, and **adds the missing ones as applied only when the user presses a separate
button** in the panel (`POST /ext/add-applications` on the user's own jobwatch; the day applied is worked out from the page's
"Last week" and so on, and noted as approximate).

One block per dashboard field (Privacy practices tab; the Package tab has no What's new field). Checked against `manifest.json`,
`passive.js`, `read-posting.js`, `page-bridge.js`, `auto-read.js`, `auto-reader.js`, `job-lists.js`, `reply.js`, `background.js`
and `sidepanel.js` on 2026-12-01 (`read-posting.js`, `auto-read.js`, `auto-reader.js`, `page-bridge.js` and `background.js` again
for 0.13.6, and with `passive.js`, `page.js` and `job-lists.js` for 0.13.7, on 2026-12-03; `page.js`, `logic.js` and
`background.js` for 0.13.8, and with `sidepanel.js` for 0.14.0, on 2026-12-04). What is submitted is exactly
`dist/jobwatch-extension-0.14.4.zip`
(`python chrome-extension/tools/package.py`; `logic.js` and `page.js` again for 0.14.1, with `background.js` and
`sidepanel.js` for 0.14.2, `read-posting.js`, `auto-reader.js` and `background.js` for 0.14.3, and `background.js`,
`sidepanel.js`, `options.js`, `look.js` and the new `pip.js` for 0.14.4). **Order of submissions:** 0.13.0 is published;
0.13.1 to 0.14.3 were never submitted and 0.14.4 carries all of them, so these blocks are the full set for the dashboard.
Their changes from the published 0.13.0 include 0.13.2's two permissions, `alarms` and `idle`. The developer's manual-test
checklists are after the blocks.

0.13.4 makes automatic reading (0.13.2) also **re-check** the LinkedIn and Indeed jobs the user already has, for a posting taken
down, because jobwatch's own daily check cannot read those pages. In the same slow, capped, opt-in way and from the same daily
budget (a re-check counts as a read), the extension opens a job's page in a background tab with `#jobwatch-recheck` added (a second
marker beside `#jobwatch-read`, handled by the same `read-posting.js`, so no new content script or host), looks only at the page's
top card and the words that say a posting is closed, and gives the user's own jobwatch one answer: closed or still open. The posting's
text is not sent and nothing is saved or scored by a re-check. A page that fails to load or shows a sign-in, a check or an error is
never taken for a closed posting: it counts toward the same stop for the day as a read does. Nothing else is read or sent.

0.13.3 changes only how Read posting treats a posting that LinkedIn or Indeed says is closed: the page's top card is read as well
as its text (more wordings: "No longer accepting applications", "This job is no longer available", "Applications closed", "Job
expired", Indeed's "This job has expired"), the notice's words go to the user's own jobwatch with the read, an open-looking page
is looked at once more a moment later in case the notice is drawn late, and the answer jobwatch gives (closed, so not scored) now
reaches jobwatch's own page, which showed "scoring" for a posting that was not being scored. Nothing else is read or sent.

0.13.2 adds **Read postings automatically** (auto-read): off by default, opt-in in the user's own jobwatch Settings; the extension
reads LinkedIn and Indeed job pages by itself, slowly and a few a day, for jobs the user's jobwatch picks. Manifest changes from
0.13.0: the version, and two new permissions, `alarms` and `idle`. **No new host permission and no new content script** (it
reuses `read-posting.js` and `page-bridge.js`); a test guards the permissions list. Changed blocks: Single purpose, `alarms` and
`idle` (new), tabs, the host permission box, the content-script justification, What's new.

0.13.0's changes from 0.12.0 (published with 0.13.0):
- Single purpose: adds Ladders lists, and ATS check / Cover letter (in the code since 0.12.0's release, never submitted).
- Justification: activeTab: adds the Ladders list (the one place the list reader runs on activeTab alone).
- Justification: scripting: adds the Ladders list reader, and the one in-page function that fills an empty cover letter box.
- Justification: tabs: adds the Ladders list tab moved to its next page, the tab Read posting opens behind the current one, and the panel's popup window.
- The host permission box, the content-script justification and the permissions table: Read posting (`read-posting.js`
  on LinkedIn and Indeed) and the local-page bridge (`page-bridge.js`, new content scripts since 0.12.0), and the Ladders sentence.
- Data types: unchanged (the same four ticks); the Website content row gains Ladders' job cards and, on LinkedIn and
  Indeed, a job's description (Read posting).
**Ladders is not a new host permission** (no `theladders.com` anywhere in the manifest; a test guards that). The manifest
changes from the live 0.12.0 besides 0.13.2's are the version, `read-posting.js` added to the LinkedIn/Indeed content-script entry
(same two hosts), and a second content-script entry, `page-bridge.js`, on `http://localhost/*`, `http://*.localhost/*`
and `http://127.0.0.1/*`: the first and third are already in `host_permissions`; `*.localhost` (jobwatch's own
`<app>.localhost` address) is a content-script match only. Expect the review to look at the content scripts, and
possibly an in-depth review, as with 0.10.0 and 0.12.0.

### Justification: alarms

Times the pause between two automatic reads of a job posting (a random 2 to 3 minutes) and a once-a-minute check that the feature is still on. A Manifest V3 service worker is stopped by Chrome after about 30 seconds idle, so a timer in the worker would be lost; alarms survive that. It reads nothing and is used only when the user has turned on Read postings automatically in their own jobwatch's Settings (off by default).

### Justification: idle

Tells the extension whether the user is at the computer, so automatic reading of a posting waits while the user is active on a LinkedIn or Indeed tab and only runs when they are away or on another site. It reads nothing about the user other than "active, idle or locked", and keeps nothing. Used only when the user has turned on Read postings automatically.

### What's new (next submission, added 2026-12-19: weak spots)

**One new optional host permission, `https://*/*` under `optional_host_permissions`: never asked at install, asked
for one site at a time on the user's click** (see "Justification: optional host permission" below). No new required
permission, content script match or data type. New files: `logic-match.js` (part of the logic scripts) and
`past-match.js` (service worker); `panel-frames.js` and `panel-frames.css` (side panel); `logic.js`, `page.js` and
`sidepanel.js` are now split into parts by feature (`logic-entries.js`, `logic-rows.js`, `logic-plan.js`,
`logic-pages.js`; `page-see.js`, `page-sites.js`, `page-labels.js`, `page-combo.js`, `page-write.js`, `page-marks.js`,
`page-submit.js`; `panel-base.js`, `panel-home.js`, `panel-rows.js`, `panel-resume.js`, `panel-summary.js`,
`panel-drafts.js`, `panel-import.js`, `panel-fill.js`), injected or loaded the same way as before.

• An earlier answer is found for a question put in other words ("When could you start?" gets your answer to "What is
your notice period?"), and "Years of Java experience" no longer gets your Python years. Your own jobwatch asks a model
(your model order; a model on your computer by default) which earlier question a form's question asks again, from the
questions' wording alone: no answer, profile fact or id is sent. The form never waits for it: the words decide until
the verdict is kept, and the next read of the form uses it. Such an answer is offered to check, never filled unasked.
• An application is recorded by itself only after a form that asked for your name or a resume was read on that tab
(at that step or an earlier one, across page loads). A job-alerts or contact form's "Thank you for your interest" now
asks "Was this a job application?" instead of adding a job.
• Forms drawn inside web components are read and filled like any other.
• Greenhouse's Education entries are filled: each School dropdown (a search list) gets the school of that entry's
degree, typed in and picked only when the list has it plainly; otherwise it says so for you to pick (added 2026-12-21).
• Workday's My Experience step: Work Experience and Education shown only as an Add button get their entries, each
certificate goes in its own certification entry's Attachments box, a blank "Websites 1" the page draws by itself is
filled instead of counted as an entry to add, and a run of Add that stops short says why instead of leaving the panel
on its first read (added 2026-12-21). No new permission or file.
• A page that asks for a security or verification code sent by email after Submit is no longer taken as the
confirmation: the application is recorded when the page after the code says it went through (added 2026-12-22).
• A form embedded from another site (an ATS form framed in a company's careers page) is named in the panel with an
"Allow <site>" button; Chrome then asks the user for that one site, and the form is read again.

### Justification: optional host permission (https://*/*, optional, per site)

Optional, so nothing is granted at install. Some employers embed their application form in a frame from their
applicant-tracking provider's site. Chrome lets the extension read and fill that frame only with access to that site,
which the click on the toolbar icon does not give. When the side panel finds such a frame the user can see, it names the
site and shows an "Allow <site>" button; only that press asks Chrome for access to that one site (Chrome shows its own
prompt), and the form is then read and filled as on any other page. The extension never asks for all sites, and the
access is used the same way as on the tab the user clicked: only when the user presses Fill. The user can remove it on
the extension's details page at any time.

### What's new (next submission, added 2026-12-16 evening; not in the 0.17.0 zip built earlier that day)

The next submission waits for the next jobwatch release (decided 2026-12-16): rebuild the zip with `tools/package.py`
then. No new permission, host permission, content script match or data type. Two new files: `fill-check.js`, injected
with the other form scripts (it types into a Workday box the way a keyboard does and reads back what the page kept),
and `fill-state.js` in the side panel.

• Fill tells the truth about Workday. The panel says "Still filling" (with how many answers are going in and how many
entries Add Another is still adding) until every answer has gone in and been read back from the page; it said "Filled!
Nicely done." before, while entries were still being added and filled.
• A box counts as filled only when the page kept it: a date is read from what the page draws, and a page error under it
("Invalid Date") means not filled; a Role Description and other Workday text boxes go in through the browser's own
editing, which the page's state takes. Anything the page refused moves to Need you with the reason, instead of being
counted or offered to Fill again.
• Workday's Education fields are recognised on the real page (they were read as work experience boxes because the step's
first heading is "Work Experience"); the school search picks the one entry that starts with the profile's whole school
name ("... State University at <town>"), never a different school, and closes its list when it can't choose; the Degree
list picks the profile's kind of bachelor's or master's when it has several.
• A job the profile dates by year only gets no made-up month: its From or To sits in Need you, the panel's box showing
MM/<year> to type. Each entry Add Another added says which required boxes still need you.
• (added 2026-12-17) Every work experience on file gets its entry: a new Workday entry is read until its boxes can be
read (it fades in), blank entries after a reload are filled, and the panel never says "Filled" while the form has fewer
entries than the profile or a required box (a Degree left on "Select One") is empty: those are listed in Need you. A
Rescan button sits next to the headline, highlighted when the page changed. Certifications from the profile fill a
form's certifications section (name, issuer, number, issued and expiry months; an expired one keeps its real dates)
and upload a certificate file only when one is registered in the profile, else "Certificate document needed" is
listed. One new file, `certs.js`, loaded by the service worker (no new content script match or permission).
• (added 2026-12-18, checked on a live application form) A list that names your degree, school or field of study its own
way ("MS" for a Master of Science, a school without its campus) is picked by jobwatch's model, the person's model
order (a local model by default), and marked "check it"; a pattern answers only when no model can. Search boxes that
the page answers by picking the one entry itself are now taken as filled (School and Field of Study were left empty
before). A certification the form's list lacks is passed over and the next one fills that entry; the panel names the
ones left out. GPA fills from the profile; Skills boxes take each skill in turn; the extension no longer suggests a
past answer for contact details (address, phone, middle or preferred name). "Filled 0" after Add Another is fixed. One
new file, `pick.js`, loaded by the service worker, and one new jobwatch endpoint, `POST /ext/pick` (no new permission).
• (added 2026-12-18) A "Not filled" card in the panel names what Fill passed over: each certification the form's list
lacks (the searches tried, its certificate file left out with it, what you can do) and each empty section jobwatch adds
nothing to (Languages). A line stays, step after step, until you dismiss it. Certifications are also searched by their
abbreviation. Two new side panel files, `panel-passed.js` and `panel-passed.css` (no new permission or match).

### What's new (0.17.0), the text for the release notes or the listing

Since 0.15.3, in plain words (the dashboard has no What's new field):

• New: Read this profile. On the LinkedIn profile of someone who will interview you, press it in the side panel and your jobwatch learns their title and whether they are a recruiter, hiring manager, peer or executive. It reads only that tab, only when you press it.
• Workday: the My Experience step is filled in much more: each job's description, education (school and field), dates and the dropdowns, and a phone number beside a country-code box and street address fields everywhere.
• After Fill, the extension can press the page's Add Another under Work Experience for each role your profile has that the form lacks (on by default; you can turn it off in the options page). It presses no other button.
• It learns from what you type: an answer you give by hand is kept with the application so the next form's same question is offered from it. Never passwords, private numbers or a date of birth; Settings > "Remember what I type by hand" turns it off.
• Reads long job lists up to 30 pages deep ("Pages to read", now also on the options page), forms that scroll inside their own box, and custom dropdowns; the panel has a Rescan line and can copy a form's structure with no values.
• A submitted application is recorded when the form already thanked you, and asked about when nothing confirms it.

Some of this needs an up-to-date jobwatch (Read this profile needs the release after 0.17.0).

### What's new (next submission, added 2026-12-16; folded into 0.17.0 above)

No new permission, host permission, content script match or data type. One new injected file (`profile-read.js`, put in
only when the user presses the button, with activeTab like Read posting) and two panel files (`panel-profile.js`, and
`profile-keep.js` in the service worker).

• New: Read this profile (side panel, Interviews group). On the LinkedIn profile of someone who will interview you,
press it and your own jobwatch learns their current title and what it makes them (recruiter, hiring manager, peer or
executive), for the interview rounds that name them. It reads the profile only on that tab and only when pressed; the
name, headline and Experience text go only to the user's own jobwatch on this computer, which keeps the title and kind
and not the page.

Dashboard blocks that change at that submission: the detailed description (add the Read this profile line), the
scripting justification (add: "When the user presses Read this profile on a LinkedIn profile, it injects
profile-read.js, which reads that page's name, headline and Experience section and passes them to the user's own
jobwatch.") and the "Why" under data types (Website content: also the LinkedIn profile the user asks to read). Data
types to tick stay the same (Website content and PII are already ticked).

### What's new (0.16.0, not yet submitted)

Added 2026-12-12 while 0.15.3 is in review; the manifest is already 0.16.0. No new permission, host permission, content script or data type; no dashboard block changes (the listing text never named a page limit).

• A job list can be read up to 30 pages deep (was 10): set "Pages to read" in the side panel's list options (4 by default). The progress line says "Read page 7 of 25". Reading stays paced like a person, about a minute a page, and still stops at a security check.
• The ATS check's "to decide on" count includes the missing keywords your resume facts show in other words, as jobwatch's keyword pass now finds them.
• New: an answer you type or choose by hand in a field the extension left to you is kept with the application a moment after you leave the box (new local call `POST /ext/learn`), so the next form's same question is offered from it; Settings > "Remember what I type by hand", on by default, turns it off. A date of birth joins the fields never read (passwords, codes, security answers, social security, national ID, passport, driver's license, bank and card numbers). One new content script file (`learn.js`, injected with `page.js`) but no new permission, host permission, content script match or data type; the listing's detailed description, the "User activity" row of the data table and the privacy policy ("What you type by hand") change.
• New: the side panel's "Learned from you" section lists the answers typed by hand for the application, with what each replaced; Edit and "Don't reuse" change what later forms are offered, never the record of what was sent (new local calls `GET` and `POST /ext/learned`). `learn.js` also sends what a box held before the user first touched it, to the user's own jobwatch only. New panel files `panel-learned.js` and `.css`; no new permission, host permission, content script match or data type.

### What's new (0.15.3)

Since 0.15.1, in plain words (for the listing or the release notes):

• One press fills: Fill this application puts in every sure answer and the job's resume at once, then says what is left for you.
• Suggested answers, if you turn them on, go straight into the form with a small tag: "From you" when your own resume, stories or past answers back it, "Check" when nothing does.
• A desired-pay box can get a figure from the posting's range and your target, and "Wait for my click" keeps pay off the page until you say so.
• Safer: nothing is written into a field you can't see, and only your own press of Submit counts as sending.
• The panel stops saying "press Submit" once the application has gone.
• Works better on more application forms (Workday, Ashby, Lever, Rippling, Workable, Breezy, Paylocity, iCIMS), and a long job list no longer ends in a false timeout.

Some of this needs an up-to-date jobwatch.

### What's new (0.15.3), details

Fixed: a question you answer on the form yourself (Yes/No buttons too) now leaves the panel's "Need you" list, and "Show the first question" goes when nothing needs you. A legal question left to you says why right there. To see this, the form's script notes your clicks and typing on a form it has read and tells the panel only which fields now hold an answer, never what you typed. No new permission or data type.

Fixed: on a job posted in several countries with yours among them, "to work in this location?" now takes your stored answer (with an up-to-date jobwatch).

Fixed: after Read the jobs on this list, the figure that read "Coverage 54%" now says "jobwatch found 54% itself" (jobs it had from its own sources, not from a list import).

One press fills: Fill this application reads the form and puts in every sure answer and the job's resume at once (a resume still being built goes in when it is ready), while suggested answers keep arriving with their "From you" or "Check" tags. It no longer asks for a second press of Fill. The top card's "Next:" line then says what is left (the tagged answers to check, any answer waiting for your click, what needs you), then names the page's own button (Save and Continue, Next or Submit). The extension only reads that button's words and never presses it. A Fill button shows only for what the press didn't cover: an answer you typed or chose with Use since, or a form step the panel read again by itself, which it never fills without your press. Pay and self-identification held by Wait for my click still go in only on Put in form. The resume that goes in is the job's own: the tailored one kept with it, else one built now. For a job your jobwatch doesn't track yet, Fill this application first sends it the page's address and job text to save the job (as one to apply to, never as applied; the privacy policy says so); a page with no job description attaches nothing and offers Attach general resume and Add the posting. A failed build attaches nothing, with Try again and Attach general resume. Your general resume goes in by itself only when resume-kit isn't set up. No new permission; the job text goes only to your own jobwatch, as Save this posting to jobwatch sends it. Fixed: on Workday, a team after a dash in the job title is no longer taken for the company. No new permission or data type.

New, off by default: Settings > Written answers > "Draft written answers automatically", also offered once on the first form with questions to suggest ("Suggest answers for these N?": Yes, always / Just this form / Not now, saying what goes to which AI; with a model on the computer it suggests without asking). When on, your own jobwatch suggests answers as the form is read, one at a time: essays, and choices or short facts your resume or stories show, with the line behind each. Each goes straight into its empty field, marked on the page with an outline and a "From you" or "Check" tag (the fact on hover, Looks right, Undo, Draft again for an essay) until you change it; it never goes over what you typed or picked, and a failure or "nothing supports an answer" is said on the panel's card and row. The panel is slimmer: one summary line ("7 filled, 6 suggested to check, 2 need you") with links to each on the form, a compact resume card, a progress line with the seconds while drafting, and every row under Details. Self-identification, work authorization, sponsorship, pay and consents are never drafted. A draft also draws on up to three of your earlier answers to related questions, from jobwatch's own records (never pay, work authorization, self-identification, consent or background ones; another company's name never carries over), and a choice or short fact they support quotes the earlier answer. Nothing is submitted, and Submit is never held back for unchecked suggestions. Fixed: on Ashby forms, the boxes of a "select all that apply" question are one question again, and radio and checkbox questions show their choices in the panel. Fixed from a run over real Greenhouse, Lever, Ashby, Rippling, Workable and Breezy forms: Lever's "Current location" is picked from the site's own list of places (it emptied itself before); each dropdown reads and fills its own menu when another one was left open (Rippling); upload rows say what they are for ("Resume/CV", "Cover Letter", never "Attach" or "Total 0 file selected") and keep their required mark; Workable's drawn Yes/No choices are chosen; consent groups read as their own words; a box named after a choice or a consent never gets your profile link or phone number; a date picker never gets "2 weeks"; Ashby's "Autofill from resume" box has no row; Breezy pages give their job title and company. A row never says filled when the page didn't take it: it says so and asks you to do it. Yes/No questions show their two choices in the panel; a question asking for city and country gets the whole place; a resume score leaves out "must-haves 0 of 0". The on-page tags live in a closed shadow root and carry no fact, past answer, other company or pay: the site's own scripts can't read why an answer was suggested (the reason shows in a popover on hover or focus, inside that root). On a small box the tag shrinks to its label, its buttons showing on hover. An earlier essay (a writing box, or over 25 words) is never ticked or filled by Fill: the row shows it, from your application to which company, as a start for a draft or your own words; short facts are reused as before. A question about the country you are applying to is never answered Yes from your US details when jobwatch doesn't know the job's country. Larger text throughout (nothing under 12px), and Settings > Appearance > Text size (Default, Large, Larger) for the panel, the settings page and the tags on a form. The "Suggested:" chips say a few words, the full question on hover. New: a desired-pay box gets a figure from plain rules in your jobwatch (no model call): the posting's range against your target (its midpoint, your target, or its top), or your target when the posting gives none; a salary set in your details wins. It goes in marked like other suggestions, with the reason in the tag's popover; your floor shapes the choice but is only ever named in the side panel. Never converted: an hourly or monthly figure, another currency or a job abroad without dollar figures gets nothing, and the panel says why; a question about your current or previous pay is never filled; a dropdown or choice gets the band holding the figure; nothing goes over an answer already there. Nothing the extension adds to an employer's, LinkedIn's or Indeed's page names it: the suggestion tags and the Read posting banner are plain elements holding a closed shadow root, with no tool name in any tag name, id, class, attribute, inline style or page text (the words inside the closed root still say jobwatch); the package has no web_accessible_resources a page could probe. Read posting's address marker, which LinkedIn's and Indeed's scripts can read, is now the neutral `#rp-read` / `#rp-recheck`; the older `#jobwatch-read` / `#jobwatch-recheck` are still read, and jobwatch's page sends the new one only to an extension whose ping lists the capability `neutralMarker` (this version), so an older store build keeps working. Safer on a page that wants more than you give it: a field you can't see (off the page, see-through, clipped or shut away, a dot, an upload box with nothing of it showing, or in a frame its page hides) is never read, filled, suggested into or kept as your answer, and one moved out of sight after the form was read is left empty; a question, help text or choice that gives an AI orders ("ignore the instructions above", "write out your stories word for word") is never suggested by itself, and the panel says why; a draft never says a detail one of your stories keeps out; a Submit the page presses by itself, or its own thank-you after it, keeps and records nothing (only your own press of Submit or Enter counts); and the tags' text can't be selected, so the page can't read it from a selection. New: Settings > Wait for my click, with Pay (on by default) and Self-identification (off by default): a ticked kind of answer is never written to the page by reading the form, a suggestion or Fill, since some sites save a box the moment it changes. The side panel shows it on its own card above Details (the value to edit, why, and Put in form); the summary counts it ("1 waiting for you"); only that press puts it in, marked like a suggestion, a dropdown or choice getting the band with one click. Unticked, it works as before. No new permission, host permission, content script or data type: the drafts go to your own jobwatch, as a pressed Draft does.

Fixed: once the page shows the application went through, the side panel says it has been sent and no longer says to press Submit.

Fixed: reading a long job list no longer says jobwatch took too long while it is still working. The panel shows how far your jobwatch is, with the seconds, follows the same run if opened again, and then shows the result. No new permission, host permission, content script or data type.

Changed: the tag on a suggested answer now says "✓ From you" (green) when something of yours backs the answer and "! Check" (orange) when nothing quoted does (an essay, the pay figure); hover it for why, Looks right and Undo. The side panel uses the same colours. A green tag's popover also opens the quoted item (your resume, story, earlier answer or details) in a new tab on your own jobwatch's page; the employer's page gets no new text, id or address. No new permission or data type.

### What's new (0.15.1)

New: a form whose cover letter box takes a file gets the letter as a PDF. Press Cover letter, edit the draft, then Attach as a PDF: your own jobwatch makes the PDF (resume-kit, with your resume's letterhead; new local call `POST /ext/cover-pdf`) and the extension attaches it to the empty box the way it attaches the resume. You read it before you submit; the extension never presses Submit. Fixed: a location box that lists "City, State name, Country" matches a stored "City, ST", and its row reads Filled once the box holds it. The wordmark reads "job" in the text colour and "watch" in the gradient, as in jobwatch. No new permission, host permission, content script or data type; the letter goes only to your own jobwatch, as the drafts do.

### What's new (0.15.0)

Fixed: Read posting reads a LinkedIn or Indeed job page only in a tab your own jobwatch opened (or the extension opened for it). A job page opened any other way is left alone, and nothing is sent to jobwatch from it. No new permission or site access, and nothing new is sent.

### What's new (0.14.4)

New look: Pip, jobwatch's mascot, is the toolbar icon and sits in the panel and on the options page: reading a page, waiting when there is nothing to do, asleep when jobwatch isn't running, worried when something fails and celebrating when a form is filled or an application recorded. With a newer jobwatch, hiding Pip there (display.mascot: false) hides it in the panel and options page too; the toolbar icon stays. No new permission or site access, and nothing new is sent.

Changed: ATS check and the Resume/CV card show the keyword figure as "7 of 12 real keywords in the resume" instead of a percentage, since no applicant tracking system has a keyword score to pass, and they count only the posting's real keywords (an any-of list once; a lab's or team's name, or a word you told jobwatch is no requirement, not at all). When some missing keywords are ones your facts show, or ones only you can confirm, the panel says how many and points to the job's Keyword pass in jobwatch to decide on them. No new permission or site access, and nothing new is sent: the figures come from your own jobwatch's answer to the same ATS check.

Fixed: a tailored resume whose headline and summary weren't written for the job (taken from another of your resumes) was attached like a ready one. The Resume/CV card now says it isn't ready, whose headline and summary it has and what the headline says, and leaves it out of Fill until you approve or edit them in jobwatch's Prepare dialog (scan again after) or press "Attach it anyway". Your general resume stays one click away with Swap. No new permission or site access, and nothing new is sent.

Fixed: a "may you work" question worded around sponsorship ("Will you be able to work in the US with no sponsorship required?", "free of any sponsorship requirement", "Select No if you will require sponsorship") was read as the sponsorship question, so a No meant for "I need no sponsorship" said "I can't work here". Such wordings are now left blank for you, like any other inverted one. Passport, driver's license, bank account and routing number fields are now never read, kept or offered back, like password and social security fields. A work authorization or sponsorship question about another country than the one in your settings ("Are you authorized to work in Canada?" when you live in the US), or about "this country" for a job in another one, is no longer answered from your settings or an earlier form: it's left blank with a note saying why. No new permission or site access, and nothing new is sent.

### What's new (0.14.3)

Fixed: reading a LinkedIn job's posting kept only its description, so the pay LinkedIn shows above it and the "2 weeks ago" under the title were lost. Read posting now gives your own jobwatch both: the pay is kept as the job's pay and the age as an approximate posted date, only where the job has none, and the company's own job board replaces either. Update jobwatch too. No new permission or site access.

### What's new (0.14.2)

Fixed: yes/no questions drawn around hidden radio buttons (on Workable forms, for one) were not seen, so they were neither filled nor kept. Work authorization and sponsorship questions are now answered only when plainly worded: one asked another way round, or two questions in one, is left blank, and the panel lists it with any required question still empty. New: when your submit is recorded, your own jobwatch keeps every answered question as sent (the voluntary self-identification ones excepted) and the resume and cover letter that were attached, and the panel says what was recorded. Update jobwatch too. No new permission or site access.

### What's new (0.14.1)

Security fix: password, passcode and one-time-code fields, security answers, social security and national ID numbers, and payment card numbers are never read from a form, stored, offered back or filled. An earlier version could save a password typed into an application form with that form's other answers, in your own jobwatch on your computer: update jobwatch too, then run "jobwatch secret-answers" to find any. No new permission or site access.

### What's new (0.14.0)

New: the review needs no ticking. Sure answers are ready, and one Fill button fills them all. A match to check (an earlier answer that reads only somewhat alike, a guess from a field's name, or pay) says why and waits until you press Use. Fields with no answer sit in a collapsed "Need you" group; type one and it is included. Fields already filled on the page are left alone. Any row can be skipped, with Undo. The Resume/CV card attaches the resume tailored for that job, always preferring one you prepared; with none, your jobwatch builds one, with a spinner and the seconds, labeled Auto draft because it keeps your general headline and summary. It shows the file's name with Open (read it before you submit), Swap and Remove, its keyword score, and its resume score, which runs in the background and fills in when ready. If a build fails, the card says why, and your general resume is attached only under a General label. The extension still never presses Submit or Save and Continue. No new permission or site access.

### What's new (0.13.8)

No dashboard field (see 0.13.0's note); for the GitHub release notes:

Fixed: on Workday's My Experience step, a split From / To date (Month and Year boxes) was listed as separate "Month" and "Year" fields, and a "Year" box could be offered an unrelated earlier answer such as "04/2023-Present", which the form rejected as an invalid date. A split date is now one field named From or To, filled box by box from that job's own start and end month in your jobwatch profile, and left empty when you work there now ("I currently work here" is ticked for you). Each work experience entry's job title, company and location come from that job in your profile, never from your home address or an earlier form. A box named only Month, Year, Day or From never takes an earlier answer, and an earlier answer is offered only when it has the field's shape (a year box only ever gets a year). A resume is attached only to an upload that its label or section calls a resume or CV. No new permission or site access.

### What's new (0.13.7)

No dashboard field (see 0.13.0's note); for the GitHub release notes:

Fixed: after the extension was reloaded or updated, pages that were already open could report "Extension context invalidated" errors. What the old version left on a page now stops quietly. A job page being read automatically at that moment is dropped, its tab closed only if it is still just as the extension opened it, and it does not count toward the day's stop; a tab you opened is never closed. A Read posting tab says to press Read posting again, a form you were filling is picked up when you click the icon, and your jobwatch page opens a posting in front until you reload it. Also fixed: reading an Indeed posting now keeps the pay its header and "Job details" show, so jobwatch gets the posted pay even when the description never states it (Indeed's own estimate is never kept). No new permission or site access.

### What's new (0.13.6)

No dashboard field (see 0.13.0's note); for the GitHub release notes:

Fixed: Read postings automatically stopped for the day when it met two removed postings in a row. A LinkedIn page that says "Job id provided may not be valid or the job posting has been removed." and an Indeed page that says "We can't find this page" (or answers 404) are now the site's answer about that job, not a page with no text: your jobwatch marks the job as may have closed, takes it off Today and the reading list, and a second look a day later confirms it (a page that shows the posting again clears the mark). Only sign-ins, security checks, account notices and pages that are truly empty still stop the day. When the day does stop, the notice on jobwatch's Today (not only the side panel) lists the pages that led to it, each a link to the job's page with why it had no posting, and has "Open the tab" for the tab it kept open. No new permission or site access. It needs the newest jobwatch.

### What's new (0.13.5)

No dashboard field (see 0.13.0's note); for the GitHub release notes and the listing description:

New: Read the jobs on this list now works on MyGreenhouse (my.greenhouse.io): its "Recommended jobs", a job search and your Applications page. Each job is the company's own Greenhouse posting, so your jobwatch reads it from the company's board, and tells you which companies' boards are not on your watchlist yet. On the Applications page the extension scrolls the list, reads each application (title, company, status, how long ago you applied) and your jobwatch shows which ones it does not have, or has under another status. A separate button, Add N as applied, records the missing ones in jobwatch; because the page says only "Last week" or "1 month ago", the day applied is approximate and the note says so. The extension reads MyGreenhouse only on the tab where you click its icon and only when you press the button, and it never presses Apply, Dismiss or Save. No new permission or site access. It needs the newest jobwatch (`pip install -U jobwatch`).

Also new: when Read postings automatically stops because a page needs you (a sign-in or a security check on LinkedIn or Indeed), the tab it was reading now stays open behind your others instead of closing, and the side panel's notice has an "Open the tab" button that brings it to the front so you can finish the check there. Pressing Resume, or the next day, closes that tab if it is still the one the extension opened and is still on the same site; a tab you moved to another site is left alone. If the tab was moved or closed, the notice says so and offers the site's front page. The panel's busy buttons (Draft with jobwatch, Tailor a resume, Fill selected, Add as applied) now show a spinner and the seconds. No new permission or site access.

### What's new (0.13.4)

No dashboard field (see 0.13.0's note); for the GitHub release notes and the listing description:

New: Read postings automatically now also re-checks the LinkedIn and Indeed jobs you already have, to see whether the posting was taken down (jobwatch's own daily check cannot read those pages). Your open applications and queued jobs come first, then the jobs on Today you are most likely to act on, each at most once a day. A re-check only looks at the top of the page for a "no longer accepting applications" notice and tells your jobwatch closed or open; it never saves the posting again or changes its score. It shares the daily limit with reading (25 pages a day for each site, reads and re-checks together, 50 in all) and the same pace, and stops for the day at the first sign of trouble. A page that does not load or asks you to sign in is never taken for a closed posting. No new permission or site access. It needs the newest jobwatch.

### What's new (0.13.3)

No dashboard field (see 0.13.0's note); for the GitHub release notes and the listing description:

Fixed: Read posting and a closed posting. It now finds LinkedIn's and Indeed's notice that a job is no longer accepting applications
in the page's top card too, in all the ways they word it, and jobwatch's page says the posting is closed and was not scored instead
of "scoring it now". Nothing new is read, stored or asked for.

### What's new (0.13.2)

No dashboard field (see 0.13.0's note); for the GitHub release notes and the listing description:

New: Read postings automatically, off until you turn it on in jobwatch's Settings (Applying). For LinkedIn and Indeed jobs that came from an alert or a list with no posting text, the extension reads the posting for you the way the Read posting button does: one job at a time in a tab behind your others, a random 2 to 3 minutes apart, at most 25 a day for each site and 50 in all, and only while you are not on LinkedIn or Indeed. At the first sign of trouble (a sign-in or security page, an error, an account notice) it stops for the day and says why in the side panel and on jobwatch's Today. Pause, Resume and Off are in the side panel and on Today, and the options page has a switch. LinkedIn may restrict accounts that look automated; the limits keep reading slow and small. Two new permissions: alarms (the pause between reads) and idle (to read only when you are not busy on LinkedIn). It needs the newest jobwatch.

### Single purpose

Help with job applications by connecting the browser to the user's own jobwatch app, which runs on their computer. The extension fills job application forms from the user's saved details and earlier answers after the user reviews each field, and sends the job listings from a LinkedIn, Indeed, Ladders or MyGreenhouse list (and MyGreenhouse's applications) the user has open to that same local app. When the user asks, it also drafts a reply to a recruiter's LinkedIn conversation the user has open (it reads that conversation, the local app writes the draft, and the user sends it), and checks the resume against a job's posting and drafts a cover letter with the local app, which the user may put in the form's cover letter box. If the user turns it on in their own jobwatch (off by default), it also reads the postings of LinkedIn and Indeed jobs the app picks that have no text, one at a time in a background tab, slowly and a few a day, and gives the text to that same local app.

### Justification: activeTab

Reads the application form's questions and fills the ticked fields, only on the tab where the user clicked the extension's icon and pressed Fill this application. It is also the only access to a Ladders or MyGreenhouse list (theladders.com, my.greenhouse.io): Read the jobs on this list reads that list only on the tab where the user clicked the icon, and only after the user presses the button.

### Justification: scripting

Injects the script that finds a form's fields and writes the ticked values into the tab, and attaches the resume or the cover letter PDF that the user's own jobwatch made to an empty file box, only after the user presses Fill this application or Attach as a PDF. When the user has turned on suggested answers, each answer their jobwatch drafts is written into its empty field and marked on the page for them to check (never over what they typed or picked). On a form it has read, the script also notices the user's own typing and clicks, only to see which questions now hold an answer and take them off the panel's "Need you" list; what was typed or clicked is not kept or sent for this. Also injects the job-list reader into the user's LinkedIn, Indeed, Ladders or MyGreenhouse tab when the user presses Read the jobs on this list, and the script that presses LinkedIn's Apply button when the user presses Open the company's posting. When the user presses Draft reply to this conversation, it injects the script that reads the open LinkedIn conversation, and, when the user presses Put in the message box, the script that types the draft into that conversation's message box (it clicks nothing and never presses Send). When the user presses Read this profile on a LinkedIn profile, it injects profile-read.js, which reads that page's name, headline and Experience section and passes them to the user's own jobwatch. For Fill the cover letter box, it injects one function that writes the letter into an empty box. After Fill, unless the user turned it off in the options page, it injects add-entry.js to press the page's own Add Another button under a Work Experience heading (or an Education heading, only when the profile lists more than one degree), once for each role or degree in the user's jobwatch profile that the form lacks (at most 10), then fills the new entry (the same Add button under Certifications, Languages and Websites, once per certification, language or website link in that profile); registered certificate files from the user's jobwatch go into the form's certifications documents box, or a several-file box that asks for certifications; workday.js types into a search box on the form the first letters of the user's school or field of study and picks the one matching entry; when the user presses Copy what jobwatch sees, structure.js reads the form's tags, ids and labels with every value and name removed and the panel puts that on the clipboard (nothing is sent); it refuses any button not named Add, Add Another or Add More, and any named Save, Continue, Next, Back, Submit, Apply, Delete or Remove. No script presses Submit. All scripts ship inside the package; no remote code is loaded.

### Justification: storage

Keeps the jobwatch address and pairing token the user enters on the options page, the number of list pages to read, the passive-mode checkbox, the user's choices of theme, text size, automatic drafting and Wait for my click, and the job cards passive mode has noted (see the LinkedIn and Indeed justification) until the user imports or deletes them. Session memory holds an answer the user just submitted until the local jobwatch has recorded it.

### Justification: sidePanel

Shows the review (each field, where its value came from, and the Fill button) and the list-import results in Chrome's side panel beside the page, so nothing covers the page. One panel per tab.

### Justification: tabs

Reads the address and title of tabs so the panel offers the right buttons for the site the user is on; the one new tab that LinkedIn's Apply button opens (within two minutes of the press), whose address goes to the user's local jobwatch; and a form's tab after a scan, to notice that the page now looks like a submission confirmation so jobwatch can record the application. During a list import the user started (LinkedIn, Indeed, Ladders or MyGreenhouse), it also moves that same list tab to the list's next page. When the user's own jobwatch asks to read a posting (its Read posting button), it opens that LinkedIn or Indeed job in a tab behind the current one, waits for it to load and closes it. If the user has turned on Read postings automatically in their own jobwatch (off by default), it does the same for the jobs jobwatch picks, one at a time, and reads which tab the user is on, only to wait while that is a LinkedIn or Indeed tab. When that automatic reading stops because a page needs the user (a sign-in, a security check), it leaves that one tab open instead of closing it; the side panel's "Open the tab" button brings it to the front when the user presses it, and Resume (or the next day) closes it, but only if the tab is still the one it opened and still on LinkedIn or Indeed (it checks the tab's address; a tab the user took to another site is never touched). For a window where Chrome has no side panel (an installed web app) it opens the same panel in a small popup window beside it.

### Host permission justification (the dashboard field; 1,000 characters at most)

The dashboard has one box for every match pattern, content-script sites included, capped at 1,000 characters. Paste this; the two longer blocks below are the full wording for a reviewer who asks.

Local app (http://127.0.0.1/*, http://localhost/*; a small script also runs on these and *.localhost, for jobwatch's own page): the only network destination is the jobwatch app on the user's own computer. It supplies the user's details and receives applications. Nothing goes to the developer or a third party.

LinkedIn and Indeed (https://www.linkedin.com/*, https://*.indeed.com/*): the script acts only on a list of jobs, or a job page jobwatch opened with #rp-read or #rp-recheck (Read posting; opt-in automatic reads, off by default) and reads its description, or only its closed notice. On a list it reads only the cards drawn (title, company, place, pay, date), never profiles or account data. Messages: only on Draft reply. Passive mode is off by default.

Ladders and MyGreenhouse (theladders.com, my.greenhouse.io): no host access; activeTab only.

Optional https://*/*: none at install. Only the panel's "Allow <site>" press asks Chrome for one site: that of a form framed in the page.

### Justification: host permissions (http://127.0.0.1/* and http://localhost/*)

These are the only network destinations the extension talks to: the jobwatch app the user runs on their own computer (default http://127.0.0.1:8765). It supplies the user's details, earlier answers and resume, drafts answers, receives imported job cards, and records applications. Nothing is sent to the developer or any third party; the developer runs no server.

### Justification: content script on LinkedIn and Indeed (https://www.linkedin.com/*, https://*.indeed.com/*)

A content script runs on LinkedIn and Indeed pages. It does nothing unless the address is a list of jobs (a search, "Jobs based on your preferences", "Jobs for you"), or a single job page whose address ends in #rp-read (or the older #jobwatch-read), which only the user's own jobwatch adds (its Read posting button opens the job in a new tab that way). On a list it reads only the job cards the page has already drawn: the job number on the site, title, company, place, pay and how long ago it was posted. On such a job page it reads that job's description, title and company, on LinkedIn the pay chip and posted age shown above the description, and whether the site says the posting is closed (LinkedIn's "no longer accepting applications", Indeed's "expired"), gives them to the user's local jobwatch (the job's number comes from the tab's address), shows a banner and closes the tab. Nothing else on either page is read: no profile or account data.

Draft reply (only when the user presses the button in the side panel; a script injected for that press, not the content script above): on a LinkedIn conversation the user has open, it reads the other person's name and the text and times of the messages already on screen in that one conversation. It does not scroll, open another conversation or read the message list, and keeps nothing: the text goes to the user's own local jobwatch, which writes a draft. When the user presses Put in the message box it types the draft into that conversation's message box and nothing else; it never clicks Send or any other button. If jobwatch is set to use a cloud model for replies, jobwatch (not the extension) sends the conversation to it, and the panel says so.

Reading postings automatically (new in 0.13.2; off by default; the user turns it on in their own jobwatch's Settings, which shows the limits and a warning that LinkedIn may restrict accounts that look automated): the extension's service worker asks the user's local jobwatch for the next job worth reading, opens that LinkedIn or Indeed job in a background tab with `#rp-read` added (so the same `read-posting.js`, with the same reads, acts on it), and closes the tab once the text is copied to the local jobwatch. One job at a time, one page load per job, no scrolling, clicking or following links, a random 2 to 3 minute pause, at most 25 a day for each site and 50 a day in all (hard ceilings in the code that settings cannot raise), only while the user is not active on LinkedIn or Indeed. It stops for the rest of the day at the first sign of trouble (a sign-in or security page, HTTP 429, 999 or 403, an account notice, two pages in a row with no posting), shows a badge and a message, and the user can pause or turn it off in the side panel, in jobwatch or in the extension's options. It signs in to nothing and solves no check. Nothing is sent to the developer or a third party.

Re-checking for a closed posting (new in 0.13.4; part of the same opt-in automatic reading, same limits and the same daily count): the extension opens a LinkedIn or Indeed job the user already has in a background tab with `#rp-recheck` added, and `read-posting.js` looks only at the page's top card and the words that say the posting is closed ("No longer accepting applications", Indeed's "expired"). It sends the user's own local jobwatch one answer, closed or open, with the notice's words, and the tab closes; the posting's text is not sent or saved. A page that does not load, or shows a sign-in, a security check or an error, is reported as unknown (never as closed) and counts toward the same stop for the day. Nothing is sent to the developer or a third party.

Passive mode (off by default; the user opts in with a checkbox in the side panel): once the user ticks it, as the user browses a list, the script notes those cards, with no scrolling, clicking or page-opening by the extension, and keeps them in the extension's local Chrome storage on the user's computer (up to 1000 jobs). Nothing is sent anywhere until the user presses Import in the side panel; then the jobs go only to the user's own local jobwatch and are deleted from the extension. With the checkbox off (the default), the script reads and stores nothing.

Read the jobs on this list (LinkedIn, Indeed and, new in 0.13.0, Ladders; new in 0.13.5, MyGreenhouse): only when the user presses this button, the extension scrolls the list the user has open and moves it to the list's next page, up to the number of pages the user sets (4 by default, at most 10), reads the same job cards, and sends them to the user's local jobwatch. It reads only pages of that list in the user's own tab and never opens other pages or crawls.

Ladders (theladders.com, new in 0.13.0): no content script and no host permission. When the user presses Read the jobs on this list on a Ladders list ("Recommended Jobs", a search), the extension injects the same job-list reader (activeTab: the tab where the user clicked the icon) and reads the same fields from the cards: the job's number, title, company, place, pay (Ladders' own estimate), how long ago it was posted and the address of the job's page on Ladders. The jobs go only to the user's local jobwatch, which keeps Ladders' page only as a reference note. Passive mode does not run on Ladders.

MyGreenhouse (my.greenhouse.io, new in 0.13.5): no content script and no host permission, the same as Ladders. When the user presses Read the jobs on this list on MyGreenhouse's "Recommended jobs", a job search or the Applications page, the extension injects the same job-list reader (activeTab) and reads the cards: for a job, its number, board, title, company, place, pay and how long ago it was posted; for an application, its title, company, status and how long ago it was applied. On the Applications page it scrolls the list's own container to load the rest of the cards (the page loads them as it scrolls); it clicks nothing and never presses Apply, Dismiss or Save. The records go only to the user's local jobwatch, which compares the applications with its own and shows which are missing. Only when the user presses the separate "Add N as applied" button in the panel does jobwatch record them (the extension sends the rows back to the user's own jobwatch). Passive mode does not run there.

Content script on the user's own jobwatch page (http://localhost/*, http://*.localhost/*, http://127.0.0.1/*; `page-bridge.js`, new since 0.12.0): so that the Read posting button on the user's jobwatch page can open a posting in a background tab instead of taking the user away from the page. It passes the page's request (a LinkedIn or Indeed job address) to the extension's service worker and the answer back, and reads nothing else from the page. The service worker acts only for the address and port the extension is paired with, and refuses any other local page. It also tells the page what the extension can do (a `ping`, answered with a fixed list), so the page works with an older extension too. Nothing goes to the developer or any third party.

### Data use: data types to tick

Tick: Personally identifiable information, Health information, Personal communications (new with Draft reply), Website content.

Leave unticked: Financial and payment information, Authentication information, Location, Web history, User activity.

Why, if a reviewer asks: PII and Health come from the user's own jobwatch and are written into the form they are filling (Health: the voluntary self-identification answers, only when the user ticks that row). Website content is the form's questions, the job cards of a LinkedIn, Indeed or Ladders list, and (Read posting, and the opt-in automatic reading of 0.13.2, which reads the same things without a button press) the description (and on LinkedIn the pay and posted age shown above it) of a LinkedIn or Indeed job page the user's own jobwatch picked or opened, and (Read this profile, only on a press) the name, headline and Experience text of the one LinkedIn profile the user asks to read. The extension keeps in local storage only today's counts, its on, paused or off state and the keys of jobs it tried; nothing new leaves the computer. Personal communications is the text of the one LinkedIn conversation the user asks for a reply to, read only when they press Draft reply. All of it goes only to the user's own jobwatch on the same computer; none to the developer or a third party. The pairing token is the user's own credential for their own jobwatch, stored locally.

### Data use: certifications to tick

- [x] I do not sell or transfer user data to third parties, outside of the approved use cases.
- [x] I do not use or transfer user data for purposes that are unrelated to my item's single purpose.
- [x] I do not use or transfer user data to determine creditworthiness or for lending purposes.

### What's new (0.13.0)

The dashboard has no "What's new" field (checked 2026-11-17); this text is for the GitHub release notes and, if you want it, the listing description, not a paste block. It covers 0.12.0 and what had changed in the extension since (Read posting, ATS check and Cover letter, the popup panel, Draft reply fixes, Ladders). Only what a user of the extension sees:

New: Read the jobs on this list now works on Ladders ("Recommended Jobs" and searches on theladders.com), a page at a time like Indeed, up to the number of pages you set. It reads the same job cards (number, title, company, place, pay, how long ago it was posted, and the job's page address on Ladders, which your jobwatch keeps only as a reference: you apply on the company's own site). The extension reads Ladders only on the tab where you click its icon and only when you press the button, and "Note jobs while I browse" is not offered there. It needs the newest jobwatch (`pip install -U jobwatch`); with an older one the panel says so instead of offering the button.

New: Read posting. When jobwatch holds a LinkedIn or Indeed job with no posting text, its Read posting button opens the job in a tab behind the one you are on, the extension reads the job's description there and passes it to your jobwatch, and the tab closes. Only that job's card changes on jobwatch's page; your place stays. With an older extension the tab opens in front, and jobwatch says to update. It reads only a page your own jobwatch opened (its address ends in #jobwatch-read).

New: ATS check and Cover letter on a job's page: which of the posting's keywords your resume doesn't show, and a cover letter drafted by your own jobwatch's local model, which you can put in an empty cover letter box (never Submit).

Also: in an installed web app's window (where Chrome has no side panel) the same panel opens in a small window beside it; Draft reply finds a conversation open in LinkedIn's message bubble and in InMail threads. No new permission and no new host permission is requested (the two content scripts added since 0.12.0 run on the sites and local addresses the extension already covers, see the content-script justification).

### What's new (0.12.0, live), submitted with 0.11.0

The dashboard has no "What's new" field (checked 2026-11-17); this text is for the GitHub release notes and the listing description, not a paste block. It covers 0.11.0 too, which was never submitted:

New: Draft reply. On a LinkedIn conversation you have open, press "Draft reply to this conversation" in the side panel. The extension reads that one open conversation and gives it to your own jobwatch, which writes a draft with a model running on your own computer. The panel shows a spinner with the seconds elapsed, then the draft, warnings and what to check, and says where it was written. "Put in the message box" types it into LinkedIn's box; the extension never presses Send. The message text stays on your computer and goes only to your own jobwatch, at the address you entered. It reads nothing else from LinkedIn's messages. This adds Personal communications to the data the extension handles; the privacy policy is updated.

New look for the side panel: a card for the page you are on (an application form, a LinkedIn conversation, a list of jobs, a job posting) with the one action that suits it, then every action as a tile in three groups (Apply, Messages, Jobs). A System, Light or Dark theme choice is in Settings.

Fixes: reading a LinkedIn or Indeed list takes the visible job title (no more "Selected, ..." or doubled titles), shows how many jobs your jobwatch already had, and no longer stalls on long waits; it says what to do if jobwatch doesn't answer in time.

No new permission is requested.

### What's new, ATS check and Cover letter in full (shipped in 0.13.0; the longer wording)

New: ATS check and Cover letter, on a job's page. ATS check shows which of the posting's keywords the resume your jobwatch keeps for that job doesn't show, so you can see what a screener would miss; it is a keyword check on your own computer and changes nothing. Cover letter has your jobwatch draft a letter with the model on your computer, keeps it with the job, and shows it in the side panel to edit and copy. "Fill the cover letter box" puts it in the form's cover letter box when that box is empty (replacing text is a second press) and never presses Submit. For these two buttons the extension sends your own jobwatch, at the address you entered, the page's address and the company and job title it shows. No new permission is requested; the privacy policy is updated.

### What's new (0.10.0, live)

New: import the jobs from a LinkedIn or Indeed list into your own jobwatch. Press "Read the jobs on this list" on a list you have open, or tick "Note jobs while I browse" in the side panel (it is off by default) and import the jobs noted while you browsed. The jobs go only to the jobwatch on your own computer. Also: one side panel per tab, and list imports can run in several tabs at once. This version adds LinkedIn and Indeed (job-list pages) as a site the extension runs on; the privacy policy is updated.

## Manual test checklist for 0.14.4

For the developer, before submitting 0.14.4 (the earlier checklists below still apply to what they cover):
1. In chrome://extensions, reload the unpacked build: Pip is the toolbar icon and reads clearly at that size. Open the
   panel on a made-up or throwaway application page, press Fill this application (it fills too): Pip reads while it scans and
   cheers once everything is filled. Do not press the form's Submit.
2. Quit jobwatch and open the panel again: Pip is asleep and the panel says jobwatch is needed. Start it, press Check
   again, and the page's actions come back.
3. On the options page, press Test: Pip celebrates; with a wrong token it looks worried.
4. Switch the theme to Dark and look at the panel and the options page once.

## Manual test checklist for 0.13.7

For the developer, before submitting 0.13.7. Built and tested against made-up pages and the demo only (including a real reload
of the extension in the tests' Chromium):
1. Clear the Errors list in chrome://extensions. With a LinkedIn or Indeed job list open, a jobwatch page open and an
   application form scanned, reload the extension, then scroll the list and press Next on the form: no new error.
2. With Read postings automatically on, reload the extension while a read tab is open: the tab closes, the status shows the
   next read after a pause, and Activity has no "no posting text" entry for it.
3. On the form's tab click the icon and fill again; your own Submit is recorded as before.
4. On the jobwatch page that was open, Read posting opens the job in front and reads it; after reloading the page it reads in
   the background again.
5. Read posting on an Indeed job whose pay shows only in its header: the card shows that pay. On one that shows only
   Indeed's "Estimated" pay, the card shows none.

## Manual test checklist for 0.13.6

For the developer, before submitting 0.13.6. Built and tested against made-up pages only; the two pages' words were read from
a real removed LinkedIn job and a real removed Indeed job (read-only, no reading triggered). Reload the unpacked extension and
run the newest jobwatch, with Read postings automatically on:
1. Let automatic reading reach a LinkedIn job whose posting was removed: Activity says "LinkedIn no longer has <title> at
   <company> ("Job id provided may not be valid or the job posting has been removed."): may have closed", the job leaves
   Today with the amber "may have closed" mark, the tab closes, and reading carries on (no stop for the day, no "!").
2. The same for an Indeed job that answers "We can't find this page".
3. A day later (or after Resume and a re-check), the same job is re-checked: Activity says "... still has no page ...: closed".
4. Make a stop happen (sign out of LinkedIn, as in 0.13.5's step 6): Today's amber notice lists the page, linked, with why it
   had no posting, and has "Open the tab"; pressing it brings the kept tab and its window to the front. The link opens the
   job's page in a new tab without the reader's marker, so nothing reads it.
5. In chrome://extensions confirm the permissions and site access did not change from 0.13.5's.

## Manual test checklist for 0.13.5

For the developer, before submitting 0.13.5 (MyGreenhouse). Built and tested against made-up pages only; the real page's job
cards on search and "Recommended jobs" were not inspected (their reader is heuristic, see "Known Issues"). Reload the unpacked
extension, sign in to my.greenhouse.io and run the newest jobwatch:
1. Open my.greenhouse.io/applications, click the jobwatch icon: the panel's lead card says "Applications / MyGreenhouse" and offers Read job list; there is no "Note jobs while I browse" checkbox.
2. Press it. The list scrolls by itself; the result says how many applications there are (45 in the developer's account), how many jobwatch has the same, under another status and is missing, and lists the missing ones with "applied Last week, about <day>".
3. Press "Add N as applied": jobwatch gets them as applied (Applications tab), each with a note naming MyGreenhouse and saying the day is approximate, no reminder; pressing the read again shows them as the same.
4. Open my.greenhouse.io's dashboard ("Recommended jobs") and a job search, press Read job list: the result counts the jobs jobwatch had and lists the boards that are not on the watchlist; confirm each job's title, company, place, pay and posted age came out right in jobwatch (the card reader there is a best guess).
5. In chrome://extensions confirm the site access did not change (nothing for greenhouse.io) and that the extension never clicked anything on the page (here: a job list only; on an application form it presses only Add Another under Work Experience, when your profile has more roles than the form has entries).

Also in 0.13.5, the tab kept for a human check and the busy buttons (made-up pages and the demo only; nothing was run against
real LinkedIn or Indeed). With Read postings automatically on and a LinkedIn account you can afford a check on:
6. Sign out of LinkedIn (or use a private window with the extension allowed) and let one read start: the day stops with the badge "!", and the sign-in page's tab is still open behind your current tab (it did not take focus, and was not navigated away).
7. Open the side panel: the notice says "Auto-read paused: LinkedIn asked for a sign-in..." and has an "Open the tab" button. Press it: that tab and its window come to the front. Sign in there (or pass the check).
8. Press Resume in the panel: the kept tab closes. Repeat steps 6 and 7, then in that tab go to a page of your own on another site (not LinkedIn or Indeed) and press Resume: that tab stays open.
9. Repeat step 6, close the kept tab yourself, open the panel: the notice says the LinkedIn tab was moved or closed and offers "Open LinkedIn's front page", which opens it in a new tab.
10. Leave the day stopped and check the next morning (or set the computer's date a day ahead and wait a minute): the kept tab closes by itself.
11. In the panel's form review, press "Draft with jobwatch" on a question: the button shows a small spinner and "Drafting... 3s" counting each second, and goes back to its text if drafting fails. With the system's Reduce motion on, the spinner is a still dot and the seconds still count.
12. In chrome://extensions confirm the permissions and site access did not change from 0.13.4's.

## Manual test checklist for 0.13.4

For the developer, before submitting 0.13.4 (it carries 0.13.2's feature and 0.13.3's fix). For 0.13.4's re-check, with Read
postings automatically on and a queued LinkedIn job you know is taken down: within a few reads Activity shows "Re-checked N
LinkedIn/Indeed postings: M closed" listing it, the job gets the Closed chip and a notice in Applications' strip, its saved
text is unchanged, and Settings > Applying shows "Reading postings: X of 50 today (R reads, C re-checks)". The same page left
open and signed out must stop the day, not mark anything closed. Also: open jobwatch's page, press Read posting on a job
whose LinkedIn page says "No longer accepting applications": the toast says the posting is closed and was not scored, the card
shows the Closed chip with a small Score anyway, and no spinner runs.

For 0.13.2's feature: An agent must never run auto-read against real LinkedIn or Indeed; its tests use
fake pages. Do this yourself, with an account you can afford to have a check shown on:
1. Build and load unpacked: `python chrome-extension/tools/package.py`, then load `chrome-extension/` in chrome://extensions; run this jobwatch (the branch or the release). Options > Test says "Connected to jobwatch".
2. In jobwatch Settings > Applying, find "Read postings automatically": it is **off**, the limits are in plain words and the risk note is shown. Set Reads a day to 3 and Save.
3. Open Today with the extension loaded: no auto-read line yet. Tick Read postings automatically, Save. Within a minute Today shows "Reading postings: 0 of N today · next in 2m" (N at most 3) with Pause and Off, and the side panel shows the same.
4. Stay on a LinkedIn tab: it must not read ("waiting until you leave LinkedIn or Indeed"). Switch to another site: after the countdown one tab opens behind, closes, and Activity shows "Read <title> at <company> from linkedin.com". Check the new job has its text and that the pause between two reads is 2 to 3 minutes.
5. Press Pause: the line says paused and nothing reads; Resume continues after a new pause; Off turns it off in this browser, Turn on brings it back.
6. After the third read the line says "done for today, back tomorrow".
7. Sign out of LinkedIn (or use a private window with the extension allowed) and let one read start: it must stop for the day with the badge "!" and "Auto-read paused: LinkedIn asked for a sign-in. Resumes tomorrow, or press Resume after you check LinkedIn." on Today, in the panel and in Activity; the tab stays open (in 0.13.5 the panel also offers "Open the tab", and Resume closes it). Sign in again, press Resume.
8. The kill switch: untick the checkbox on the extension's options page: reading stops at once and Today shows "Auto-read is off in this browser."; untick Settings > Read postings automatically in jobwatch: the line disappears.
9. Check the extension's details page in chrome://extensions: only `alarms` and `idle` are new (alarms may show no warning at all) and the site access is unchanged.

## Permissions Justification (working notes)

Each entry matches what the code does (checked against `background.js`, `sidepanel.js`, `options.js`, `passive.js`,
`read-posting.js` and `page-bridge.js` on 2026-11-25; the permissions list is the same as 0.12.0's).

| Permission | Type | Justification |
|------------|------|---------------|
| `activeTab` | permissions | Reads the application form's questions, and fills the ticked fields, only on the tab where the user clicked the extension's icon. Also the only access to a Ladders list (0.13.0): Read the jobs on this list reads it on that tab, after the button is pressed. |
| `scripting` | permissions | Injects the script that finds the form's fields and writes the ticked values into that tab, only after the user clicks the icon and presses Fill this application. Also injects the list reader into a LinkedIn, Indeed or Ladders tab when the user presses Read the jobs on this list, the one function that fills an empty cover letter box when the user presses Fill the cover letter box, the script that presses LinkedIn's Apply button when the user presses Open the company's posting, and (Draft reply) the script that reads the one open LinkedIn conversation when the user presses Draft reply, and types the draft into its message box when the user presses Put in the message box. It clicks nothing there and never presses Send. |
| `storage` | permissions | Saves the jobwatch address and pairing token the user enters on the options page, the list-import page count and the passive-mode checkbox, the job cards passive mode noted until the user imports them, and (in session memory) the answers the user just submitted, with copies of the resume and cover letter attached on that form, until jobwatch has recorded them, and the lines saying what was recorded. |
| `sidePanel` | permissions | Shows the review (each field, where its value came from, and the Fill button) in Chrome's side panel beside the form, so it never covers the page. |
| `alarms` | permissions | (0.13.2) Times the pause between two automatic reads of a job posting and a once-a-minute check that the feature is on, so they survive Chrome stopping the service worker. Reads nothing; used only when the user turned on Read postings automatically (off by default). |
| `idle` | permissions | (0.13.2) Tells whether the user is at the computer, so automatic reading waits while the user is active on a LinkedIn or Indeed tab. Reads nothing but "active, idle or locked", keeps nothing; used only when Read postings automatically is on. |
| `tabs` | permissions | Reads the address (and title) of tabs: the active tab, to choose the side panel's button and to know which site the user is on; the one new tab that LinkedIn's Apply button opens (within two minutes), whose address is given to the user's local jobwatch; and a form's tab after a scan, to notice that the page now looks like a submission confirmation so jobwatch can record the application. For a list import (LinkedIn, Indeed or Ladders) it also moves the user's own list tab to its next page; for Read posting it opens the job in a background tab for the user's own jobwatch and closes it (when automatic reading stops for a sign-in or security check it leaves that tab open, brings it to the front only when the user presses "Open the tab", and closes it on Resume only if it is still on LinkedIn or Indeed), and for a window with no side panel it opens the panel in a popup window. |
| `http://127.0.0.1/*` | host_permissions | The extension's only network access: the jobwatch app the user runs on their own computer (default `http://127.0.0.1:8765`) supplies the user's details, earlier answers and resume, drafts answers, receives imported job cards and records the application. |
| `http://localhost/*` | host_permissions | Same, for a user whose jobwatch address is written as `localhost` instead of `127.0.0.1`. |
| Content script on `https://www.linkedin.com/*` and `https://*.indeed.com/*` | content_scripts matches (a host access, not in `host_permissions`) | Passive mode, off by default and opt-in with a side-panel checkbox: once the user ticks it, when the address is a list of jobs, a small script notes the job cards the page has already drawn (job number, title, company, place, pay, age) and keeps them in the extension's storage on this computer until the user presses Import. With the checkbox off (the default) it reads and stores nothing. It also lets the Read the jobs on this list button reach those two sites' lists, and (`read-posting.js`, 0.13.0) reads a job page's description only when its address ends in `#jobwatch-read`, which only the user's own jobwatch adds; 0.13.4: when it ends in `#jobwatch-recheck` (automatic re-check, same opt-in), it reads only the closed notice and reports closed or open, never the text. |
| Content script on `http://localhost/*`, `http://*.localhost/*` and `http://127.0.0.1/*` | content_scripts matches (the first and last are already in `host_permissions`; `*.localhost` is a match only) | `page-bridge.js`, 0.13.0: lets the Read posting button on the user's own jobwatch page open the posting in a background tab and tells that page when it is read, and what the extension can do (a `ping`). It reads nothing from the page but that request; the service worker refuses any local page that is not the paired jobwatch's address and port. |
| Ladders (`https://www.theladders.com/*`) | none (activeTab only) | **Not in the manifest.** Read the jobs on this list reads a Ladders list only on the tab where the user clicked the icon (activeTab), by injecting the same list reader (`scripting`). No content script, no host permission, no passive mode there. |
| MyGreenhouse (`https://my.greenhouse.io/*`) | none (activeTab only) | **Not in the manifest** (0.13.5; a test guards that `greenhouse` is not in it). The same as Ladders: job lists and the Applications page are read only on the tab where the user clicked the icon, after the button is pressed; the list's own scroll container is scrolled to load its cards, and nothing on the page is clicked. |

No other host permissions are requested. On an application form the extension reads only the active tab after the
user clicks its icon.

**Remote code:** No. All JavaScript ships in the package. jobwatch returns JSON data and a resume file only.

### Permission audit (2026-11-12)

Every permission in `manifest.json` is used by the code. Points to watch in review:

- `tabs` is the broadest. The listing above names each use; `chrome.tabs.get`, `query`, `update`, `onCreated`,
  `onUpdated`, `onActivated` and `onRemoved` are all called.
- `activeTab` is partly overlapped by the LinkedIn/Indeed content-script host access and by `tabs`; it is still used
  for the icon-click case on any other site, so it stays.
- Version 0.9.0's justifications said the extension "cannot read any website except the active tab" and "reads
  nothing from LinkedIn's pages". Both are no longer true from 0.10.0 (passive mode and list import add the
  LinkedIn/Indeed content script). The Privacy policy (`PRIVACY.md`) already says so; keep the dashboard in step.

## Privacy & Data Use

### Data Collection

**Does the extension collect user data?** Yes. It handles it on the user's computer and sends it only to the user's
own jobwatch; the developer receives none of it.

Tick **Personally identifiable information**, **Health information**, **Personal communications** (Draft reply) and
**Website content**. Leave every other type unticked.

| Data Type | Collected? | Transmitted Off-Device? | Purpose | Shared with Third Parties? |
|-----------|-----------|------------------------|---------|---------------------------|
| Personally identifiable information | Yes | No (stays between the page and the user's own jobwatch on the same computer) | Receives the user's name, email, phone, address and other applicant details from jobwatch and writes them into the form. After the user submits, the answered questions (such details included) and a copy of the resume and cover letter attached on the form go back to the user's own jobwatch, which keeps them with the application. | No |
| Health information | Yes | No | Voluntary self-identification answers (e.g. disability status, default "decline to answer") chosen in jobwatch and written into the form when the user ticks that row. Never sent back to jobwatch. | No |
| Financial info | No | | | |
| Authentication info | No | | The pairing token is the user's own credential for their own jobwatch, stored locally and never collected by the developer. | |
| Personal communications | Yes (Draft reply) | No (only to the user's own jobwatch; jobwatch's own setting, off by default, can send it to a cloud model, and the panel says so) | Only when the user presses Draft reply: the other person's name and the text and times of the messages in the one open LinkedIn conversation, given to the local jobwatch to write a draft reply. Not kept by the extension. | No |
| Location | No | | The city and state in the user's details are an address for the form, not the device's location. | |
| Web history | No | | Only the active tab's address, and the address of the one tab LinkedIn's Apply button opens, are used, only to give to the user's own jobwatch; nothing is kept as a history. | |
| User activity | No | | No clicks, keystrokes or mouse movement are recorded. After a scan it only notices which questions the user has answered (to update the panel's list), that the user pressed Submit (or Enter), so it can send the answers as they stood to jobwatch, and which boxes the user changed by hand (the box's value once the user leaves it, never a password, a private number or a date of birth), so jobwatch can offer that answer on the next form; a setting turns the last one off. | |
| Website content | Yes | No (only to the user's own jobwatch) | Reads the form's questions, answer options, current values, the page address, and the company and job title shown on the page; on LinkedIn, Indeed, Ladders and MyGreenhouse lists, the job cards, and on MyGreenhouse's Applications page each application's card (title, company, status, how long ago); with Save this posting to jobwatch, the job text a company's page shows; with Read posting, a job page's description, title and company, and on LinkedIn the pay and posted age shown above it. Sent to the local jobwatch to find earlier answers, draft an answer, import jobs, keep the answers when the user presses Submit (or Next or Continue on a form in steps), and record the application, with a cover letter typed into the form and the resume and cover letter files attached on it, and only the names of other files in the resume's box (no other file is sent). With ATS check and Cover letter the page's company and job title go to the local jobwatch to tell which job it is. | No |

### Data Use Certification

- [x] I do not sell or transfer user data to third parties, outside of the approved use cases.
- [x] I do not use or transfer user data for purposes that are unrelated to my item's single purpose.
- [x] I do not use or transfer user data to determine creditworthiness or for lending purposes.

## Privacy Policy

**Privacy Policy URL**

https://github.com/vinayvobbili/jobwatch/blob/main/chrome-extension/PRIVACY.md

It covers each of the answers above: what the extension reads, what it receives from jobwatch and writes into the
form, what it sends to jobwatch, what it stores, and that the authors run no server.

## Distribution

**Payment**: Free.

**Visibility**: choose one in the dashboard: Public (anyone can find it), Unlisted (only people with the link) or
Private (a Google Workspace domain or named testers).

**Regions**: All regions.

**Mature content**: No.

## Developer Info

**Publisher Name**: already set up on the developer account that publishes attestq (the one-off US$5 fee, 2-Step
Verification, the verified contact email and the trader / non-trader declaration are done; nothing to repeat).

**Contact Email**: the account's verified contact email (set in the dashboard, shown publicly).

**Support URL**: https://github.com/vinayvobbili/jobwatch/issues

**Homepage URL**: https://github.com/vinayvobbili/jobwatch

## Test Instructions (Privacy practices > "Test instructions" for the reviewer)

The extension does nothing without the jobwatch app on the same computer, so the reviewer gets the steps to run it
(no account or sign-in is needed):

The extension fills job application forms from the jobwatch app, which runs on the same computer (free, open source). To try it:
1. Install Python 3.11 or later, then run: pip install jobwatch
2. Run: jobwatch init, then: jobwatch. It opens http://127.0.0.1:8765.
3. In jobwatch, open Settings > Applying and fill in a few applicant details (any made-up name, email and phone). Then open Settings > Browser extension and copy the token.
4. In the extension's options (right-click its icon > Options), paste the token and press Test. It says "Connected to jobwatch".
5. Open any Greenhouse, Lever or Ashby job's application page, for example a job from https://job-boards.greenhouse.io, click the jobwatch icon (the side panel opens) and press "Fill this application". It reads the form and fills the answers it is sure of; the panel shows each field, where its answer came from, and what is left for you. The extension never submits the form; please don't submit it.
6. ATS check and Cover letter (optional): in jobwatch, queue a job (or press Save this posting to jobwatch on its page), set a resume in Settings, then open the job's page and press "ATS check" (a keyword check on the computer, no model) or "Cover letter" (needs a local model set up in jobwatch). "Fill the cover letter box" fills an empty cover letter box on a form, only when pressed, and never submits. The extension sends jobwatch only the page's address, company and job title for these two.
7. Draft reply (optional): it needs a LinkedIn account and an open message conversation, and a local model set up in jobwatch, so a reviewer can skip it. Nothing is read from LinkedIn unless Draft reply is pressed on an open conversation.

8. Job lists and Read posting (optional): they need an account on LinkedIn, Indeed, Ladders or MyGreenhouse (my.greenhouse.io: its Applications page and "Recommended jobs"), so a reviewer can skip them. On a list of jobs (for example theladders.com/recommended after signing in), click the icon and press "Read the jobs on this list": the panel shows the job cards read and what jobwatch made of them. Nothing is read from the list until that press. "Read posting" is a button on a job's card in jobwatch itself (it needs a job that came from a LinkedIn or Indeed alert), and opens that job behind the current tab.

9. Read postings automatically (0.13.2, optional, needs a LinkedIn or Indeed account): in jobwatch, Settings > Applying > "Read postings automatically" is off by default and says, with the limits, that LinkedIn may restrict accounts that look automated. It only does anything once ticked and saved; then, for a LinkedIn or Indeed job that came from an alert and has no posting text, the extension opens that job in a background tab, copies the posting to jobwatch and closes the tab, one job at a time, 2 to 3 minutes apart, at most 25 a day for each site. The side panel shows the state ("Reading postings: 3 of 12 today · next in 2m") with Pause, Resume and Off, and the options page has a checkbox that turns it off in the browser. Reviewers can skip it: it never runs unless turned on, and the `alarms` and `idle` permissions serve only it.

## Version History

| Version | Date | Changes | Status |
|---------|------|---------|--------|
| 0.17.0 | 2026-12-16 (prepared) | Upload: `dist/jobwatch-extension-0.17.0.zip`. Everything since 0.15.3 (rows below marked Unreleased, 0.16.0, plus Read this profile: `profile-read.js`, `profile-keep.js`, `panel-profile.js`). **No new permission, host permission, content script match or data type.** Text changes: detailed description, scripting justification, data-types "Why", `PRIVACY.md`. | Prepared, not submitted |
| Unreleased | 2026-12-22 | Rescan fills what it finds still empty on a page the person already pressed Fill on (same fill path as the Fill button; nothing pressed, held pay still waits for the click) (`panel-drafts.js`, `panel-fill.js`). **No new permission, host permission, content script or data type.** | Not submitted |
| Unreleased | 2026-12-22 | Cover letters on the go: a form with a cover letter field (a box or an upload labelled so) gets a Cover letter card; the Fill press puts in the job's letter, or has the user's own jobwatch draft one first (`POST /ext/cover` with `peek` or `reuse`), types it into an empty box or attaches it as a PDF to an empty upload, and shows it to read before Submit (`panel-cover.js`, `panel-cover.css`, `panel-fill.js`, `panel-summary.js`, `background.js`). A form with no such field makes no call. Never presses Submit, Save, Next or Continue. **No new permission, host permission, content script or data type.** | Not submitted |
| Unreleased | 2026-12-22 | When a form's company and title fit several jobs in the user's jobwatch, the resume card lists them and asks which one the form is for (`panel-resume.js`, `background.js`: `POST /ext/choose` to the user's own jobwatch); Fill no longer saves the posting again meanwhile (`panel-fill.js`). **No new permission, host permission, content script or data type.** | Not submitted |
| Unreleased | 2026-12-22 | An Education entry's From and To (Actual or Expected) year boxes are filled from the start and end year in the person's own profile (`logic-entries.js`, `logic-plan.js`, `page-write.js`). **No new permission, host permission, content script or data type.** | Not submitted |
| Unreleased | 2026-12-22 | A resume build refused because jobwatch doesn't track the job offers "Save the posting and tailor one" in place of Try again; the company and title a posting was saved by are the ones later calls name the job with; the panel says Fill presses a section's Add or Add Another (an empty section shows Add). **No new permission, host permission, content script or data type; the single-purpose and scripting text above already names the Add button.** | Not submitted |
| Unreleased | 2026-12-18 | Fill adds one Websites entry per website link in the user's details (never LinkedIn) and one Languages entry per language in the profile, with levels from the form's own list (`more-entries.js`), and attaches registered certificate files beside the resume where the upload box asks for certifications. **No new permission, host permission, content script or data type; the scripting justification above names the added sections and the certificate files.** | Not submitted |
| Unreleased | 2026-12-16 | "Pages to read" (list imports) is also on the options page (`list-pages.js`, shared with the side panel), and a finished list import says "Read N of M pages" with a link to change it. **No new permission, host permission, content script or data type.** | Not submitted |
| Unreleased | 2026-12-16 | Workday's My Experience, continued: Role Description from the role's own profile bullets, Education (School and Field of Study search boxes: three letters, Enter, the one matching entry; Degree list; a second Education entry added with Add Another only for a person with more than one degree), dates in see-through and single MM/YYYY boxes, a ticked "I currently work here" no longer counts as still to fill, what the page refused is listed with why, Rescan moved under the top card, and a "Copy what jobwatch sees" button (the form's structure on the clipboard with every value and name removed; nothing sent). New files `workday.js`, `structure.js` (injected with page.js on the tab the person pressed Fill or Copy on). **No new permission, host permission or data type: the education is read from the person's own jobwatch profile and used only to fill the form; the Add Another press is also allowed under an Education heading (single-purpose and scripting justification above says Add Another).** | Not submitted |
| Unreleased | 2026-12-15 | Workday's My Experience step: each Work Experience entry is named by its heading (also one beside the fields' box), filled from the profile's work history, the school search box is left to the person, a resume the page already lists as uploaded is never uploaded again, and after Fill the extension presses the page's Add Another once per missing role and fills each new entry (`add-entry.js`, `grow-entries.js`, `panel-entries.js`; a setting, on by default; the only press it makes, never Save, Continue or Submit). **No new permission, host permission, content script or data type; the single-purpose and scripting justification text above says the Add Another press.** | Not submitted |
| Unreleased | 2026-12-14 | A submitted application is recorded when the form's last step already thanked the applicant: only a confirmation the page did not show at the press of Submit counts (`page.js`, `logic.js`, `background.js`). A box laid over a button is read by its `aria-label`. When nothing confirms a Submit, the panel asks "Did you submit?" with **Mark as applied** and **Not yet** (`panel-unsure.js`, `panel-unsure.css`). **No new permission, host permission, content script or data type.** | Not submitted |
| 0.16.0 | 2026-12-12 (manifest only) | The jobwatch 0.16.0 release moved the manifest; the extension's code is 0.15.3's. Not submitted. | Not submitted |
| 0.15.3 | 2026-12-10 | Upload: `dist/jobwatch-extension-0.15.3.zip`. See "What's new (0.15.3)". Carries 0.15.2's security fixes (hidden fields and frames, a Submit counts only from the user's own press). **No new permission, host permission, content script or data type.** | Submitted, in review |
| 0.15.1 | 2026-12-06 | 0.14.4 plus Read posting reading only a tab jobwatch opened (0.15.0) and the cover letter as a PDF (0.15.1). | Published (approved and live 2026-12-06) |
| 0.14.4 | 2026-12-04 (prepared) | Upload: `dist/jobwatch-extension-0.14.4.zip`, replacing 0.14.3. Pip, jobwatch's mascot: new toolbar and store icons (`tools/make_icons.py`), the page's own drawing copied into `pip.js` and `pip.css` (`tools/make_pip.py`) for the panel and options page, new store images. `/ext/ping`'s `mascot` (from the user's own jobwatch) hides it, kept in `chrome.storage.local`. Importing the jobs seen while browsing now shows a spinner with the seconds. **No new permission, host permission or content script.** | Ready to submit (not submitted) |
| 0.14.3 | 2026-12-04 (prepared) | Upload: `dist/jobwatch-extension-0.14.3.zip`, replacing 0.14.2. `read-posting.js` reads the pay chip and posted age a LinkedIn job page shows above its description (`topCard`) and sends them as `pay` and `posted` on `/ext/posting` (`background.js`, `auto-reader.js`); an older jobwatch ignores them. **No new permission, host permission or content script.** | Ready to submit (not submitted) |
| 0.14.2 | 2026-12-04 (prepared) | Upload: `dist/jobwatch-extension-0.14.2.zip`, replacing 0.14.1. `page.js` reads radio buttons and checkboxes drawn as `role="radio"` boxes around an input hidden from screen readers, and radio groups with no input; `readLegal` (`logic.js`) answers a work authorization or sponsorship question only on a plain wording; a submit keeps every answered field but the voluntary ones, across a form's steps, with the resume and cover letter attached (`background.js`, `page.js`); the panel lists required and legal questions left blank and shows what was recorded. Needs a jobwatch that takes `files` on `/ext/submitted` for the files (an older one records as before). **No new permission, host permission or content script.** | Ready to submit (not submitted) |
| 0.14.1 | 2026-12-04 (prepared) | Upload: `dist/jobwatch-extension-0.14.1.zip`, replacing 0.14.0. Security fix: `isSecretField` (`logic.js`) keeps password, one-time-code, security-answer, social security and card fields out of every scan (`page.js`) and out of past-answer matches. No manifest change but the version. | Ready to submit (not submitted) |
| 0.13.7 | 2026-12-03 (prepared) | Upload: `dist/jobwatch-extension-0.13.7.zip`, on top of 0.13.6. A reload or update no longer leaves errors on open pages: `read-posting.js`, `passive.js`, `page-bridge.js`, `page.js` and `job-lists.js` see that `chrome.runtime.id` is gone and stop (no message, listener, observer or timer), and a newly injected `page.js` replaces the stranded copy. `background.js` (`runtime.onInstalled` with `update`) and `startup` drop a page that was being read (`dropOrphaned`): no strike toward the day's stop, and its tab is closed only if its id, job and `#jobwatch-read` / `#jobwatch-recheck` marker are as opened. Also `read-posting.js` keeps the pay an Indeed page shows above its description as a "Pay:" line (never an estimate). **No new permission, host permission or content script.** | Prepared (not submitted; the developer approves) |
| 0.13.6 | 2026-12-03 (prepared) | Upload: `dist/jobwatch-extension-0.13.6.zip`, on top of 0.13.5. `read-posting.js` knows a removed posting's page (`GONE_FRAGMENTS`, the same list as jobwatch's `closed_phrases.GONE_FRAGMENTS`, and HTTP 404/410), looks once more after 0.8 s, and reports it as `gone`; `auto-reader.js` sends it to `/ext/read-report` as `outcome: gone` and it no longer counts toward the two-pages-in-a-row stop. A stop keeps the pages that led to it (`pausedPages`: the job's own address, title, company, why), which the page bridge passes to jobwatch's Today (LinkedIn and Indeed https addresses only), and jobwatch's page may now ask for "Open the tab" (`autoReadOpenTab` through the bridge, the paired jobwatch only, as Pause and Resume). **No new permission, host permission or content script.** | Prepared (not submitted; the developer approves) |
| 0.13.5 | 2026-12-01 (prepared) | Upload: `dist/jobwatch-extension-0.13.5.zip` (`python chrome-extension/tools/package.py`), on top of 0.13.4. MyGreenhouse (my.greenhouse.io) for Read the jobs on this list: its "Recommended jobs", job search and Applications page (`job-lists.js`: job and application card readers, the list's own scroll container scrolled to load the rest; `listMode`, `LIST_SITES` and `LIST_FEATURE` in `logic.js`; the panel's Applications view with an "Add N as applied" button, `addApplications` in `background.js` calling the new `POST /ext/add-applications`). Reached through activeTab like Ladders: **no new permission, host permission or content script**, no `greenhouse` in the manifest (a test guards it). The panel offers it only to a jobwatch that lists `list-mygreenhouse` in `/ext/ping`. Data types and certifications unchanged; `PRIVACY.md` names MyGreenhouse. Not tried against the real signed-in site's job-search and dashboard cards (the Applications page's structure was read from the real page; the manual checklist is "Manual test checklist for 0.13.5"). Also in 0.13.5, still **no new permission**: when automatic reading stops for a sign-in or security check, `auto-reader.js` leaves that tab open and records its id in `chrome.storage.session` (`autoReadKept`, one per site); the panel's "Open the tab" (`autoReadOpenTab`, from the extension's own pages only) focuses it with `tabs.update` and `windows.update`; Resume or the next day closes it with `tabs.remove` only if the id matches and its address (read through the existing `tabs` permission) is still on that site. The panel's busy buttons show the existing spinner and a seconds counter. | Prepared (not submitted; the developer approves) |
| 0.13.3 | 2026-11-28 (prepared) | Upload: `dist/jobwatch-extension-0.13.3.zip`, replacing 0.13.2 (never submitted; everything in its row below is in 0.13.3). Closed postings: Read posting reads the page's top card as well as its text and sends the notice's words with `closed: true` (`closed_text`); one list of wordings shared with jobwatch's server; an open-looking page is read once more after 0.8 s for a notice drawn late; the page bridge passes `not_scored`, `scoring` and `reopened` on to jobwatch's page, which showed "scoring it now" for a posting the server had found closed. **No new permission, host permission or content script.** | prepared |
| 0.13.2 | 2026-11-28 (prepared) | Upload: `dist/jobwatch-extension-0.13.2.zip` (after 0.13.0 is approved; 0.13.1 is separate). Read postings automatically (`auto-read.js` scheduler, `auto-reader.js` service-worker loop, `/ext/read-queue` and `/ext/read-report`, a status line with Pause / Resume / Off in the side panel and on jobwatch's Today, a kill switch on the options page; off by default, opt-in in jobwatch's Settings). **New permissions: `alarms`, `idle`.** No new host permission, no new content script. Limits: one job at a time, a random 2 to 3 minute pause, 25 a day per site and 50 in all, stops for the day at the first sign of trouble. Data types and certifications unchanged; `PRIVACY.md` has a new paragraph. Not yet tried against real LinkedIn or Indeed (the developer's manual checklist is in "Manual test checklist for 0.13.2"). | Prepared (not submitted; waits for 0.13.0) |
| 0.13.0 | 2026-11-25 (prepared) | Upload: `dist/jobwatch-extension-0.13.0.zip` (built with `python chrome-extension/tools/package.py`; 81,098 bytes, 21 files, nothing else is in it). Ladders lists for Read the jobs on this list (`job-lists.js` already read Ladders; the panel, `listMode` in `logic.js` and the service worker now offer it, reached through activeTab: **no new permission and no new host**, no `theladders.com` in the manifest; the panel offers it only to a jobwatch that lists `list-ladders` in `/ext/ping`). Also in this version, first submitted with it: Read posting (`read-posting.js` on the LinkedIn/Indeed content-script entry, `page-bridge.js` on the local addresses, a background tab, the capability `ping`, and a fallback for an older extension), ATS check and Cover letter, the panel as a popup window for installed web apps, Draft reply (frames, shadow roots, InMail, message bubble). Permissions and `host_permissions` are the same as 0.12.0; the content scripts changed (see "Paste blocks for 0.13.0"). The privacy practices answers (data types, certifications) are unchanged; the privacy policy (`PRIVACY.md`) now names Ladders. | Published (listing shows 0.13.0, updated 2026-11-26) |
| 0.12.0 | 2026-11-17 (submitted), live 2026-11-18 | Covers 0.11.0 (below), which was never submitted. Upload: `dist/jobwatch-extension-0.12.0.zip` (65,245 bytes, 19 files). Side panel redesign: a lead card chosen from the tab's address and title (`pageContext` in `logic.js`) with the page's one action, every action as a dimmable tile in Apply / Messages / Jobs groups, a paired-status chip in the header, and a System / Light / Dark theme kept in `chrome.storage.local` and set on the options page (`look.js`). Same buttons, same messages to the service worker, no new permission (the `tabs` permission already gave the tab title; it is used only to read a company, role or conversation name for the card, and is never sent anywhere). Draft reply: reads the one open LinkedIn conversation when the user presses the button, shows jobwatch's draft with warnings and "check this" notes and whether it was written on this computer, and types it into the message box (never presses Send). Adds Personal communications to the data-use ticks and the privacy policy's LinkedIn messages paragraph. Also in 0.12.0: the side panel shows a spinner with elapsed seconds while a draft or import runs, and the project's fonts; Draft reply finds the open thread on the current LinkedIn page, says when your message is last and offers a follow-up; list-import fixes (the board lookups have a time budget, the extension keeps its worker alive and says what to do when jobwatch doesn't answer). No new permission. Built and tested against a demo page only (`demo/linkedin-messages.html`), not yet against the real LinkedIn. | Published (2026-11-18, replaced by 0.13.0) |
| 0.11.0 | | Never submitted; folded into 0.12.0. List import reads the card's visible title, and drops LinkedIn's screen-reader text ("Selected, ...", the title said twice) from titles; the import summary shows jobwatch's own coverage and says when a list was imported before. Setup text (side panel, options page, README) says to run `jobwatch`, which now opens the app. | not submitted |
| 0.10.0 | | Passive mode and list import for LinkedIn and Indeed job lists (adds the LinkedIn/Indeed content script), one side panel per tab, list imports run in parallel (one per tab). LinkedIn/Indeed list import, passive mode off by default, one side panel per tab, parallel list imports. New promo video: https://youtu.be/cILjM1IF4ZQ. Upload: `dist/jobwatch-extension-0.10.0.zip`. Paste blocks and screenshots 5 and 6 ready; submitted for review 2026-11-14. | Published (live, nothing pending as of 2026-11-17) |
| 0.9.0 | 2026-11-10 | First submission: fills Greenhouse, Lever and Ashby forms from details and earlier answers, drafts, resume attach, records the application, LinkedIn Apply handoff. | Published |

Fill in the 0.10.0 date from the dashboard. The 0.9.0 date is the listing's "Updated" date.

## Review Notes

- 0.10.0 submitted for review 2026-11-14; live.
- 0.12.0 submitted for review 2026-11-17 (auto-publish when approved; the host-permission banner warned of an in-depth review); live 2026-11-18.
- 0.13.5 prepared 2026-12-01 (MyGreenhouse lists and Applications page, via activeTab; no manifest change but the version);
  2026-12-02 added to it: the tab left open for a human check with an "Open the tab" button, and a spinner with seconds on the
  panel's busy buttons. Still no manifest change (no new permission, host or content script), so it needs no extra Web Store review.
- 0.13.6 prepared 2026-12-03: removed postings are an answer, not a stop for the day; the stop lists its pages on jobwatch's
  Today with "Open the tab". No manifest change but the version.
  Not submitted: the developer approves that separately.
- 0.13.7 prepared 2026-12-03: no errors from the scripts a reload or update leaves on open pages, and an Indeed posting's
  header pay is kept. No manifest change but the version. Not submitted.
- 0.13.3 prepared 2026-11-28 in place of 0.13.2 (the same, plus a closed-posting fix that adds no permission, host permission or
  content script: it reads the same page's top card and passes jobwatch's answer on to jobwatch's own page).
- 0.13.2 prepared 2026-11-28, to be submitted after 0.13.0 is approved (0.13.1 is separate). Notes to the reviewer: it adds two
  permissions, `alarms` and `idle`, and nothing else in the manifest (no host permission, no content script). The feature they
  serve, reading LinkedIn and Indeed postings by itself, is off by default, needs the user's own opt-in in their local jobwatch
  Settings (which shows the limits and a warning that LinkedIn may restrict accounts that look automated), is slow and capped
  (one job at a time, a random 2 to 3 minutes apart, 25 a day per site, 50 in all), stops for the day at the first sign of
  trouble and has a kill switch; text goes only to the user's local jobwatch. Test instructions step 9 shows where it is.
- 0.14.4 prepared 2026-12-04: Pip the mascot (icons, panel, options page, store images). No manifest change but the
  version. Not submitted: the developer approves that.
- 0.13.0 prepared 2026-11-25; published (listing updated 2026-11-26). Notes to the reviewer, if the dashboard has a field for them (the test
  instructions above are the field for this): the extension's permissions and host permissions are unchanged; since 0.12.0
  it adds two content-script entries (`read-posting.js` on LinkedIn/Indeed, acting only on a page jobwatch opened with
  `#jobwatch-read`; `page-bridge.js` on local addresses, passing one request to the service worker, which refuses any
  page but the paired jobwatch) and reads Ladders lists on the tab where the user clicked the icon (activeTab).

### Known Issues / Limitations

- 0.13.5 (prepared, not submitted): MyGreenhouse. The Applications page's cards are read by their real structure
  (`div.application-card`, `a.application-card__title-control`, the list in `div.applications-list__scroll-area`, which loads
  its cards as it scrolls). The job cards of a job search and of the dashboard's "Recommended jobs" were seen only as text and
  links (`/jobs/<board>/<id>`), so their reader is a best guess (the smallest block around a job's link with four or more
  lines and no other job's link): check it on the real page. The page gives only "Applied · Last week", so the day applied is
  approximate and jobwatch says so in the note. Built and tested against made-up pages only (`demo/mygreenhouse-*.html`,
  `tests/fixtures/lists/mygreenhouse_*.html`, `tests/test_extension_e2e.py`).
- 0.13.0 (prepared, not submitted): ATS check and Cover letter. Two
  new tiles in the Apply group (`ats`, `cover`), shown only when jobwatch's `/ext/ping` lists those features. Pressing
  one sends the local jobwatch the page's address plus the company and title the page shows (`pageInfo` in
  `background.js`, read with the existing `page.js` on the page the user is on; LinkedIn and Indeed pages are not read),
  through the new `POST /ext/ats` and `POST /ext/cover` (documented in `API.md`); the other `/ext` calls that find a job
  (`context`, `resume`, `tailor`, `draft`) now send the same two fields, so jobwatch can match an alert job to the
  company's own site by company plus title when exactly one open job fits. ATS check is jobwatch's local keyword check
  (no model); the letter is written by jobwatch's local model (unless the person set `reply.backend: chat`, and the panel
  says which) and kept with the job as a version. Fill the cover letter box (`fillCover`, an in-page function injected
  only on that press with `logic.js` and `page.js`, the same pair Fill this application injects) writes into a textarea
  whose label says cover letter, only if it is empty unless the person presses Replace; it never touches a file input,
  never clicks anything and never submits. No new permission, host or content script. When submitting: the single
  purpose (adds "and, when asked, checks the resume against the job's posting and drafts a cover letter with the local
  app, which the user may put in the form's cover letter box"), the scripting justification (one more injected
  function, after the user presses Fill the cover letter box, that fills that one box), the Website content row (the
  company and title shown on the page go to the local jobwatch for these two buttons), the privacy policy
  (`PRIVACY.md`, updated) and the "What's new" text. Built and tested against made-up pages only
  (`demo/cover.html`, `demo/cover-file.html`, `tests/test_extension_e2e.py`), not yet against a real application form
  with the unpacked extension.

- 0.13.0 (prepared, not submitted): Read posting. jobwatch's Queue/Today card button opens a LinkedIn or Indeed job
  in a new tab with `#jobwatch-read` in its address; the new content script `read-posting.js` (added to the existing
  LinkedIn/Indeed content-script entry in `manifest.json`, so no new permission or host) reads that page's description only
  then, sends it to the local jobwatch through the service worker (`readPosting` in `background.js`, `POST /ext/posting`
  with `indeed` or `linkedin` + `text`) and closes the tab. This is the first time the extension reads a job's description
  on LinkedIn/Indeed: when submitting, update the dashboard's host-permission and content-script justifications (the two
  paragraphs above already carry the new wording; the 1,000-character box needs the first one), the Website content row
  of the data-use table (job descriptions on LinkedIn/Indeed), the privacy policy (updated in `PRIVACY.md`), and the
  "What's new" text. Built and tested against made-up pages only (`tests/test_read_posting.py`), not yet against a live
  sign-in with the unpacked extension.
  Read posting also (same unreleased version) opens that tab behind the one the person is on, and tells jobwatch's page
  when it is read so the page updates one card instead of reloading: a second, tiny content script `page-bridge.js`
  on `http://localhost/*`, `http://*.localhost/*` and `http://127.0.0.1/*` (the hosts `host_permissions` already
  covers, so no new install warning) passes the page's request (`readInBackground` in `background.js`, which refuses any
  page not on the paired jobwatch's local address and port, and opens only LinkedIn or Indeed job addresses, with
  `tabs.create({active: false})`) and the answer back. It reads nothing from the page. When submitting, add it to the
  content-script justification below ("a content script on the user's own local jobwatch page, so the Read posting
  button there can open the posting without taking the user away from the page").
  The bridge also asks the service worker a `ping` on load, which answers `capabilities: ['readInBackground']`, and
  writes that to the page (`<html data-jobwatch-caps>`), so jobwatch's page, which is served by the latest jobwatch and
  often newer than the Web Store build, reads in the background only with an extension that can; an older one (which
  answers "unknown message") gets the tab in front as before, with a one-time hint to update or reload the extension.
  No new permission, host or message beyond `ping`; nothing sensitive is in its answer.

- 0.12.0 does nothing when the toolbar icon is clicked in an installed web app's window (LinkedIn's PWA): Chrome offers
  no side panel there and `background.js` swallowed the error. Fixed in 0.13.0:
  the click now opens the same panel (`sidepanel.html?tab=<id>`) as a 420 px popup window beside the app window, one per
  tab, focused instead of duplicated, closed with its tab; ordinary windows keep the side panel. `panelHome` and
  `panelBounds` in `logic.js` decide; no new permission. Checked in a real PWA window (LinkedIn's) on 2026-11-19 after
  reloading the unpacked extension: the click opens the popup panel.
- 0.12.0's Draft reply answered "No conversation is open (0 editable boxes, 0 messages)" with a LinkedIn message bubble
  plainly open: LinkedIn now draws the bubble inside an open shadow root (`#interop-outlet`), which the page queries in
  `reply.js` stopped at. Fixed in 0.13.0: `reply.js` walks open shadow roots
  (`deepAll`, `closestDeep`, `holds`, `activeDeep`) to find the box, read the messages and fill the reply; the demo page
  has a `?shadow` shape and the e2e test covers it. Checked against the live feed page's `#interop-outlet` on 2026-11-20.

- 0.12.0's Draft reply answered "No conversation is open (0 editable boxes, 0 messages)" on an InMail thread in
  Messaging (2026-11-23). A fresh Messaging tab read fine with the 0.12.0 selectors (an InMail thread and an ordinary
  chat), so the failing read had looked at a document with no box at all. Hardened in 0.13.0:
  `draftReply` and `fillReply` in `background.js` now inject `reply.js`
  into every frame of the tab (`allFrames`, the same access `activeTab` already grants; `pickRead` and `pickFill` in
  `logic.js` take the frame that holds the conversation), look once more after 1.5 s when nothing shows yet, and
  `reply.js` falls back to structure when LinkedIn's class names are gone (a paragraph in a list item or log region
  outside every box and form; sender from the profile link in the message header). A failure now also says how many
  frames were looked at. No new permission, host or content script, so no new store wording. Demo page shapes
  `?inmail`, `?bare` and `?frame` and the e2e test cover them. The user reloads the unpacked extension at
  `chrome://extensions` (the reload button on jobwatch's card), then reloads the LinkedIn tab.

- 0.12.0 told a LinkedIn page that is not Messaging (the feed, a profile) "IDLE / Nothing to do on this page" even
  though Draft reply works from a conversation open in the message bubble. Fixed in 0.13.0:
  `pageContext` gives those pages a "LinkedIn" lead card (kind `bubble`) that says "Have a recruiter's
  message open in the bubble? Draft reply reads it." with the Draft reply tile lit. Panel text only; no new permission.

- 0.13.0, Ladders lists (`job-lists.js` reads Ladders; `listMode` in `logic.js` says when a tab is one; `importList` in
  `background.js` injects the reader and moves the tab to the next page like Indeed's): reached through `activeTab`
  only. Chrome keeps activeTab's grant across a same-site page load, so the next page can be read; if it is not, the
  panel says "Chrome stopped the reading on page N: click the jobwatch icon there and import again" and imports what
  was read. `/ext/ping`'s new feature `list-ladders` gates the button, so an older jobwatch (which would put Ladders'
  pay estimate in a job's pay) offers none. Built and tested against a made-up page only (`demo/ladders-jobs.html`,
  `tests/test_extension_e2e.py`); **not yet checked on a real signed-in Ladders list with the unpacked extension**:
  do that before submitting (click the icon on theladders.com/recommended, press Read the jobs on this list).
- The 0.10.0 content script on LinkedIn and Indeed is a new host access (adds a "broad host access" review and
  possible in-depth review). The paste blocks above are the 0.10.0 answers; the 0.9.0 claim "reads nothing from
  LinkedIn" is gone.
- Draft reply (0.12.0) reads message text, so the data-use form gains Personal communications and the "never
  messages" wording is gone from the justifications above (the single purpose, scripting, host permission and content
  script blocks all name Draft reply). Checked by hand on a real LinkedIn InMail thread on 2026-11-17: it finds the
  open thread (role, aria-label and `data-view-name` hooks, not generated class names), drafts on the local model, and
  says when the user's message is the last one.
- The store takes at most five screenshots; there are six. Upload 1, 2, 3, 5 and 6; drop 4 (pairing).
- A reviewer may ask why `tabs` and `scripting` are needed beyond `activeTab`: answered in the blocks above.

### Rejection History

None.
