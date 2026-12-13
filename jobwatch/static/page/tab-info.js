"use strict";
// -- About this tab: the "i" beside every tab's title opens a large dialog that says, in plain words, what the tab is
// for, what you can do on it, a tip or two, and where the guide goes deeper, with the matching tutorial video when there is
// one. The words live here, in TAB_INFO (one entry per tab, the keys of the nav buttons' data-tab; a tab names its videos by
// key, and a test keeps both in step). The videos themselves (title, length, YouTube id, GitHub address) are one list,
// jobwatch/data/videos.json, which the page reads from /api/videos when the dialog opens. A video is not requested until its Watch
// button is pressed, so opening the page or the dialog sends nothing to YouTube or GitHub. The lines are made up and generic.
// TAB-INFO-START
const TAB_INFO_DOCS = "https://github.com/vinayvobbili/jobwatch/blob/main/docs/guide/";
// A video's `youtube` id (11 letters, digits, - and _) plays in a privacy-friendly frame (youtube-nocookie.com). Without one the
// video is tried in a <video> tag from the project's GitHub Pages site (`file`, with its captions; GitHub does not serve the
// user-attachments address to a <video> tag), and its `github` address is the link to open it in GitHub's own player.
const TAB_VIDEO_FILES = "https://vinayvobbili.github.io/jobwatch/tutorials/";
function youtubeId(video) { return /^[\w-]{11}$/.test(video.youtube || "") ? video.youtube : ""; }
// 1.5 reads "1½ min", 2 reads "2 min".
function minutesWords(m) {
  const whole = Math.floor(m), part = { .25: "¼", .5: "½", .75: "¾" }[Math.round((m - whole) * 4) / 4] || "";
  return `${whole || ""}${part} min`;
}
let tabVideosLoad = null;  // the videos by key, read once from the app
function tabVideos() {
  tabVideosLoad ||= api("/api/videos").then(d => Object.fromEntries(d.videos.map(v => [v.key, v])))
    .catch(() => { tabVideosLoad = null; return {}; });  // no list: the dialog shows no video, and asks again next time
  return tabVideosLoad;
}
const TAB_INFO = {
  today: {
    title: "Today",
    about: "Today is your daily list: the new jobs from the companies you watch, ranked by how well they fit you, so you can " +
      "decide quickly which ones deserve your time.",
    can: [
      "See each job's fit score (the ring, out of 100), its pay and how long ago it was posted.",
      "Queue the jobs you want to apply to and Skip the rest. Every Skip has an Undo. Prepare and Apply wait on the Queue tab.",
      "Press Quick triage to go through the list one job at a time, large: Q queues, S skips, U undoes, the arrows step, " +
        "R reads a missing posting and F scores. Nothing is applied or sent.",
      "Narrow the list with the search box, the Posted within and Fit score chips, and the Companies list.",
      "Open Filters to see, in plain words, what jobwatch is leaving out and why.",
      "Press Check for new jobs to look at the boards right now, or leave it: it checks by itself every few hours.",
      "Press Ask Pip (Ask jobwatch if you hide the mascot) to ask jobwatch's helper about today's jobs.",
    ],
    tips: [
      "Today leads with the top picks. Show all opens every match.",
      "If the list looks short, widen Posted within: older postings stay hidden until you do.",
      "A strong fit starts around 75 out of 100. Read the details before you queue a job.",
    ],
    learn: ["the-page.md", "The page and the command line"],
    videos: ["routine", "start"],
  },
  interviews: {
    title: "Interviews",
    about: "Interviews lists the calls and interviews coming up, today's first, then the next two weeks, soonest first.",
    can: [
      "See today's interviews at a glance; the number on the tab counts them.",
      "Open a card for the time, the whole note, what you sent, the people you know there and the posting.",
      "Open a prep sheet for the interview from the Start here chip on its card.",
      "Spot an interview that has no time yet: it says it is not scheduled.",
      "See who you are still waiting on: screening and interviewing applications with no meeting are listed last.",
    ],
    tips: [
      "Write the time in a job's next step (for example, Interview with Sam Tue 3/10 2:00 PM) and it shows up here by itself.",
      "The same interviews can show in your calendar app through jobwatch's calendar feed.",
    ],
    learn: ["tracking.md#interviews", "Tracking applications: Interviews"],
    videos: ["tracking", "prep"],
  },
  queue: {
    title: "Queue",
    about: "The Queue is your short list: the jobs you picked to apply to. Apply next puts them in the order to apply, and every place comes with its reasons. The rules it follows are written out below.",
    how: "/api/apply-next/rules",
    can: [
      "Press Apply and submit on the company's site: the jobwatch extension moves the job to Applications. " +
        "Applied without it? Open the job and mark it as applied.",
      "Press Quick apply to work down the queue one job at a time, large: A applies (it asks whether you submitted " +
        "before marking it), P prepares, S skips, N steps on and U undoes.",
      "Add a job you found somewhere else with the Add a job button on Today, or bring back a snoozed one with Queue now.",
      "Read each card's number and its one line saying why: the cards are in the order to apply to them, first one first. Jobs left out of the order wait under Not now, with the reason.",
      "Switch the order between Apply next, oldest first and most worth it.",
      "See the people you know at a company, and any warning worth checking, before you apply.",
      "Press Prepare to see what can be made for a job (a tailored resume with resume-kit, the ATS keyword check, the resume score, a cover letter) and run what you pick.",
    ],
    tips: [
      "Ask someone you know there for a referral before you apply: a referral gets read first. Only people you have messaged lately move a job up.",
      "The pace line counts your day. A few good applications beat a long list; it is advice and never blocks you.",
      "Queued a job by mistake? Skip it, or use the Undo that appears.",
    ],
    learn: ["applying.md", "The apply queue"],
    videos: ["applying", "routine"],
  },
  applied: {
    title: "Applications",
    about: "Applications lists every job you applied to and where it stands, with the next step and a follow-up day.",
    can: [
      "Move a job between stages: applied, screening, interviewing, offer, rejected, withdrawn or closed.",
      "Filter with the pills over the list (All, Open, Closed, Your move, or a status under them), or click the bar above them.",
      "Switch between Cards and a sortable Table.",
      "Add an application you found elsewhere, such as a referral or a recruiter.",
      "See what you sent: the resume, the cover letter and your form answers.",
      "Draft a follow-up or thank-you email to read and send yourself. jobwatch never sends anything.",
    ],
    tips: [
      "Give each application a next step and a follow-up day, and the quiet ones come first when it is time to nudge.",
      "A posting that closed gets an amber badge. Clear it once you have seen it.",
    ],
    learn: ["tracking.md", "Tracking applications"],
    videos: ["tracking"],
  },
  company: {
    title: "Company",
    about: "Company shows everything jobwatch has on one company: its open jobs, your applications there, your notes and the " +
      "people you know.",
    can: [
      "Find a company with the box at the top, or click a company's name on any card.",
      "See every job tracked there, whatever its status, as cards with the buttons that status needs.",
      "Follow the Careers link to the company's own jobs page.",
      "Show the open roles your filters left out, to check nothing good was missed.",
      "Snooze a job while you have an application going at the same company.",
    ],
    tips: [
      "Press the / key on any tab to jump to the company search box.",
      "A job you snoozed is not a no: it comes back to your Queue when that application ends.",
    ],
    learn: ["tracking.md#looking-up-a-company", "Tracking applications: Looking up a company"],
    videos: [],
  },
  insights: {
    title: "Insights",
    about: "Insights turns your own applications into numbers, trends and comparisons: how many reached a person, how long " +
      "answers take, and what the ones that got through have in common.",
    can: [
      "Click any number, bar or dot to see the applications behind it, and open one from there.",
      "Follow where your applications went, from applied to offer and where each one stopped, and applications and replies by week and month.",
      "Compare the ones that reached a person with the ones rejected unseen: keyword coverage, fit, resume score, posting age.",
      "See each kind side by side: how you applied, the application system, level, pay against your target and more.",
      "Pick a quick range or your own dates under the header, and download those applications as a CSV file for a spreadsheet.",
      "Fill in missing keyword checks on this computer, free, with one button.",
    ],
    tips: [
      "A difference is called out only when it holds after allowing for how many comparisons were made.",
      "Small groups say too few to say: a few more answers make them count.",
      "Everything is worked out on this computer from what jobwatch keeps. Nothing is sent anywhere.",
    ],
    learn: ["tracking.md#insights", "Tracking applications: Insights"],
    videos: [],
  },
  comps: {
    title: "Comps",
    about: "Comps puts your live opportunities and any company you pick side by side, so you can compare pay, fit and company " +
      "health before you decide.",
    can: [
      "See each opportunity as a column, best value first: pay, place, fit score and the people you know there. The best in a row is starred.",
      "Read where each one stands (its stage and next date) in its own block. It never changes the order.",
      "Mark your own chance of an offer: low, medium or high.",
      "Get a note when two live processes will decide more than two weeks apart.",
      "Add any tracked job or company to compare with the box on the tab.",
      "Keep what a recruiter told you about pay, and a company's funding, layoffs and rating, with where you read it.",
    ],
    tips: [
      "Each pay chip links to where the number came from, so you can check it yourself.",
      "Write down what a recruiter says about pay right after the call. It stays with the job.",
      "Estimates only show for a job whose posting lists no pay, and they say they are estimates.",
    ],
    learn: ["comps.md", "Comparing opportunities"],
    videos: ["comps"],
  },
  referrals: {
    title: "Referrals",
    about: "Referrals shows who you know at the companies you are tracking, so you can ask one of them for a referral before " +
      "you apply.",
    can: [
      "See one card per company: how many people you know there and its best-fitting jobs.",
      "Choose Ask first or Skip for a person, so the right people come up first everywhere.",
      "Add someone who is not on LinkedIn by hand, and keep a note about them.",
      "Open a person for who to contact about a job and a short message to start from.",
      "Upload your LinkedIn connections in Settings to fill the tab.",
    ],
    tips: [
      "People you chose Ask first lead the You know lines on jobs and drafts.",
      "Messages are drafts for you to read and send. jobwatch never contacts anyone for you.",
    ],
    learn: ["contacts.md#the-referrals-tab", "Who you know there: the Referrals tab"],
    videos: ["comps"],
  },
  coaching: {
    title: "Coaching",
    about: "Coaching helps you get ready for the hunt: it checks your own resume, gives you a checklist for your public " +
      "profiles, and lists the skills your matching jobs ask for, with courses to learn them.",
    can: [
      "Resume: see whether your resume is two pages or less, how many bullets show a result, whether your newest work " +
        "comes first, and how much of what your jobs ask for it shows. Each check gives one concrete step.",
      "Press Why it matters on any check for the longer advice, and Check again after you change your resume.",
      "Profile: tick off what to show on GitHub and LinkedIn: a public project, a clear headline, featured work and more.",
      "Skills: see the skills most of your matching jobs mention, with courses that fit the time you have.",
    ],
    tips: [
      "The resume check says who read your bullets: your AI, or simple patterns when no AI is set up.",
      "jobwatch never opens LinkedIn or GitHub. Your ticks stay on this computer.",
      "A must-have that a fit score found missing counts three times in Skills, so the top of the list matters most.",
    ],
    learn: ["coaching.md", "Coaching"],
    videos: [],
  },
  activity: {
    title: "Activity",
    about: "Activity is a running log of what jobwatch has been doing: checking the boards, reading your job-alert emails, scoring " +
      "jobs and looking up pay.",
    can: [
      "See when the boards were last checked and what turned up.",
      "Spot a board that failed or came back empty, said once so it is not noise.",
      "Follow what was scored or read and when, to see why a card looks the way it does.",
      "Leave it open: it updates by itself.",
    ],
    tips: [
      "If something on Today looks off, look here first. It says what happened and when.",
      "A quiet log is a good sign: nothing needed your attention.",
    ],
    learn: ["the-page.md", "The page and the command line"],
    videos: [],
  },
  settings: {
    title: "Settings",
    about: "Settings is where you shape jobwatch: the companies it watches, your filters, where fit scores run, your resume and how " +
      "the page looks.",
    can: [
      "Add or remove the companies you watch, and choose how often they are checked.",
      "Set your filters: titles, places, pay, how old a posting can be and a minimum fit score.",
      "Choose where the AI runs: the Claude API, Antigravity or a model on this Mac.",
      "Add your resume and your LinkedIn connections.",
      "Pick the theme (System, Light or Dark) and the page width (Standard, Wide or Full).",
      "Jump to any card with the bar at the top; Save stays in reach.",
    ],
    tips: [
      "Each setting says in a line what it does, and a blank one shows its default.",
      "A model on this Mac sends nothing off your computer. The other choices say what they send.",
      "Wide and Full use a big monitor better.",
    ],
    learn: ["watchlist.md", "The watchlist: every setting"],
    videos: ["ai"],
  },
};
// TAB-INFO-END

