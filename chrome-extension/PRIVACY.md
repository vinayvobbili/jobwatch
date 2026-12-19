# jobwatch for Chrome: privacy policy

**What it reads:** apart from passive mode below, only the tab where you click the jobwatch icon, and only after you press **Fill this application**
in the side panel that opens. The side panel itself shows only what the extension read from that tab.
It reads the form's questions, their answer options and the values already in the fields, the page's address, and the
company and job title shown on the page. After that it also notices your own clicks and typing on that form, only to
see which questions now hold an answer, so the panel can stop listing them as needing you; what you click or type is not
kept or sent because of this.

**LinkedIn and Indeed job lists:** only when you press **Read the jobs on this list** on a LinkedIn or Indeed list of jobs (a
search, "Jobs based on your preferences", "Jobs for you"), it reads each job card on that list: the job's number on the
site, its title, company, place, pay and how long ago it was posted. It scrolls the list to its end and presses its
Next button (or opens its next page), at a human pace with random pauses of a few seconds, up to the number of pages
you set in the panel (4 by default, at most 10), and sends those cards to your own jobwatch. Nothing else on those
pages is read, and nothing is sent anywhere else.

**Ladders job lists:** the same button works on a list on theladders.com ("Recommended Jobs", a search), and reads the same
fields: the job's number, title, company, place, pay (Ladders' own estimate), how long ago it was posted, and the address
of the job's page on Ladders, which jobwatch keeps only as a reference. Unlike LinkedIn and Indeed, the extension has no
script that runs on Ladders and no access to it of its own: it reaches the list only on the tab where you clicked the jobwatch
icon, and only after you press the button. Passive mode does not run on Ladders. Nothing else on the page is read, and
nothing is sent anywhere else.

**MyGreenhouse job lists and Applications page:** the same button works on my.greenhouse.io's "Recommended jobs", a job
search and your Applications page. On a job list it reads the same fields from each job card (the job's number and the
Greenhouse board its link names, title, company, place, pay and how long ago it was posted). On the Applications page it
scrolls the list's own scroll area to load its cards and reads each application's card: its title, company, status
("Applied") and how long ago you applied. Like Ladders, the extension has no script that runs on MyGreenhouse and no access
to it of its own: it reaches the page only on the tab where you clicked the jobwatch icon, and only after you press the
button. It clicks nothing on the page (never Apply, Dismiss or Save). Your own jobwatch compares the applications with its
records and shows which are missing; it records them as applied only when you press the separate **Add as applied** button,
which sends the same rows back to your own jobwatch. Passive mode does not run on MyGreenhouse. Nothing else on the page is
read, and nothing is sent anywhere else.

**Passive mode (off by default; you turn it on with a checkbox in the side panel):** on LinkedIn and Indeed, a small script
runs in the pages you browse there. When the address is a list of jobs, it notes the job cards the page has already
drawn, with no scrolling, clicking or opening of anything by the extension: the same fields as above (the job's number
on the site, title, company, place, pay and how long ago it was posted), and nothing else from the page. It keeps them,
once per job, in the extension's storage in Chrome on this computer, up to 1000 jobs. They stay there and are sent
nowhere until you press **Import** in the side panel ("N jobs seen while browsing"); then they go to your own jobwatch,
the same as an imported list, and are deleted from the extension. With the checkbox off (the default), the script reads and stores nothing.
Removing the extension deletes what it kept.

**LinkedIn job pages:** apart from a list you import, passive mode's job cards, a job page jobwatch's Read posting button opened (next paragraphs), or the one conversation you ask a reply for (below), it reads nothing from LinkedIn's pages: no title, company,
description or page data. From a LinkedIn tab it takes only the address, for the job's number. When you press **Open the company's posting**, it presses
LinkedIn's Apply button (the one that opens the company's own site, never Easy Apply or anything that submits), and
then gives the address of the tab that opens, with the job's number, to your own jobwatch. For that it uses the `tabs`
permission, to see the address of that one new tab (opened within two minutes of the press) and of the active tab.
On a company's page, **Save this posting to jobwatch** sends your jobwatch the page's address and the job text the page
shows, only when you press it. **Fill this application** does the same for a job your jobwatch doesn't track yet, when
resume-kit is set up there, so it can tailor a resume for that job (it adds the job as one to apply to, never as
applied); a page with no job text and a link jobwatch can't read adds nothing.

