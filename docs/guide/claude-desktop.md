# jobwatch in Claude Desktop

[← jobwatch guide](README.md)

For anyone who is looking for work and doesn't write software. No terminal, no code: you install one file and
then talk to Claude. The example below is a nurse; teachers, electricians and accountants use the same steps.

![Four steps: download one file, drag it onto Claude Desktop's Extensions page, install and say what job you want, then say "open jobwatch" for its page in your browser](images/claude-desktop-install.svg)

## What you need

- The **Claude desktop app** on a Mac or a Windows PC, up to date and signed in. The website and the phone app
  can't run this extension.
- The internet the first time it starts: Claude Desktop then fetches what the extension runs on (including its own
  copy of Python). You install nothing else, and never open a terminal.
- At work, on a Team or Enterprise plan, your organization may have extensions turned off. If you see no
  **Extensions** in the app's settings, ask whoever manages Claude there.

## Install (once)

1. Download
   [jobwatch.mcpb](https://github.com/vinayvobbili/jobwatch/releases/latest/download/jobwatch.mcpb).
2. In the Claude desktop app, open **Settings → Extensions**. (If Settings has no Extensions row, open
   **Settings → Desktop app** and choose **Manage** beside Extensions.)
3. Drag the downloaded file onto that page. Claude shows what it is; choose **Install**, and confirm.
   Double-clicking the file usually opens the same window.
4. Leave the one setting, **Watchlist file**, as it is.
5. Start a new chat and say what job you're looking for. Or say "open jobwatch" and set up on
   [its page in your browser](#the-page-in-your-browser) instead.

Claude shows a [warning before you install](#the-warning-when-you-install), explained below. The first start can
take a minute. If the first chat doesn't offer jobwatch's tools, quit Claude Desktop, open it again and try once
more.

## The warning when you install

Claude's notice reads: "Installing will grant this extension access to everything on your computer. Any developer
information shown has not been verified by Anthropic..." Both points are true, so here is what you're agreeing to.

- **Access to everything.** jobwatch is a program on your computer that runs with your account's permissions, as
  [any desktop extension does](https://claude.com/docs/connectors/custom/add-unlisted). It could reach whatever you
  can. What follows is what its code does. Claude doesn't restrict it to that.
- **Not verified.** Anthropic hasn't checked who made it. All the code is open at
  [github.com/vinayvobbili/jobwatch](https://github.com/vinayvobbili/jobwatch) (MIT license). The file you download
  is small: it names the jobwatch release to fetch from [PyPI](https://pypi.org/project/jobwatch/), which also
  brings in open-source libraries written by others. Download it only from the link above.

**On your computer** it reads your search settings, your resume, its own record of your applications, and files you
point it to (what you sent with an application, or a LinkedIn connections export). It keeps its files in the
`.config/jobwatch` and `.local/share/jobwatch` folders of your home folder. If you turn on its Reminders setting on
a Mac, it also adds your follow-ups to Apple Reminders.

**Online:**

- The first start downloads Python, jobwatch and those libraries.
- To find jobs it reads employers' job boards and careers pages, and types your job titles into the search of boards
  too big to read whole. To find an employer's board it tries job-board services and the company's own website. It
  also opens job links you give it, and links in job alert emails you ask it to import. Those sites see your internet
  address and that jobwatch is asking. It doesn't send them your resume or your notes.
- Only if you turn them on in its settings file: pay lookups on Levels.fyi, and reading job alerts from your mailbox.

**AI services:**

- Claude is one. What you type, and what jobwatch's tools answer (which can include lines of your resume, your
  notes, pay and contacts' names), is part of your chat and goes to Anthropic.
- As installed, jobwatch calls no other online AI. When it writes a draft itself, it asks an AI model running on your
  computer (or at an address you set), if you have one.
- Extras you add yourself can use Google's `agy` tool: the `reply.followup_agy` setting for follow-up drafts, and
  the separate resume-kit add-on for tailored resumes.

**What it doesn't do:**

- It never applies, submits or sends anything. You press Submit, and you send every email.
- It has no account and reports nothing about your use to its author.
- It doesn't open LinkedIn or Indeed pages. The exception is the tracking links in Indeed's alert emails, which it
  follows to learn a job's real address. (Version 0.14.0 and older could still open such a page in a few cases where
  you gave it the link.)
- It works only when Claude uses one of its tools (Claude asks you first unless you've chosen to always allow it),
  or while [its page](#the-page-in-your-browser) is open, which you start by asking for it. The page is reachable
  from this computer only, and stops when Claude Desktop quits.

You can [switch it off or remove it](#updating-turning-off-and-removing) at any time.

## Your first chat

Say what you want in your own words. For example (Marisol and every employer here are made up):

> I'm a registered nurse looking for work around Maplewick, Oregon, or remote. Titles like registered nurse or RN,
> no travel jobs, at least $78,000 a year. I'd like to watch Fernhollow Regional Health and Tansy Creek Clinics.
> Here's my resume: ...

Claude saves your search, looks for each employer's careers page and starts watching it. (Saving titles, places,
pay and your resume from the chat needs a version newer than 0.14.0.) Then ask, as often as you like:

- "Check for new jobs and show me the best few."
- "Save the step-down job to apply to."
- "I applied to it today."
- "What am I waiting to hear back on?"
- "I have an interview on Tuesday. Help me get ready."
- "The list has too many manager jobs. Leave those out."

## The page in your browser

Say "open jobwatch" in the chat. jobwatch's page opens in your web browser, with buttons instead of chat: Today's
jobs, the ones you saved to apply to, your applications and Settings. It shows the same search and the same jobs
as the chat, because both read the same files.

- **The first time**, the page walks you through four short steps: about you and your resume (a PDF, Word or text
  file), the jobs you want, the companies to watch, and two optional extras. Skip any of them; the chat can fill
  them in too.
- **It runs while Claude Desktop is open.** When you quit Claude Desktop the page stops; say "open jobwatch" again
  next time. Saying it while the page is running just opens it again.
- **It is on your computer only**, at an address like `jobwatch.localhost:8765`. Nothing on the internet can reach
  it, and other websites can't read it.
- **If you also run jobwatch yourself** (`jobwatch ui`) on the same files, Claude opens that one. One over other
  files is left alone, and this page takes the next free address.
- **The jobwatch extension for Chrome**, if you use it: on the page, open Settings → Applying → Browser extension,
  copy the token (and the server address, if it says to), and paste them into the Chrome extension's options.

## If an employer isn't found

Not every careers site can be watched. Open one of the employer's job postings in your browser, copy its address
and paste it into the chat: that is often enough to find the right board. If it still isn't, you can track any job
you apply to by pasting its link or its text. [Why company boards](boards.md) lists the careers systems jobwatch
reads.

## What the extension doesn't do

It ranks jobs by your titles, places, pay and keywords, without the numbered fit scores jobwatch can add with more
setup (an AI you set up in the page's Settings: on a Mac, a Claude API key pasted there). Ask Claude to read a
posting beside your resume instead. It doesn't fill in application forms, and it checks the boards when you ask, or
on the page's schedule while the page is open.

## Pay

jobwatch compares pay by the year. If you think in hourly pay, say so: Claude can work out the yearly figure (an
hourly rate times 2,080 for full time). Jobs that list no pay are still shown.

## Updating, turning off and removing

- **Update:** the file you installed doesn't update itself. Download it again and open it.
- **Off for one chat:** click **+** in the chat, find jobwatch under **Connectors** or **Plugins**, and switch it off.
- **Off for good:** on the **Extensions** page you [installed it from](#install-once), switch jobwatch off or remove
  it.
- **Your files** stay after you remove it. To delete them too, delete the `.config/jobwatch`, `.local/share/jobwatch`
  and (if there) `.cache/jobwatch` folders in your home folder. On Windows that is your folder under `C:\Users`; on
  a Mac, press Command-Shift-period in Finder to see these folders. If you also use jobwatch's page in your browser,
  these are its files too.

## More

To have the page running even when Claude Desktop is closed, jobwatch can also be installed on its own, which
takes a short setup in a terminal: see [Get started](../../README.md#get-started).
