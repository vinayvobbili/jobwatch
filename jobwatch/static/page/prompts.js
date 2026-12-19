"use strict";
// Settings > Prompts: every prompt jobwatch sends a model (GET /api/prompts, promptweb.py), grouped, each a tile that
// opens the large editor (prompt-editor.js). A tile says when its prompt is edited and how many versions it has. Saved
// from the editor, never with the rest of Settings: each save is a version of its own.
const PROMPT_GROUP_ICONS = { "Fit scores": "gauge", "Chat": "chat", "Interview prep": "mic", "Writing": "pencil",
  "Application forms": "file", "Getting started": "sparkle" };
const PROMPT_GROUP_HUES = { "Fit scores": 0, "Chat": 40, "Interview prep": 120, "Writing": 200, "Application forms": 280,
  "Getting started": 320 };

function promptsCard() {
  // (not "pr-body": Coaching's practice project has that class, laid out as a three-column grid)
  const body = h("div", { class: "prompts-body", "aria-busy": "true" }, promptSkeleton());
  const el = setCard("prompts", "Prompts", "what each AI step is told",
    h("p", { class: "small muted lead" }, "Every prompt jobwatch sends a model, in plain text. Edit one and it's yours; ",
      "leave it and it gets better with each update. Every save is kept as a version you can compare or put back."),
    body);
  el.classList.add("full");
  let latest = null;
  const draw = r => {
    latest = r;
    body.removeAttribute("aria-busy");
    const edited = r.prompts.filter(p => p.edited).length;
    fill(body,
      h("div", { class: "pr-sum" }, h("span", { class: "pr-count" }, icon("layers", 14), `${r.prompts.length} prompts`),
        edited ? h("span", { class: "pr-count ed" }, icon("pencil", 13), `${edited} edited`) : h("span", { class: "muted small" }, "all built-in")),
      r.groups.map(g => {
        const rows = r.prompts.filter(p => p.group === g);
        if (!rows.length) return null;
        return h("section", { class: "pr-group", style: `--hue:${PROMPT_GROUP_HUES[g] || 0}deg` },
          h("h4", { class: "pr-gh" }, h("span", { class: "pr-gi" }, icon(PROMPT_GROUP_ICONS[g] || "note", 14)), g,
            h("span", { class: "pr-n" }, rows.length)),
          h("div", { class: "pr-grid" }, rows.map((p, i) => promptTile(p, i, () => latest, reload))));
      }),
      h("p", { class: "small muted pr-where" }, icon("lock", 12), " Kept on this computer in ", h("code", {}, r.folder),
        ". From a terminal: ", h("code", {}, "jobwatch prompts"), "."));
  };
  const reload = () => api("/api/prompts").then(draw, e => fill(body, h("p", { class: "small error" }, e.message)));
  reload();
  return el;
}

// Grey tiles while the list loads (a fraction of a second; no loading panel needed)
function promptSkeleton() {
  return h("div", { class: "pr-grid" }, [0, 1, 2, 3, 4, 5].map(() => h("div", { class: "pr-tile skel", "aria-hidden": "true" })));
}

// One prompt: its title, its name as `jobwatch prompts` knows it, what it is for, and whether it is edited.
function promptTile(p, i, all, reload) {
  const tags = [
    p.problem ? h("span", { class: "pr-tag bad", title: p.problem }, icon("alert", 12), "can't be used") : null,
    p.edited ? h("span", { class: "pr-tag ed" }, icon("pencil", 12), p.source === "watchlist" ? "edited in the watchlist" : "edited") : null,
    p.versions ? h("span", { class: "pr-tag" }, icon("layers", 12), `${p.versions} version${p.versions === 1 ? "" : "s"}`) : null];
  return h("button", { type: "button", class: "pr-tile" + (p.edited ? " edited" : "") + (p.problem ? " bad" : ""),
    style: `--i:${i}`, "data-prompt": p.name, "aria-haspopup": "dialog", title: `Read or edit the ${p.title} prompt`,
    onclick: e => openPromptEditor(p.name, all, reload, e.currentTarget) },
  h("span", { class: "pr-top" }, h("b", {}, p.title), h("code", {}, p.name)),
  h("span", { class: "pr-about" }, p.about),
  tags.some(Boolean) ? h("span", { class: "pr-tags" }, tags) : null);
}
