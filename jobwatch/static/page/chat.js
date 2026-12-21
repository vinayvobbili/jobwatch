"use strict";
// Read again after a few seconds, so a key or resume added in Settings shows up; the open chat is greeted again when
// what it can do changes (chatNow: the last answer, for the greeting that is drawn without waiting).
let chatInfo = null, chatInfoAt = 0, chatNow = null;
function getChatInfo() {
  if (chatInfo && Date.now() - chatInfoAt < CHAT_INFO_MS) return chatInfo;
  chatInfoAt = Date.now();
  return chatInfo = api("/api/chat").catch(e => ({ error: e.message })).then(i => {
    const moved = chatNow?.ready !== i.ready || chatNow?.resume !== i.resume;
    chatNow = i;
    if (moved) pipDock.box?.rehello();
    return i;
  });
}
const CHAT_INFO_MS = 15000;
// Offers only what can work: with no model to ask, why; with no resume, no question about it.
const RESUME_ASK = /resume|\bgaps?\b|skills?\b|keyword|\bfit\b/i;
function chatHonest({ intro, suggestions = [] }) {
  if (chatNow?.ready === false) return { intro: `I can't answer questions yet. ${chatNow.problem.replace(/[.!?]?$/, ".")}`, suggestions: [] };
  if (chatNow?.resume === false) return { intro, suggestions: suggestions.filter(s => !RESUME_ASK.test(s)) };
  return { intro, suggestions };
}
// With llm.order the page's words about where text goes come from it: `usual` until /api/chat says so.
const isOrder = w => w?.backend === "order";
const ORDER_KEPT = "with passwords, keys, ID and account numbers taken out";
function orderText(usual, ordered) {
  const s = h("span", {}, usual);
  getChatInfo().then(i => { if (isOrder(i)) s.textContent = ordered(i); });
  return s;
}

// A safe subset of Markdown (paragraphs, lists, headings, bold, code, links; no images), from chatdock: a reply's
// link is clickable only when the model can't have made its address up: it is one jobwatch's own data held, whole
// (`known`: the reply's info.links, never one from a posting's text), or this page's. Any other shows as text with its
// address in full: a posting can talk a model into a link that carries your notes off in its address.
const md = (text, known) => ChatDock.md(text, known);
function copyButton(text) {
  const b = h("button", { class: "icon-btn", title: "Copy", "aria-label": "Copy the reply" }, icon("copy", 13));
  b.onclick = async () => {
    try {
      await navigator.clipboard.writeText(text());
      fill(b, icon("check", 13)); b.classList.add("copied");
      setTimeout(() => { fill(b, icon("copy", 13)); b.classList.remove("copied"); }, 1500);
    } catch { toast("Couldn't copy: your browser blocked it"); }
  };
  return b;
}
// With llm.order, when there's more to say than the stats line's model name: what was kept back from the model
// that answered, and why each one before it didn't. `always`: where no stats line names the model (mock, stories).
function answeredBy(s, always = false) {
  if (!s?.answered || !(always || s.removed || s.skipped?.length)) return null;
  const kept = s.removed ? ` · ${s.removed} private ${s.removed === 1 ? "item" : "items"} left out` : "";
  return h("div", { class: "msg-by" }, "Answered by ", h("b", {}, s.answered),
    s.local ? ", nothing left this computer" : kept,
    (s.skipped || []).map(why => h("span", { class: "msg-skip" }, why)));
}
// The chat's name: Ask Pip, with Pip's face, or Ask jobwatch with the plain icon where Pip is hidden (Settings,
// Mascot). Both are drawn and the stylesheet shows one, so the switch takes at once.
const pipHidden = () => document.documentElement.dataset.mascot === "off";
const askWho = () => pipHidden() ? "jobwatch" : "Pip";
const askName = (about = "") => [h("span", { class: "if-pip" }, `Ask Pip${about}`), h("span", { class: "no-pip" }, `Ask jobwatch${about}`)];
const askTip = () => `${pipHidden() ? "Ask jobwatch" : "Ask Pip, jobwatch's helper,"} about your jobs and applications. ` +
  "It can't apply or send anything.";