**Read posting (LinkedIn and Indeed job pages):** a job jobwatch has from an alert email has no posting text, and those two
sites show a posting only to a signed-in browser. When you press **Read posting** on a job's card in your own jobwatch, jobwatch
opens that job's page in a new tab with `#rp-read` (with an older extension, `#jobwatch-read`) added to its address. The extension reads a LinkedIn or Indeed page
only when its address ends that way, which only that button adds (on every other page of those sites the script does nothing).
On that page it reads the job's description (its text, without the rest of the page), the job's title and company as the
page shows them, on LinkedIn the pay and how long ago the job was posted as shown above the description, and whether the site says the posting is closed (LinkedIn's "no longer accepting applications", Indeed's "expired"). It gives them, with the job's number from the
address, to your own jobwatch, shows a small banner on the page, and closes the tab. Nothing else on the page is read, nothing
is kept by the extension, and it never clicks anything. If the page asks you to sign in or shows a captcha, the banner says so and
nothing is sent. So that this tab opens behind the page you are on, a small script also runs on addresses of your own computer
(localhost, 127.0.0.1): it passes jobwatch's Read posting request to the extension and the answer back, reads nothing else from
that page, and the extension answers only your own jobwatch.

**Reading postings by itself (off by default):** if you turn on **Read postings automatically** in your own jobwatch's Settings
(and have not turned it off in the extension), the extension does what Read posting does without your pressing the button, for
jobs your jobwatch picks (it asks your jobwatch for the next one). It opens that LinkedIn or Indeed job in a tab behind your
others, reads the same things (the description, title, company, pay, posted age and whether the posting is closed), gives them to your own
jobwatch and closes the tab. It is slow and small by design: one job at a time, a random pause of 2 to 3 minutes, at most 25 a day
for each site and 50 a day in all, only while you are not using LinkedIn or Indeed, and it stops for the day at the first sign of
trouble. It never signs in, scrolls, clicks or follows a link. Nothing is sent to the developer or a third party and there is no
analytics: the extension keeps only today's counts, its on, paused or off state and the keys of jobs it tried, in its local Chrome
storage. It uses the `alarms` permission to time the pause between two reads and the `idle` permission to read only while you
are away or on another site; neither reads anything. LinkedIn may restrict accounts that look automated: you can turn it off
anytime, in the side panel, in jobwatch, or in the extension's options.

**LinkedIn profile (Read this profile):** only when you press **Read this profile** in the side panel, on the LinkedIn
profile (linkedin.com/in/...) of someone who will interview you, and only on that tab, the extension reads that page's
name, headline and Experience text and gives them to your own jobwatch on your computer. jobwatch keeps only their current
title and what it makes them (recruiter, hiring manager, peer or executive) for the interview rounds that name them, not
the page. Nothing is sent to the developer or a third party, nothing is read until you press the button, and no other
profile or LinkedIn page is read.

