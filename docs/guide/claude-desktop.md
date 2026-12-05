# jobwatch in Claude Desktop

[← jobwatch guide](README.md)

For anyone who is looking for work and doesn't write software. No terminal, no code: you install one file and
then talk to Claude. The example below is a nurse; teachers, electricians and accountants use the same steps.

## Install (once)

1. Download
   [jobwatch.mcpb](https://github.com/vinayvobbili/jobwatch/releases/latest/download/jobwatch.mcpb).
2. Open the file. Claude Desktop shows what it is; choose **Install**. If opening it does nothing, drag it onto
   Claude Desktop's **Settings → Extensions** page.
3. Leave the one setting, **Watchlist file**, as it is.
4. Start a new chat.

You don't need to install anything else: Claude Desktop sets up what the extension runs on by itself. The first
start needs the internet and can take a minute.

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

Claude asks your permission before it uses a jobwatch tool. jobwatch never applies for you and never sends
anything: you press Submit, and you send every email.

## If an employer isn't found

Not every careers site can be watched. Open one of the employer's job postings in your browser, copy its address
and paste it into the chat: that is often enough to find the right board. If it still isn't, you can track any job
you apply to by pasting its link or its text. [Why company boards](boards.md) lists the careers systems jobwatch
reads.

## Pay

jobwatch compares pay by the year. If you think in hourly pay, say so: Claude can work out the yearly figure (an
hourly rate times 2,080 for full time). Jobs that list no pay are still shown.

## Where your information is kept

- Your search, your resume (when you share it) and your list of applications are files on your computer, in the
  `.config/jobwatch` and `.local/share/jobwatch` folders of your home folder.
- jobwatch itself only reads the public job boards of the employers you watch, and looks up the ones you name.
- What you type in the chat, and what jobwatch's tools answer, is part of your conversation with Claude.

## Updating and removing

The file you installed doesn't update itself: to get a newer version, download it again and open it. Removing the
extension in **Settings → Extensions** leaves your files where they are.

## More

jobwatch also has a page in your browser with buttons instead of chat. It takes a short setup in a terminal: see
[Get started](../../README.md#get-started).
