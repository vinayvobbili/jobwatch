/**
 * What a jobwatch server would answer, canned for the demo: one made-up person's applicant details, and for each
 * made-up application the pay suggestion, the drafts and the cues. Everyone and everything here is invented.
 * There is no model in this page: every draft below was written in advance, and the page says so.
 */
(function () {
  'use strict';

  // jobwatch's Settings > Applicant details (the extension's DETAIL_FIELDS keys)
  const details = {
    first_name: 'Jordan', last_name: 'Lee', email: 'jordan.lee@example.com', phone: '(555) 010-4242',
    city: 'Boulder', state: 'CO', country: 'United States', linkedin: 'https://www.linkedin.com/in/jordan-lee-example',
    work_authorized: 'Yes', needs_sponsorship: 'No', veteran: 'I am not a protected veteran',
  };

  // the resume jobwatch attaches: a tiny made-up text file standing in for the tailored PDF
  const resume = {
    name: 'Jordan_Lee_resume.pdf', type: 'application/pdf',
    text: '%PDF-1.4\n% A made-up resume for the jobwatch demo: Jordan Lee, Platform Engineer, Boulder, CO.\n%%EOF\n',
  };

  const apps = {
    initech: {
      // `url`: the address the window shows and the panel reads (a made-up job on a hosted form's usual address)
      company: 'Initech', title: 'Platform Engineer', page: 'initech.html', url: 'https://jobs.lever.co/initech/4f2a9c1e/apply',
      // jobwatch/paysuggest.py's answer for a posting listing $140,000 to $160,000 and no target set
      pay: { value: 150000, why: "The posting's range is $140,000 to $160,000, so I chose the midpoint, $150,000." },
      drafts: {
        // a one-line fact: only what a quoted line of the resume supports, the line on the tag's hover
        'run production systems': { answer: '5 years', fact: 'Ran production systems for five years at Umbrella Corp.' },
        'proud of': {
          answer: 'At Umbrella Corp I moved 30 services from hand-run deploy scripts to one shared pipeline. ' +
            'I wrote the first version, then paired with each team to move their service over. ' +
            'Releases stopped needing a person on call to babysit them. ' +
            "I'd bring the same approach to Initech's platform team.",
        },
      },
      cues: {
        'best work': [
          'Story "The quiet on-call week": wrote the runbook the whole team used.',
          'Resume: "Paired with 6 teams to move their services to the shared pipeline."',
          'Resume: "Ran a weekly open hour for questions about the build system."',
        ],
      },
    },
    globex: {
      company: 'Globex', title: 'Senior Site Reliability Engineer', page: 'globex.html', url: 'https://jobs.ashbyhq.com/globex/7c2e/application',
      pay: { value: 165000, why: "The posting's range is $150,000 to $180,000, so I chose the midpoint, $165,000." },
      drafts: {
        // drafted from the earlier answer when it is the suggested edit (`from`); the tag names that answer
        'running production systems': { answer: 'Six years; for the last two I have led the on-call rotation', from: 'Six years, the last two leading the on-call rotation' },
        'proud of': {
          answer: 'The project I am proudest of is the shared deploy pipeline at Umbrella Corp. ' +
            'I built the first version, then moved 30 services onto it one team at a time. ' +
            'My part was the design and the pairing: each team shipped its own move with me beside them.',
        },
      },
      cues: {},
    },
  };

  // Two samples written for the demo, to show the kind of change an earlier answer makes to a new draft. Neither is
  // made from the visitor's own edit: the page says so where it shows them.
  const samples = {
    without: 'I led a move to a shared deploy pipeline at Umbrella Corp and helped teams adopt it.',
    with: 'I led the move to a shared deploy pipeline at Umbrella Corp. Releases went from a two-hour, hand-watched ' +
      'job to fifteen minutes that nobody had to babysit, and I paired with each team so they owned their own move.',
  };

  // the edit the tour offers in one click on Initech's years answer (the visitor may type their own instead)
  const edit = 'Six years, the last two leading the on-call rotation';

  globalThis.TRY_DATA = Object.freeze({ details, resume, apps, samples, edit });
})();
