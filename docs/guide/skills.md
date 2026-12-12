# Skills to build

[← jobwatch guide](README.md)

Which skills do the jobs you're going after ask for that your resume doesn't show, and where can you learn
them in the time you have?

```
jobwatch skills                     # gaps across today's matches and your applications
jobwatch skills --timeline month    # week, month, quarter (default) or any
jobwatch skills --all               # also the skills your resume already shows
```

The Skills section of the [Coaching](coaching.md) tab in `jobwatch ui` shows the same, with a timeline switch, and
each job's details link to it from the gaps it lists.

Skills are ranked by demand: how many of your matching jobs mention one, with a must-have that a fit score
found missing counting three times. Each comes with:
- curated courses and certifications from the official pages (AWS, Linux Foundation, DeepLearning.AI,
  Hugging Face, OWASP...), each with a rough time and marked if it's longer than your timeline;
- searches on LinkedIn Learning, Coursera, edX and, for AI skills, DeepLearning.AI;
- with a timeline of a quarter or more, certificate programs at colleges near you.

Fit-score gaps no course closes (a clearance, citizenship, a degree, travel) are listed apart, and so are
must-haves asking for years of something: a course gives you something concrete to point to, not the years.

```yaml
learning:
  timeline: quarter       # week, month, quarter or any
  near: Denver            # for colleges nearby; default: the first city in filters.locations
  jobs: 5                 # example jobs listed with each skill
```

The chat knows the top gaps too ("what should I learn this month?"), and a job's details list the skills
that posting asks for that your resume doesn't show.

## Gaps your profile already covers

A fit score reads only your resume file, never resume-kit's fact library (`profile.yaml`) or your stories. A
skill your profile states but your resume leaves out is scored a gap in job after job. `profile-gaps` reads the
gaps of every scored job, pulls out the skill and tool names they ask for, counts the jobs that list each, and
checks each name against your profile's facts (by id) and your resume's text:

```
jobwatch profile-gaps                      # three lists, 15 names each, most jobs first
jobwatch profile-gaps --job 4012345        # one job's gaps, with the scorer's reason for each
jobwatch profile-gaps --resume rebuilt.pdf # check a rebuilt resume before it replaces yours
jobwatch profile-gaps --format json --min-jobs 5 --top 30
```

- **In your profile, not on your resume**: fix candidates. Pick the fact into your base resume.
- **On your resume, still a gap**: the scorer wants more than the name (a depth, daily use, a number), so
  listing it again won't help; a fact that shows the depth will, if it's true.
- **In neither**: real gaps. Add one to your profile only when it's true.

It reads `profile.yaml` next to the watchlist, else in resume-kit's content folder (`--profile` for another).
Gaps no resume line closes (a clearance, a degree, travel) are left out, and so are personality traits ("positive
mindset", "team player", "passion for ..."): a resume can't show them, so they aren't gaps (see [Personality traits
are not requirements](fit-scores.md#personality-traits-are-not-requirements)). Nothing is scored, sent or changed.
