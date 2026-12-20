// Settings → AI & fit scores → Prepare (prepset.py): which model writes Prepare's documents (bullet picks, headline and
// summary, keywords, the cover letter) and which reads them in the final check, and at what effort. Not a second list
// of models: each choice is a step of llm.order, tried first for those steps, with the rest of the order behind it.
// Effort is offered only for Claude (an agy model's id carries its effort; the local model has none). Unset is the
// default: the order decides, and Claude gets the API's default effort (high). Saved at once, as `prepare:`.
const PREP_EFFORTS = [["", "API default (high)"], ["low", "Low"], ["medium", "Medium"], ["high", "High"], ["max", "Max"]];
function prepareCard() {
  const msg = h("span", { class: "small muted" });
  const offer = settings.prepare_choices || [];
  const body = h("div", { class: "fields" });
  const save = async values => {
    const before = settings.prepare;
    settings.prepare = merged(settings.prepare, values);
    draw();
    fill(msg, busyNote("Saving…")); msg.className = "small muted";
    settingsSaves = settingsSaves.then(async () => {  // one watchlist save at a time
      try {
        await api("/api/settings", { prepare: settings.prepare || {} });
        msg.textContent = "Saved."; msg.className = "small muted";
      } catch (e) {
        settings.prepare = before; draw();
        msg.textContent = e.message; msg.className = "small error";
      }
    }).catch(() => {});
  };
  // One model choice and, when it is Claude, its effort; `blank` names what unset means.
  const pick = (label, mk, ek, blank, help) => {
    const p = settings.prepare || {}, chosen = offer.find(o => o.value === p[mk]);
    const said = chosen ? chosen.price : "";
    return [field(label, segmented([["", blank], ...offer.map(o => [o.value, o.label])], chosen ? chosen.value : "",
      v => save({ [mk]: v, [ek]: offer.find(o => o.value === v)?.effort ? p[ek] : null })),
      help + (said ? ` Price: ${said}.` : "")),
      chosen?.effort ? field("Effort", segmented(PREP_EFFORTS, p[ek] || "", v => save({ [ek]: v })),
        "How hard Claude thinks before it answers. Higher is slower and uses more output tokens (the price is per token).")
        : null];
  };
  const prices = () => h("ul", { class: "small muted prep-prices" },
    offer.map(o => h("li", {}, h("b", {}, o.label), ` · ${o.price}`)));
  const draw = () => fill(body, !offer.length
    ? [h("p", { class: "small muted" }, "Prepare uses the local model on this computer. To choose a cloud model for it, " +
      "turn the cloud on in Which model writes what (llm.order); its models are then offered here."), readyBarField(save),
      overnightFields(save)]
    : [pick("Writing", "model", "effort", "Your order (default)",
        "Bullet and skill picks, the headline and summary, the posting's keywords and the cover letter. This model is " +
        "tried first; the rest of your order still answers if it can't."),
      pick("Final check", "check_model", "check_effort", "Same as writing",
        "The read of the resume and the letter before you apply."),
      prices(), readyBarField(save), overnightFields(save)]);
  draw();
  return h("div", { class: "card", id: "set-prepare" }, setHead("prepare", "Prepare", "", msg), body);
}
