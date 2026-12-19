"use strict";
// The prod page's warning that the folder Chrome loads the extension from is behind it (extension_folder.py says why,
// on /api/deploy as `extension`): a button in the bar that stays while it is, whose window has the words.
let extensionSays = "";

function drawExtensionChip(info) {
  extensionSays = info.extension || "";
  let chip = document.getElementById("extensionChip");
  if (!extensionSays) { if (chip) chip.remove(); return; }
  if (chip) return;
  const what = h("button", { class: "deploy-what extension-what", type: "button",
    title: "Reloading the extension now would load older code", "aria-haspopup": "dialog",
    onclick: () => openExtensionWarning(what) }, icon("alert", 13), "Extension not updated");
  chip = h("div", { id: "extensionChip", class: "deploy-chip" }, what);
  document.querySelector("header .bar").append(chip);
}

function openExtensionWarning(from) {
  const shade = h("div", { class: "overlay deploy-shade", style: "display:flex" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", esc);
    if (from && from.isConnected) from.focus();
  };
  const esc = e => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  shade.onclick = e => { if (e.target === shade) close(); };
  document.addEventListener("keydown", esc);
  const box = h("div", { class: "dialog deploy-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "Extension not updated" });
  box.dataset.state = "failed";
  box.append(deployHead("worried", "The extension wasn't updated", "Reloading it now would load older code.", close),
    h("div", { class: "dp-body" }, h("p", {}, extensionSays)));
  shade.append(box);
  document.body.append(shade);
  box.querySelector("button").focus();
}