// The dialog for one tab. Esc and a click outside close it, Tab stays inside, focus goes back to the "i" it came from.
async function openTabInfo(name) {
  const info = TAB_INFO[name];
  if (!info || document.querySelector(".tabinfo-shade")) return;
  const opener = document.activeElement;
  const videos = await tabVideos();  // from the app itself (a quick local call); no video can be asked for before it
  const how = info.how ? await api(info.how).catch(() => null) : null;  // the order's rules, made by the app from its own code
  if (document.querySelector(".tabinfo-shade")) return;  // a second press while it was coming
  const shade = h("div", { class: "overlay rank-shade tabinfo-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog tabinfo-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1",
    "aria-label": `About ${info.title}`, "data-info": name });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    const back = opener && opener.isConnected && opener !== document.body ? opener : tabInfoBtn;
    if (back) back.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // a toast or another dialog on top takes the keys
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  // One video: a facade (its title and a Watch button, no picture fetched), then the player. Nothing is requested from
  // YouTube or GitHub until the button is pressed. With a YouTube id the player is a youtube-nocookie.com frame and the
  // fallback link is YouTube's; without one the video is tried in a <video> tag and the fallback link is GitHub's.
  const stops = [];  // each card's way to stop its player, so only one plays at a time
  const videoCard = key => {
    const v = videos[key];
    if (!v) return null;
    const yt = youtubeId(v), file = TAB_VIDEO_FILES + v.file;
    const fail = h("p", { class: "ti-fail", role: "status" });
    const poster = !yt && !v.file ? null : h("div", { class: "ti-poster" },
      h("button", { class: "btn primary", type: "button", onclick: () => play() }, icon("play", 14), "Watch the video"),
      h("div", { class: "small muted" }, `It plays from ${yt ? "YouTube" : "GitHub"} when you press the button. Until then, nothing is requested.`));
    let stage = null, video = null;
    const play = () => {
      for (const stop of stops) stop();
      if (yt) {
        const frame = h("iframe", { src: `https://www.youtube-nocookie.com/embed/${yt}?autoplay=1&rel=0`, title: v.title,
          allow: "autoplay; encrypted-media; picture-in-picture; fullscreen", allowfullscreen: true,
          referrerpolicy: "strict-origin-when-cross-origin", "data-youtube": yt });
        stage = h("div", { class: "ti-stage", tabindex: "-1" }, frame);
        poster.replaceWith(stage);
        stage.focus();  // not the frame: keys pressed inside a frame never reach this page, so Esc would stop closing the dialog
        return;
      }
      video = h("video", { controls: true, autoplay: true, playsinline: true, preload: "metadata", crossorigin: "anonymous",
        "aria-label": v.title, src: file + ".mp4" },
        h("track", { kind: "captions", srclang: "en", label: "English", src: file + ".vtt" }));
      video.addEventListener("error", () => fill(fail, "This video would not play here. Open it on GitHub instead."));
      stage = h("div", { class: "ti-stage" }, video);
      poster.replaceWith(stage);
      video.focus();
    };
    stops.push(() => {
      if (video) video.pause();
      if (yt && stage && stage.isConnected) { stage.replaceWith(poster); stage = null; }  // a frame can't be paused from here
    });
    return h("section", { class: "rk-card ti-vid", "data-video": key },
      h("div", { class: "ti-vid-head" }, icon("play", 15), h("h3", {}, v.title), h("span", { class: "muted" }, minutesWords(v.minutes))),
      h("p", { class: "muted" }, v.blurb), poster, fail,
      h("div", { class: "ti-vid-links" }, yt
        ? h("a", { href: `https://www.youtube.com/watch?v=${yt}`, target: "_blank", rel: "noopener noreferrer" }, icon("external", 13), " Open on YouTube")
        : h("a", { href: v.github, target: "_blank", rel: "noopener noreferrer" }, icon("external", 13), " Open on GitHub")));
  };
  const card = (heading, ...kids) => h("section", { class: "rk-card" }, h("h3", { class: "rk-h" }, heading), ...kids);
  // The tips sit under the list on the left when a video fills the right; with no video they head the right column.
  const tips = card("Tips", h("ul", { class: "ti-tips" }, info.tips.map(t => h("li", {}, icon("bulb", 15), h("span", {}, t)))));
  // A rule reads "Referral. A job where ...": its name in bold, then the sentence.
  const ruleStep = text => { const at = text.indexOf(". "); return h("li", {}, h("b", {}, text.slice(0, at + 1)), text.slice(at + 1)); };
  const howBlock = !how ? null : h("div", { class: "ti-how", "data-how": name },
    h("section", { class: "rk-card" }, h("h3", { class: "rk-h" }, "How the order is worked out"),
      h("p", { class: "ti-intro" }, how.intro), h("ol", { class: "ti-steps" }, how.steps.map(ruleStep))),
    h("div", { class: "ti-more" }, how.sections.map(s => card(s.heading, ...s.paragraphs.map(p => h("p", {}, p))))));
  const cards = info.videos.map(videoCard).filter(Boolean);  // none when the list could not be read
  const hasVideo = cards.length > 0;
  fill(box,
    h("div", { class: "rk-head" }, h("div", { class: "ti-av", "aria-hidden": "true" }, icon("info", 22)),
      h("div", { class: "rk-title" }, h("h2", {}, info.title), h("div", { class: "muted small" }, "About this tab")),
      closeButton(close)),
    h("div", { class: "rk-body" },
      h("div", { class: "rk-col" },
        h("section", { class: "rk-card" }, h("p", { class: "ti-about" }, info.about)),
        card("What you can do here", h("ul", { class: "ti-list" }, info.can.map(t => h("li", {}, t)))),
        hasVideo ? tips : null),
      h("div", { class: "rk-col" },
        cards,
        hasVideo ? null : tips,
        h("section", { class: "rk-card ti-foot" }, h("span", { class: "rk-h" }, "Learn more"),
          h("a", { href: TAB_INFO_DOCS + info.learn[0], target: "_blank", rel: "noopener noreferrer", "data-learn": name },
            icon("external", 13), " ", info.learn[1]))),
      howBlock));
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
}
// One button for every tab, so a dialog's way back to it survives a redraw: it moves to just after the title of the
// header main holds, and where there is none it waits in the corner before main. A redraw that moved it while it had
// the keyboard gives it the focus back.
const tabInfoBtn = document.getElementById("tabInfoBtn");
let tabInfoHadFocus = false;
tabInfoBtn.append(icon("info", 18));
tabInfoBtn.addEventListener("click", () => openTabInfo(tab));
document.addEventListener("focusin", e => { tabInfoHadFocus = e.target === tabInfoBtn; });
document.addEventListener("pointerdown", e => { if (!tabInfoBtn.contains(e.target)) tabInfoHadFocus = false; }, true);
function homeTabInfo() {
  const title = main.querySelector(".pagehead h1");
  if (title ? title.nextElementSibling === tabInfoBtn : tabInfoBtn.nextElementSibling === main) return;
  if (title) title.after(tabInfoBtn); else main.before(tabInfoBtn);
  if (tabInfoHadFocus && document.activeElement === document.body) tabInfoBtn.focus({ preventScroll: true });
}
new MutationObserver(homeTabInfo).observe(main, { childList: true, subtree: true });
homeTabInfo();