// How Pip looks at the top of a chat: [mood, the part of the drawing that is its face]
const CHAT_FACES = { idle: ["peeking", "24 10 112 98"], thinking: ["focused", "24 24 112 98"], happy: ["cheering", "16 18 128 112"] };
function pipFace(how, size) {
  const [mood, box] = CHAT_FACES[how] || CHAT_FACES.idle;
  return mascot(mood, size, box);
}
// A suggested question's icon and colour, by what it asks about (the first that matches).
const SUGGEST_LOOKS = [[/\bknow\b|referr/i, "users", "--tip-rose"], [/follow-?up|draft/i, "send", "--tip-sky"],
  [/interview|prep|next step|recruiter/i, "calendar", "--tip-violet"], [/\bpay\b|paid/i, "dollar", "--tip-green"],
  [/gap|learn|keyword|resume|skill/i, "award", "--tip-orange"], [/stand|rejection|differently/i, "pie", "--tip-indigo"],
  [/apply|queue|fit/i, "target", "--tip-teal"]];
function suggestLook(text) {
  const [, name, tone] = SUGGEST_LOOKS.find(([re]) => re.test(text)) || [null, "sparkle", "--tip-indigo"];
  return { icon: icon(name, 15), color: `var(${tone})` };
}
// The reply's waiting bubble rotates the loading panel's tips, in the same mix (nextWaitLine) and colours.
const TIP_TONES = { indigo: "--tip-indigo", violet: "--tip-violet", green: "--tip-green", amber: "--tip-orange", rose: "--tip-rose",
  blue: "--tip-sky", teal: "--tip-teal" };
function chatTip() {
  const tip = WAIT_LINES[lastWaitLine = nextWaitLine(lastWaitLine)];
  return { icon: icon(tip.icon, 24), color: `var(${TIP_TONES[tip.accent]})`, label: KIND_LABEL[tip.kind], text: tip.text, em: tip.em };
}
// The line under the chat's name: where its model runs.
function chatWhere(where) {
  where.textContent = "…";
  getChatInfo().then(i => {
    if (i.error) return fill(where, i.error);
    if (i.ready === false) {
      where.classList.remove("private");
      where.title = i.problem;
      return fill(where, icon("alert", 12), "Not set up yet");
    }
    where.classList.toggle("private", i.local);
    where.title = i.local ? `${i.model} runs on this computer. Nothing you ask leaves it.`
      : i.backend === "order" ? `Each question goes to the first that can answer: ${i.model}. Claude (Anthropic) and ` +
        "agy (Google) get your question, resume and the job data, with passwords, keys, ID and account numbers taken out."
      : `Sent to Anthropic's ${i.model}, with your resume and the job data shown here.`;
    fill(where, icon(i.local ? "lock" : "cloud", 12), i.local ? "Private · runs on this computer"
      : i.backend === "order" ? i.label : `${i.label} · cloud`);
  });
}
// jobwatch's side of chatdock's window (static/chatdock/chatdock.js): Pip, the tips, the cloud models' panel and
// /api/chat, which decides what goes to which model (chat.py). `o`: the conversation's own (key, about, hello, extra).
// A conversation's history is kept per key ("home" or a job's) while the page is open.
function pipChat(o = {}) {
  let cloud = null;
  return {
    names: { mascot: "Pip", plain: "jobwatch" }, store: { get: remembered, set: remember }, mascotHidden: pipHidden,
    face: pipFace, greetArt: () => mascot("waving", 96), titleTip: askTip, fabTip: askTip,
    chip: suggestLook, tip: chatTip, where: chatWhere,
    words: { late: "Taking longer than expected: the model may be busy with another job…" },
    meta: m => answeredBy(m.stats),
    banner: () => cloud = cloudPanel({ quiet: true }),
    afterReply: () => cloud?.load(),  // a reply from this computer may be what showed the cloud models are out
    request: ({ messages, extra, signal }) => fetch("/api/chat", { method: "POST", signal,
      body: JSON.stringify({ key: o.key || null, ...extra, messages }),
      headers: { "X-Jobwatch-Token": TOKEN, "Content-Type": "application/json" } }),
    ...o,
  };
}
// A job's own chat, in the slide-over panel of its details (job-pip.js); onclose gives it a Close button.
function chatBox({ key, about = "", intro, suggestions, onclose }) {
  return ChatDock.box(pipChat({ key, about, onclose, hello: () => chatHonest({ intro, suggestions }) }));
}

