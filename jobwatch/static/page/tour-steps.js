"use strict";
// What the demo's tour (tour.js) lists for each tab. Plain words, made-up names only. A step with `sel` has a Show me
// button that scrolls to that part of the tab and rings it; a step with `go` has a button that opens that tab.
// TOUR_ORDER is the way Next leads. A test keeps every key here a tab of the page.
const TOUR_ORDER = ["today", "queue", "applied", "interviews", "referrals", "company", "comps", "coaching", "insights",
  "activity", "settings"];

const TOUR = {
  today: { title: "Today", mood: "waving",
    lead: "Welcome! These jobs are made up, from five pretend companies. Here is where a real day starts.",
    steps: [
      { t: "Read a job card: its fit ring says how well it matches the sample resume, and Why and Gaps say what it is based on.", sel: ".cards .card" },
      { t: "Look at the tiles on the left: how many jobs are in view, and how many are strong fits.", sel: ".hero" },
      { t: "Narrow the list with the search box and the chips, such as Fit 80+ or Remote.", sel: ".fbar" },
      { t: "Press Queue on a card you like. It moves to the Queue tab, and Undo is one click away." },
      { t: "Open Ask Pip, bottom right, and ask about today's jobs. In the demo it gives a fixed sample answer." },
    ] },
  queue: { title: "Queue", mood: "focused",
    lead: "The jobs you chose to apply to wait here, ready to prepare.",
    steps: [
      { t: "Each card is a job you queued. Open Details to read the whole posting and see the gaps.", sel: ".cards .card" },
      { t: "Press Prepare on a card to see how a tailored resume and cover letter are made, and checked against the posting." },
      { t: "Apply opens the company's own page. jobwatch never submits anything for you." },
    ] },
  applied: { title: "Applications", mood: "counting",
    lead: "Every application, from applied to offer, in one table.",
    steps: [
      { t: "The bar shows the pipeline: how many applications are at each stage.", sel: ".pipeline" },
      { t: "Press a status to show only those, such as Interviewing or Rejected.", sel: ".status-filter" },
      { t: "Sort by any column. Open a row to read its notes, what you sent and when to follow up.", sel: ".table-wrap" },
    ] },
  interviews: { title: "Interviews", mood: "studying",
    lead: "Coming up, soonest first, with prep for each one.",
    steps: [
      { t: "Each card shows the time, the people and the round. Open one to see the whole note.", sel: ".grid-cards .card" },
      { t: "Open its prep sheet from the Start here chip, and practise the questions it lists." },
      { t: "Look at the rounds on the card: recruiter screen, take-home, panel. Add the next one when it is set." },
    ] },
  referrals: { title: "Referrals", mood: "waving",
    lead: "People you know at the companies you watch, so you can ask before you apply.",
    steps: [
      { t: "The legend says how well you know each person. Cards group them by company.", sel: ".ref-legend" },
      { t: "Open a person to draft a short, polite message. It is only a draft: you send it yourself.", sel: ".ref-people" },
      { t: "Rate a contact Use or Skip, so you remember who answers fast." },
    ] },
  company: { title: "Company", mood: "detective",
    lead: "Everything about one company in one place.",
    steps: [
      { t: "Type Initech and press Enter, or pick it from the list.", sel: ".jump" },
      { t: "See its jobs, your application, the people you know, its health and the pay you were told." },
    ] },
  comps: { title: "Comps", mood: "counting",
    lead: "Your live opportunities side by side, so a good offer is easy to tell from a pleasant call.",
    steps: [
      { t: "Each card scores one opportunity: pay, fit, stage and who you know. Compare them in a glance.", sel: ".cmp-cards" },
      { t: "The weights say what counts most. Press Why to see how a ranking was reached.", sel: ".why-btn" },
      { t: "The pay gauge shows where the offer sits in the range, and what was asked for." },
    ] },
  coaching: { title: "Coaching", mood: "studying",
    lead: "Resume, profile and skills, checked against the jobs you look at.",
    steps: [
      { t: "The score shows how a resume reads to a screening tool, and what to fix first.", sel: ".coach-score" },
      { t: "Switch between Resume, Profile and Skills at the top.", sel: ".coach-nav" },
      { t: "In Skills, see which requirements keep coming up across jobs that you don't show yet." },
    ] },
  insights: { title: "Insights", mood: "excited",
    lead: "How your search is going, from four months of made-up applications.",
    steps: [
      { t: "Pick a date range with the chips at the top.", sel: ".datebar" },
      { t: "The tiles show how many applications became interviews and offers.", sel: ".ins-tiles" },
      { t: "Follow the flow of where applications went, from applied to the end.", sel: ".ins-flow" },
    ] },
  activity: { title: "Activity", mood: "reading",
    lead: "What jobwatch did, and when. Nothing happens behind your back.",
    steps: [
      { t: "Read the log. Each line says what ran and what it changed.", sel: ".panel" },
      { t: "In your own jobwatch, board checks, scores and mail reads show here with their results." },
    ] },
  settings: { title: "Settings", mood: "tinkering",
    lead: "Your search, your look and your rules. Changes here only touch the sample data.",
    steps: [
      { t: "Open Settings, UI and switch between Light, Dark and System. Try Wide width too.", sel: ".snav" },
      { t: "Look through the cards: titles, places, pay, companies and AI. Nothing here leaves this computer.", sel: ".settings-grid" },
      { t: "When you are done, press Exit demo at the top. Your own jobwatch is just as you left it." },
    ] },
};

const TOUR_ABOUT = {
  what: "This is jobwatch with sample data, so you can see every part of it before you give it anything of yours.",
  made: [
    "Five pretend companies (Acme, Globex, Initech, Umbrella, Hooli) and their jobs, pay and postings.",
    "A made-up resume, applications at every stage, interview rounds, pay notes and contacts.",
    "Stories and prep sheets for the Initech panel, and four months of applications for Insights.",
  ],
  safe: [
    "It runs from a temporary folder. It never opens your own watchlist, store or files.",
    "It is a second jobwatch on its own address, so your saved settings are kept apart.",
    "It sends nothing: no messages, no applications, no notifications.",
  ],
  off: [
    "No model is called. Fit scores and the chat answer are fixed samples.",
    "No company job board or website is reached, so Check for new jobs is hidden.",
    "Anything you change is thrown away when the demo ends.",
  ],
  leave: [
    "Press Exit demo in the strip at the top. You return to your own jobwatch, and the sample folder is deleted.",
    "Fold the tour with the minus button, or hide it for good from its foot.",
  ],
};
