"use strict";
// What the prod page says about the browser extension (extension_folder.py, on /api/deploy):
// - in the update window, before Deploy: these updates need the extension reloaded (`chrome`: their ids and titles),
//   with a mark on each card that does, or that its folder can't take them (`extension_blocked`);
// - a button in the bar after a deploy brought new extension code (`reload`), until you say you reloaded it;
// - a button in the bar while the folder is behind the page (`extension`: why, and what to do).
const EXTENSION_STEPS = "press Reload on jobwatch at chrome://extensions, then reopen its side panel";

// An update card's change ({commit} where its tests are known, else {title}) is one of those that need a reload.
function touchesExtension(info, change) {
  return (info.chrome || []).some(([commit, title]) => change.commit ? change.commit === commit : change.title === title);
}
function extensionBadge(info, change) {
  return touchesExtension(info, change) ? h("span", { class: "dp-ext" }, icon("zap", 11), "Extension") : null;
}
// The line over Deploy, or nothing when none of `changes` (what Deploy installs) needs a reload.
function extensionNotice(info, changes) {
  if (!changes.some(c => touchesExtension(info, c))) return null;
  const blocked = info.extension_blocked;
  return h("div", { class: `dp-reload${blocked ? " blocked" : ""}`, role: "note" }, icon(blocked ? "alert" : "zap", 18),
    h("p", {}, h("b", {}, blocked ? "The extension can't be updated yet. " : "Reload the extension after this update. "),
      blocked ? `These updates change it, but its folder ${blocked}. Reloading it would load the old code.`
        : `When it's installed, ${EXTENSION_STEPS}.`));
}

let extensionInfo = {};

function drawExtensionChip(info) {
  extensionInfo = info;
  const kind = info.extension ? "behind" : info.reload ? "reload" : "";
  let chip = document.getElementById("extensionChip");
  if (chip && chip.dataset.kind === kind) return;
  if (chip) chip.remove();
  if (!kind) return;
  const what = h("button", { class: `deploy-what extension-what ${kind}`, type: "button", "aria-haspopup": "dialog",
    title: kind === "behind" ? "Reloading alone won't update it: see what to do" : "An update changed the extension",
    onclick: () => openExtensionWindow(what, kind) },
    icon(kind === "behind" ? "alert" : "zap", 13), kind === "behind" ? "Extension not updated" : "Reload the extension");
  chip = h("div", { id: "extensionChip", class: "deploy-chip" }, what);
  chip.dataset.kind = kind;
  document.querySelector("header .bar").append(chip);
}

function openExtensionWindow(from, kind) {
  const behind = kind === "behind";
  const shade = h("div", { class: "overlay deploy-shade", style: "display:flex" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", esc);
    if (from && from.isConnected) from.focus();
  };
  const esc = e => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  shade.onclick = e => { if (e.target === shade) close(); };
  document.addEventListener("keydown", esc);
  const box = h("div", { class: "dialog deploy-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": behind ? "Extension not updated" : "Reload the extension" });
  box.dataset.state = behind ? "failed" : "ready";
  if (behind) {
    box.append(deployHead("worried", "The extension wasn't updated", "Reloading it alone won't help.", close),
      h("div", { class: "dp-body" }, h("p", {}, extensionInfo.extension)));
  } else {
    const msg = h("p", { class: "small error", role: "status" });
    const done = h("button", { class: "btn deploy-now", type: "button" }, icon("check", 16), "I reloaded it");
    done.onclick = async () => {
      try { await api("/api/extension-reloaded", {}); } catch (e) { msg.textContent = e.message; return; }
      close();
      drawExtensionChip({ ...extensionInfo, reload: false });
    };
    box.append(deployHead("excited", "Reload the extension", "An update changed it: the new code runs after a reload.", close),
      h("div", { class: "dp-body" },
        h("ol", {}, h("li", {}, "Open ", h("code", {}, "chrome://extensions"), " and press Reload on jobwatch."),
          h("li", {}, "Close its side panel and open it again."),
          h("li", {}, "Press I reloaded it, and this reminder goes.")), msg),
      h("div", { class: "dp-foot" }, h("div", { class: "deploy-actions" }, done,
        h("button", { class: "btn", type: "button", onclick: close }, "Later"))));
  }
  shade.append(box);
  document.body.append(shade);
  (box.querySelector(".deploy-now") || box.querySelector("button")).focus();
}