// What the floating chat greets you with on each tab. Every question is one its data answers (chat.home_context):
// today's matching jobs, your queue, your applications, the skill gaps and your resume. Not your settings or activity.
const CHAT_TABS = {
  today: ["Ask about today's jobs and your applications.", ["Which 3 jobs should I apply to first, and why?",
    "What follow-ups are due this week?", "Which gaps come up most across these jobs?", "Where do my applications stand?"]],
  queue: ["Ask about the jobs in your queue.", ["Which queued job should I apply to first, and why?",
    "How well do my queued jobs fit my resume?", "Do I know anyone at the companies in my queue?"]],
  applied: ["Ask about your applications.", ["Where do my applications stand?", "What follow-ups are due this week?",
    "Which application should I chase first, and why?", "Draft a short follow-up for the one that has waited longest"]],
  interviews: ["Ask about your interviews and next steps.", ["What interviews and next steps do I have coming up?",
    "What should I prepare for first?", "Which of my interviews need a follow-up?"]],
  referrals: ["Ask where the people you know can help.", ["At which of today's and queued jobs do I know someone?",
    "Where would a referral help me most?", "Draft a short referral request I can adapt, for my best fit where I know someone"]],
  comps: ["Ask about the pay on today's jobs.", ["Which of today's jobs post the highest pay?",
    "Which well-paid jobs here fit me best?", "Which of the best fits don't post their pay?"]],
  skills: ["Ask about the skills these jobs want.", ["Which gaps come up most across these jobs?",
    "What should I learn first, given my timeline?", "Which gaps can I close with experience already on my resume?"]],
  insights: ["Ask how your search is going.", ["Where do my applications stand?", "What should I do differently this week?",
    "Do my rejections have anything in common?"]],
  activity: ["Ask about your jobs and applications.", ["Which 3 jobs should I apply to first, and why?",
    "What follow-ups are due this week?", "Where do my applications stand?"]],
  settings: ["Ask what your resume and today's jobs suggest for your search. I can't read or change these settings.", [
    "Which keywords describe my resume best?", "What do today's jobs ask for that my resume doesn't show?",
    "What kinds of role do I fit best among today's jobs?"]],
};
const chatCompany = () => tab === "company" ? companyView.q : "";
function chatHello() {
  const company = chatCompany();
  const [intro, suggestions] = company ? [`Ask about ${company}: its roles, your applications there and how you fit.`,
    [`Which roles at ${company} fit me best?`, `Where do I stand with ${company}?`,
      `What should my resume lead with for ${company}?`]] : CHAT_TABS[tab] || CHAT_TABS.today;
  return chatHonest({ intro: `${intro} ${chatNow?.resume === false ? "I can't apply or send anything. Add your resume in Settings and I can read it too."
    : "I can read your resume, but I can't apply or send anything."}`, suggestions });
}

// The floating "Ask" button, on every tab once the watchlist is set up, and the panel it opens (the shared chatdock
// window: drag, resize, expand, place and size kept in this browser). A job's details have their own chat, and their
// backdrop covers this one. Escape is jobwatch's own handler below, so it closes the top dialog first.
const pipDock = ChatDock.dock(pipChat({ hello: chatHello, extra: () => ({ company: chatCompany() }),
  zoomClass: "overlay", escape: false }));
pipDock.show(false);

