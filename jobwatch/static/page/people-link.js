"use strict";
// A contact's name wherever it is shown: a link to your LinkedIn conversation with them (p.thread), else to their
// profile (p.url), else plain text; a small icon and the tooltip say which. A link for you to click: jobwatch never
// reads linkedin.com. content: what to show as the name (search words marked); cls: the name's own class there.
function contactName(p, cls = "", content = p.name) {
  const url = p.thread || p.url;
  if (!url) return h("span", { class: cls }, content);
  const tip = p.thread ? `Open your LinkedIn conversation with ${p.name} in a new tab` : `Open ${p.name}'s LinkedIn profile in a new tab`;
  return h("a", { class: `${cls} plink`, href: safeUrl(url), target: "_blank", rel: "noopener noreferrer",
    "data-link": p.thread ? "message" : "profile", title: tip, onclick: e => e.stopPropagation() },
    content, h("span", { class: "plink-ico", "aria-hidden": "true" }, icon(p.thread ? "chat" : "linkedin", 12)));
}
