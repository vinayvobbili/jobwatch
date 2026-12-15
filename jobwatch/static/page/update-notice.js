"use strict";
// "A newer jobwatch is out" (updatecheck.py): for people who installed from PyPI. The server looks at PyPI once a day
// and says so on /api/update; the header gets a chip, whose window shows the release notes since the installed version
// and the command that upgrades it. The prod and dev pages never get it (their deploy chip says the same, app.js).
let updateInfo = null;

async function checkUpdateNotice() {
  try { updateInfo = await api("/api/update"); } catch { return; }  // silent: no notice is the answer to any failure
  drawUpdateChip();
}

function drawUpdateChip() {
  let chip = document.getElementById("updateChip");
  if (!updateInfo || !updateInfo.enabled || !updateInfo.newer) { if (chip) chip.remove(); return; }
  if (!chip) {
    const what = h("button", { class: "deploy-what update-what", type: "button", title: "See what's new in jobwatch",
      "aria-haspopup": "dialog", onclick: () => openUpdateNotice(what) });
    chip = h("div", { id: "updateChip", class: "deploy-chip update-chip" }, what);
    document.querySelector("header .bar").append(chip);
  }
  fill(chip.firstChild, icon("sparkle", 13), `New version ${updateInfo.latest}`);
}

// A release's notes (GitHub markdown: "- " bullets, paragraphs, a "## " heading we replace with our own) as elements.
function updateInline(text) {
  return text.split("**").map((part, i) => i % 2 ? h("b", {}, part) : part);
}
function updateNotes(body) {
  const out = [];
  let list = null;
  for (const raw of body.split("\n")) {
    const line = raw.trim();
    if (!line || /^#{1,6}\s/.test(line)) { list = null; continue; }
    if (/^[-*]\s+/.test(line)) {
      if (!list) { list = h("ul", { class: "up-list" }); out.push(list); }
      list.append(h("li", {}, ...updateInline(line.replace(/^[-*]\s+/, ""))));
    } else { list = null; out.push(h("p", {}, ...updateInline(line))); }
  }
  return out;
}

// One command with its Copy button, which says "Copied" for a moment.
function upgradeCommand(label, command) {
  const btn = h("button", { class: "btn up-copy", type: "button" }, icon("copy", 14), "Copy");
  let timer = 0;
  btn.onclick = async () => {
    try { await navigator.clipboard.writeText(command); } catch { return; }  // the command is on the page to select
    fill(btn, icon("check", 14), "Copied");
    btn.classList.add("copied");
    clearTimeout(timer);
    timer = setTimeout(() => { fill(btn, icon("copy", 14), "Copy"); btn.classList.remove("copied"); }, 1800);
  };
  return h("div", { class: "up-cmd" }, h("span", { class: "up-label" }, label), h("code", {}, command), btn);
}

function openUpdateNotice(from) {
  const info = updateInfo;
  const shade = h("div", { class: "overlay deploy-shade", style: "display:flex" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", esc);
    if (from && from.isConnected) from.focus();
  };
  const esc = e => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  shade.onclick = e => { if (e.target === shade) close(); };
  document.addEventListener("keydown", esc);
  const box = h("div", { class: "dialog deploy-dialog update-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "New version of jobwatch" });
  const notes = (info.notes || []).map(n => h("section", { class: "up-release" },
    h("h4", {}, icon("sparkle", 15), `Version ${n.version}`), ...(n.body ? updateNotes(n.body) : [])));
  const body = h("div", { class: "dp-body up-body" },
    notes.length ? h("div", { class: "up-notes" }, ...notes)
      : h("p", { class: "muted" }, "The notes for this release aren't available right now."),
    h("p", { class: "small muted up-opt" }, "jobwatch looks once a day for a newer version and sends nothing about you. "
      + "Turn it off with updates: { check: false } in your watchlist."));
  const foot = h("div", { class: "dp-foot up-foot" },
    h("div", { class: "up-cmds" }, upgradeCommand("uv", info.upgrade.uv), upgradeCommand("pip", info.upgrade.pip)),
    h("p", { class: "small muted" }, "Run it in a terminal, then restart jobwatch."));
  box.append(deployHead("celebrating", `jobwatch ${info.latest} is out`,
    `You have ${info.installed}. Here is what changed since.`, close), body, foot);
  shade.append(box);
  document.body.append(shade);
  box.querySelector(".up-copy").focus();
}