**LinkedIn messages (Draft reply):** only when you press **Draft reply to this conversation** in the side panel, on a
LinkedIn conversation you have open, it reads that one conversation as it is on the screen: the other person's name as the
page shows it, and the text and times of the messages that are already there. It does not scroll, open another conversation,
read your message list or anything else on LinkedIn (a profile only when you press Read this profile, below), and it keeps nothing: the text goes to your own jobwatch, which
writes a reply from it. The side panel shows the draft, jobwatch's warnings and what to check, and says whether the draft
was written on your computer. Only when you then press **Put in the message box** does the extension type the draft into
that conversation's message box (it asks first if the box already has text). It never presses Send, or any other button
on LinkedIn: you read it and send it yourself. By default jobwatch writes the reply with its model on your computer, and the
conversation goes nowhere else. If you turn on `reply: {backend: chat}` in jobwatch's watchlist, jobwatch asks its chat
model instead, and with the chat set to Claude the conversation (with your resume text and your tracked notes for that
company) is sent to Anthropic by jobwatch, not by the extension; the side panel then says the thread was sent off your
computer. That is a setting in jobwatch, off by default.

**ATS check and Cover letter:** only when you press **ATS check** or **Cover letter** in the side panel, on a job's page. The
extension sends your own jobwatch the page's address and the company and job title the page shows (taken from the page's
own title and headings, the same two values it already reads when you press Fill this application; on LinkedIn and Indeed
pages it sends only the address), so jobwatch can tell which job you mean.
jobwatch checks the job's resume against the posting's keywords on your computer, or has its model on your computer draft
a letter from the posting, your resume and your stories, and keeps the letter with the job. If you turn on
`reply: {backend: chat}` in jobwatch's watchlist, the chat model writes the letter instead, and the panel says so. To offer
**Fill the cover letter box**, the extension looks at the page's form fields for one labelled as a cover letter, and keeps
nothing; only whether such a box exists, and whether it is empty, leaves the page, and that goes only to the side panel. Only when you press **Fill the cover letter box**
does it type the letter into that box, if it is empty (replacing text is a separate press), and it never presses Submit or any
other button.

**What it receives, and writes into the form:** from your own jobwatch, your applicant details (name, email, phone,
address, links, work authorization, and the voluntary self-identification answers you have set there), your answers to
earlier applications, the job's resume file and, when you press **Attach as a PDF**, your cover letter as a PDF. It writes the sure ones, and the ones you choose, into the form you
are looking at when you press Fill this application (or Fill, for an answer you add after), and
nothing else, and only into fields you can see: never one the page hides (off the page, see-through, clipped, a dot, or
in a hidden frame). The site's own scripts can read a field as soon as it is filled, as they can what you type, so a
suggested answer reaches the page before you check it; the form is sent only when you press its Submit button.

**What it never reads:** password, passcode and one-time-code fields, security answers, social security, national ID,
passport and driver's license numbers, bank account and payment card numbers, and dates of birth, told by the field's type, autocomplete or label. Their values are not read, sent,
stored or filled.

**What you type by hand:** when you type or choose an answer yourself in a field of a form the panel is open on (the
browser's own change to a box, not the extension's fills), the extension sends that question and your answer, a moment
after your last change, to your own jobwatch, which keeps it with that application so the next form's same question can
be offered from it. It is not a record of keystrokes: only the box's value after you finish with it, and never a
password, a private number, a date of birth, a voluntary self-identification question, a file, a cover letter or a tick
box. It goes nowhere else and to no model. **Remember what I type by hand** in the extension's Settings (on by default)
turns it off; then only the form as it stands when you press Submit is kept. With the answer goes what the box held
just before you first touched it (a suggestion, say), so the side panel's **Learned from you** list can show what you
changed. That list is read from your own jobwatch; **Edit** and **Don't reuse** there change what later forms are
offered, not the record of what you sent.

