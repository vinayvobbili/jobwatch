# Coaching

The Coaching tab in `jobwatch ui` helps you get ready for the hunt. It has four sections, picked from the tiles
under its title:

- **Resume** checks your own resume (the one set in Settings) and says, for each check, that it passes or the one
  thing to fix.
- **Profile** is a checklist for what people find when they look you up: GitHub and LinkedIn.
- **Skills** lists what your matching jobs ask for that your resume doesn't show, with courses to learn it. It is
  what the Skills tab was: see [Skills to build](skills.md). The old `#skills` address opens it. Each gap also gets a
  practice project (below).
- **Roles** shows which kinds of role fit you: your scored jobs grouped by kind, with each kind's fit, pay and main
  gaps.

## Roles

Every job with a fit score counts, grouped by the kind of role its title names ("Data engineering", "Security
engineering"). Each kind is a card with:

- its **average fit** (the ring) and how many of its jobs are strong fits (75 or more), and its best score;
- its **typical pay**: the middle of the pay ranges its postings list, where they list one;
- its **main gaps**: what those jobs' fit scores found missing most often, named as the Skills section names them;
- its **best matches**, each opening the job.

No number here asks a model: they all come from the scores you already have. Naming the kinds does, when AI is set
up: only the job titles are sent, once per title, and what it said is kept (`coaching/role-kinds.json`). New titles
are asked about with the kinds already named, so they land in them. With no AI, title patterns name the kinds
(software engineering, security, AI and ML...), and the chip at the top says which did. **Group again** names them
afresh. The prompt is **Kinds of role** in Settings > AI & fit scores > Prompts. A kind with fewer than three scored
jobs is listed apart, under "Too few jobs to tell yet".

## Practice projects

Each skill gap in the Skills section (and each "other gap", from its **Practice project** button) gets one small,
concrete project that would give real evidence of the skill: something you can link to or walk through in an
interview. **Steps** opens it in a large window: what to do, what to show when it's done, and **New idea** for a
different one.

With AI set up, the projects are written for your gaps and the titles you want (never your resume), several in one
call, and kept (`coaching/practice.json`), so they're never asked for again. With no AI, a plain starter idea shows,
and isn't kept: set up AI later and you get one written for the skill. The prompt is **Practice projects**.

Tick a project when you've done it; the tick is kept on this computer. A tick never adds anything to your resume: the
gap closes only when your resume itself shows the skill, in your own words.

## Resume

Each check is a card: a green **Looks good**, an amber **To fix** with one concrete step, or **Not yet** when there is
nothing to judge (no matching jobs, no resume scores). **Why it matters** opens the longer advice in a large window;
the arrow keys step between the checks.

| Check | What it looks at |
| --- | --- |
| Two pages at most | The pages in your PDF (an estimate from the words for a Word or text file) |
| Bullets show impact | How many bullets say what changed because of your work, against those that only name a duty |
| Recent work first | Whether your newest role comes first |
| Covers what your jobs ask for | How much of what your matching jobs ask for most your resume shows (70% is the goal) |
| Easy for software to read | Contact details as text, standard headings, symbols that come out as boxes (the ATS check's own reading) |
| What screeners noticed | The resume scores kept with your tailored resumes: their average, and what they missed most |

Judging a bullet is reading free text, so a model does it: the one you set up in Settings, in your `llm.order` (or the
chat's model). The card at the top says who read it ("Read by Claude", say). With no AI set up, simple patterns read
the bullets instead (a number or a result verb counts as impact; the years beside each role give their order), and
the card says "Read by pattern matching". A model's reading is kept until your resume changes; **Check again** asks
afresh. Your resume goes only where your own model settings send it, as everywhere else in jobwatch.

## Profile

A checklist you tick, in two groups: GitHub (a public project that shows your skills, a README, pinned repos, a short
bio) and LinkedIn (a headline that names the job you want, an About section, featured work, your recent projects, a
skills list, Open to work, contact details). **Why** on each item opens the longer advice.

Beside it, **Show these, if they're true of you** lists the skills your matching jobs ask for most that your resume
doesn't show yet, and **Your strengths to feature** the ones it does show that are asked for often.

jobwatch never opens LinkedIn or GitHub: you tick what you've done, and the ticks are kept on this computer, beside
your jobwatch data (`coaching/profile.json`).

## Changing the advice

Every word of the advice lives in small files you can edit, in `jobwatch/data/coaching/`:

- `resume.yaml`: each check's title, what it says when it passes or needs fixing, and the longer reading;
- `profile.yaml`: the checklist's groups and items;
- `terms.yaml`: the words explained when you point at them (written `[[Term]]` in the other two).

Keep each `id` as it is: the code finds a check by it, and your ticks are saved under it. The model's instructions are
the **Resume coach** prompt in Settings > AI & fit scores > Prompts.
