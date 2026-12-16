# jobwatch for Windows: privacy policy

jobwatch runs on your own PC. Its authors run no server for it and receive nothing from it: no account, no
analytics, no tracking, no advertising, and no sale or transfer of data.

**What it keeps, and where:** your watchlist and settings (`%USERPROFILE%\.config\jobwatch`), the jobs it found, your
applications, notes, resumes and drafts (`%USERPROFILE%\.local\share\jobwatch`), and a cache of fetched postings
(`%USERPROFILE%\.cache\jobwatch`). All of it stays on your PC. Uninstalling the app keeps these folders, so a
reinstall picks up where you left off; delete them yourself to remove your data. The app's own log is removed with
the app.

**What it connects to, and why:**
- The job boards on your watchlist (company career sites such as Greenhouse, Lever or Workday, and Hacker News'
  "Who is hiring?" thread), to read their public job listings. It only reads; it never applies or submits anything.
- Only if you turn on an AI feature (fit scores, chat, drafts) and choose a cloud model with your own key: that
  provider (for example Anthropic's Claude API or Google's Gemini API) receives the posting and the parts of your
  resume and notes the feature needs, under that provider's own terms. A model on your own PC sends nothing.
- Only if you set up reading job alert emails over IMAP: your own mailbox, with credentials you provide.

The page itself is served from your PC at `http://jobwatch.localhost:8765` and is reachable only from this PC.

Questions or issues: <https://github.com/vinayvobbili/jobwatch/issues>
