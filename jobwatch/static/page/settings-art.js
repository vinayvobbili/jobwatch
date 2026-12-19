"use strict";
// Small original pictures for Settings' sub-page banners (settings-rail.js), one per sub-page, each acting out what
// the page sets: boards under a magnifier for Your search, a target for Goals, and so on. Drawn in the banner's colour
// (--tone, settings-rail.css), still when motion is off; hidden with the rest of the art (Mono, or art turned off).

const SET_ART = {
  // job boards under a magnifier, one pinged
  search: ["Job boards under a magnifying glass", `
    <rect class="sa-paper" x="8" y="40" width="80" height="22" rx="7"/><rect class="sa-soft" x="17" y="48" width="40" height="5" rx="2.5"/>
    <circle class="sa-solid sa-ping" cx="76" cy="51" r="4"/>
    <rect class="sa-paper" x="24" y="68" width="80" height="22" rx="7"/><rect class="sa-soft" x="33" y="76" width="30" height="5" rx="2.5"/>
    <rect class="sa-paper" x="40" y="12" width="80" height="22" rx="7"/><rect class="sa-soft" x="49" y="20" width="46" height="5" rx="2.5"/>
    <g class="sa-float"><circle class="sa-glass" cx="122" cy="56" r="24"/><path class="sa-line" d="M139 74 L154 92"/>
    <path class="sa-glint" d="M108 47 Q112 39 121 37"/></g>`],
  // an arrow in a target's centre, a coin beside it
  goals: ["An arrow in the middle of a target", `
    <circle class="sa-paper" cx="72" cy="52" r="40"/><circle class="sa-soft-ring" cx="72" cy="52" r="27"/>
    <circle class="sa-solid" cx="72" cy="52" r="12"/>
    <g class="sa-float"><path class="sa-line" d="M72 52 L128 20"/><path class="sa-pop-fill" d="M124 12 L138 14 L132 26 Z"/></g>
    <g class="sa-coin"><circle class="sa-pop-fill" cx="134" cy="76" r="14"/><path class="sa-on-pop" d="M134 68 V84 M138 71 H132 Q129 71 129 74 Q129 76 132 76 H136 Q139 76 139 79 Q139 82 136 82 H129"/></g>`],
  // a day page with three picks ticked
  today: ["A calendar page with three picks ticked", `
    <rect class="sa-paper" x="30" y="10" width="100" height="84" rx="10"/><rect class="sa-solid" x="30" y="10" width="100" height="20" rx="10"/>
    <rect class="sa-solid" x="30" y="22" width="100" height="8"/>
    <g class="sa-tick"><circle class="sa-pop-fill" cx="48" cy="46" r="6"/><rect class="sa-soft" x="60" y="43" width="52" height="6" rx="3"/></g>
    <g class="sa-tick sa-t2"><circle class="sa-pop-fill" cx="48" cy="62" r="6"/><rect class="sa-soft" x="60" y="59" width="40" height="6" rx="3"/></g>
    <g class="sa-tick sa-t3"><circle class="sa-pop-fill" cx="48" cy="78" r="6"/><rect class="sa-soft" x="60" y="75" width="46" height="6" rx="3"/></g>`],
  // models in a row, the first one lit, a sparkle over it
  ai: ["Three models in a row, the first one lit", `
    <path class="sa-line sa-dash" d="M42 56 H118"/>
    <circle class="sa-solid" cx="34" cy="56" r="18"/><circle class="sa-paper" cx="80" cy="56" r="14"/><circle class="sa-paper" cx="122" cy="56" r="11"/>
    <path class="sa-on-solid" d="M27 56 l5 5 l9 -10"/>
    <path class="sa-pop-fill sa-twinkle" d="M34 14 l3 8 l8 3 l-8 3 l-3 8 l-3 -8 l-8 -3 l8 -3 Z"/>`],
  // two people joined by a line
  people: ["Two people you know, joined", `
    <path class="sa-line sa-dash" d="M58 50 Q80 30 102 50"/>
    <circle class="sa-solid" cx="46" cy="44" r="13"/><path class="sa-solid" d="M24 90 Q24 64 46 64 Q68 64 68 90 Z"/>
    <circle class="sa-pop-fill" cx="114" cy="44" r="13"/><path class="sa-pop-fill" d="M92 90 Q92 64 114 64 Q136 64 136 90 Z"/>
    <path class="sa-pop-fill sa-twinkle" d="M80 18 l2 6 l6 2 l-6 2 l-2 6 l-2 -6 l-6 -2 l6 -2 Z"/>`],
  // an envelope with a bell ringing over it
  alerts: ["A job alert email with a bell ringing", `
    <rect class="sa-paper" x="22" y="34" width="96" height="60" rx="9"/><path class="sa-line" d="M24 38 L70 70 L116 38"/>
    <g class="sa-ring"><path class="sa-pop-fill" d="M120 10 Q134 10 134 28 V38 L140 44 H100 L106 38 V28 Q106 10 120 10 Z"/>
    <circle class="sa-pop-fill" cx="120" cy="49" r="4"/></g>`],
  // a form being filled, its last line being typed
  apply: ["An application form being filled in", `
    <rect class="sa-paper" x="34" y="6" width="92" height="90" rx="10"/>
    <rect class="sa-soft" x="46" y="18" width="34" height="5" rx="2.5"/><rect class="sa-field" x="46" y="27" width="68" height="11" rx="4"/>
    <rect class="sa-soft" x="46" y="46" width="28" height="5" rx="2.5"/><rect class="sa-field" x="46" y="55" width="68" height="11" rx="4"/>
    <rect class="sa-solid sa-type" x="50" y="59" width="40" height="3" rx="1.5"/>
    <rect class="sa-solid" x="46" y="76" width="40" height="12" rx="6"/><path class="sa-on-solid" d="M60 82 l3 3 l6 -6"/>`],
  // a sun and a moon, and a slider between them
  ui: ["Light and dark, and a slider between them", `
    <g class="sa-float"><circle class="sa-pop-fill" cx="40" cy="38" r="15"/>
    <path class="sa-pop-line" d="M40 14 V18 M40 58 V62 M16 38 H20 M60 38 H64 M23 21 l3 3 M54 52 l3 3 M57 21 l-3 3 M26 52 l-3 3"/></g>
    <path class="sa-solid" d="M128 24 A16 16 0 1 0 140 52 A13 13 0 1 1 128 24 Z"/>
    <rect class="sa-soft" x="26" y="78" width="108" height="8" rx="4"/><rect class="sa-solid" x="26" y="78" width="66" height="8" rx="4"/>
    <circle class="sa-knob" cx="92" cy="82" r="9"/>`],
};

// The picture for a sub-page, or null (none for it, or art is off).
function settingsArt(id) {
  const art = SET_ART[id];
  if (!art) return null;
  const wrap = h("div", { class: "set-art", role: "img", "aria-label": art[0] });
  wrap.innerHTML = `<svg viewBox="0 0 160 100" aria-hidden="true">${art[1]}</svg>`;
  return wrap;
}