**Where what it reads goes:** only to your own jobwatch, which runs on your computer (`http://127.0.0.1`, or
`localhost`). The extension sends it the page's address, the text of a question you ask it to draft together with your
other written answers on that form (so a draft doesn't repeat them; jobwatch adds up to three of your earlier answers
to related questions from its own records, never pay, work authorization, self-identification, consent or background
ones, and sends that prompt to the model you set in jobwatch; if you turn on **Draft written answers
automatically** in the extension's Settings, off by default, or answer **Yes, always** or **Just this form** when the
panel first asks, each empty essay, one-line or choice question, with its choices, is sent this way as the form is
read, without a press; never a self-identification, work authorization, sponsorship, pay or consent choice (a
desired-pay box instead gets a figure jobwatch works out on your computer from the posting's range and your target,
with no model call; your floor never goes on the page; with Settings > **Wait for my click** > Pay, on by default,
that figure, and with Self-identification ticked those answers, are not written to the page at all until you press
**Put in form** on the side panel's card, since some sites save a box as soon as it changes); when
jobwatch's model runs on your computer, so nothing leaves it, this happens without asking. Each answer jobwatch
drafts is put into that empty field on the form and marked there for you to check; it is not submitted), and, when you press the form's Submit (or its
Next or Continue, on a form in steps), every question the form has answered, with the answer as it stood (your
contact details and a pay figure included; never the voluntary self-identification questions, a password, a private
number or a date of birth), which jobwatch keeps in that job's application package; once the page shows it went through, also the
company and job title, a cover letter you typed or pasted into the form, and a copy of the resume and cover letter
files attached on it (no other file is read: not a photo or a transcript), so the application is recorded with what
was sent; and the job cards of a list you import; and, when you press Draft reply, the text of the open LinkedIn conversation and the other person's name; and, when you press Fill this application, ATS check or Cover letter, the company and job title the page shows (so jobwatch can tell which of your jobs the page is). What jobwatch does with a draft request, such as which language
model it asks, is set in jobwatch, not in the extension. The extension's authors run no server and receive nothing.
With each read of a form it also sends jobwatch the wording of the form's questions and of the earlier questions you
answered (never an answer, a legal or private-number question, your details or an id), so jobwatch's model can say
which earlier question a question asks again in other words; that model is the one you set in jobwatch (the one on
your computer by default).

**A form framed from another site:** a form is read with the access Chrome gives the extension for the tab where you
clicked its icon, which doesn't reach a frame from another site. When a form sits in such a frame (an employer's page showing its application form from another company's site), the side
panel names that site with an **Allow** button, and only that press asks Chrome (which shows its own prompt) for that
one site. It is then used like the tab you clicked, only when you press Fill; remove it on the extension's details
page.

**What it stores:**
- **In Chrome, on this computer:** the server address and token you enter in the options page; the number of pages
  and the passive-mode choice you set in the panel; the automatic-drafting, remember-what-I-type, theme, text size and
  **Wait for my click** choices; the essay answers drafted or typed in
  the panel (until the browser closes, so a rescan keeps them); and the job cards passive mode noted, until you import them.
- **In the browser's session memory, until you close the tab or the browser:** the answers captured when you press
  Submit, and the copies of the resume and cover letter attached on the form, until the application is recorded; and
  the few lines that say what was recorded, which the side panel shows.

**What it presses:** on an application form, only the page's own Add Another button under Work Experience, once for each
role in your jobwatch profile that the form doesn't have yet (at most 10), after you press Fill and unless you turn it
off in the options page; the same for an Education list, only when your profile has more than one degree. It never
presses Save, Continue, Next, Back, Submit, Apply or Delete, and removes nothing.

**Your schooling and work description:** Fill types into a form's School, Degree, Field of Study and Role Description boxes
what your own jobwatch profile (profile.yaml on your computer) says: your education and the first bullets of each role.
They are read from your own jobwatch, written into the page you pressed Fill on, and go nowhere else.

**Copy what jobwatch sees:** a button in the side panel puts the form's structure on your clipboard when you press it, with
every value, name and file name taken out (what is left is tags, ids and the form's own labels). Nothing is sent anywhere
by the extension; you paste it where you choose.

**What it doesn't do:** it never submits a form for you, has no analytics, no tracking, no advertising, no sale or
transfer of data, and no reading of any other site (passive mode runs only on linkedin.com and indeed.com).

Questions or issues: <https://github.com/vinayvobbili/jobwatch/issues>
