// Settings → People & pay → Who's interviewing you (interviewer.py): whether jobwatch may look an interviewer up on the
// web when neither the invite nor their profile says what they do. Off by default: the name and the company leave this
// computer (they go to Anthropic, whose Claude searches the web). Saved at once, as prep.interviewer_search.
function interviewerCard() {
  const on = !!(settings.prep || {}).interviewer_search;
  const msg = h("span", { class: "small muted" });
  const save = async v => {
    const before = settings.prep;
    settings.prep = merged(settings.prep, { interviewer_search: v ? true : null });
    fill(msg, busyNote("Saving…")); msg.className = "small muted";
    settingsSaves = settingsSaves.then(async () => {  // one watchlist save at a time
      try {
        await api("/api/settings", { prep: settings.prep || {} });
        msg.textContent = "Saved."; msg.className = "small muted";
      } catch (e) {
        settings.prep = before;
        msg.textContent = e.message; msg.className = "small error";
      }
    }).catch(() => {});
  };
  return h("div", { class: "card", id: "set-interviewer" }, setHead("interviewer", "Who's interviewing you", "optional", msg),
    h("div", { class: "fields" },
      field("Look them up on the web", segmented([["off", "Off"], ["on", "On"]], on ? "on" : "off", v => save(v === "on")),
        "jobwatch reads what each interviewer does from the invite and your notes, and from their LinkedIn profile when " +
        "you press Read this profile in the extension. When neither says, On searches the web for them. Their name and " +
        "the company are sent to Anthropic, whose Claude does the search: they leave this computer. Needs a Claude API " +
        "key; each search costs a little credit. Off by default.")));
}
