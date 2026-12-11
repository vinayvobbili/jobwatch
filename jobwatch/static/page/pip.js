"use strict";
// Pip, the page's own mascot (original art, drawn here): a round little bird with a tuft. One component, many moods, each
// a drawing in PIP_MOODS. Over a tray, for empty states: "waiting" (peeks over an empty one), "ready" (it has cards in
// it), "celebrating" (wings up over a tick, confetti) and "curious" (tilts its head, a "?" over it). "reading" is over an
// open book, "peeking" is head and wings over a ledge (the loading panel's top edge). Standing, with a prop, for the tab
// headers: "excited" (microphone), "focused" (note cards), "relaxed" (a warm mug), "eager" (a paper plane), "hopeful"
// (a potted sprout), "cheering" (pom-poms), "detective" (hat and magnifying glass), "counting" (coins), "waving",
// "studying" (cap and book), "busy" (gears), "dozing" (nightcap), "tinkering" (goggles and wrench) and "worried" (an
// error). And a family that plays with a prop ("watering" to "floating"), taking turns with those at their moments
// (PIP_STAND_INS, pipVary); `python scripts/pip_gallery.py` draws them all on one page. The colours are the theme's (--accent for the body, --accent-2 for the cheeks, --good for what grows), so Pip
// is right in light and dark; every movement stops under prefers-reduced-motion (the .mascot CSS). Empty states take Pip
// with livelyEmpty(), each tab's header with pipHead(), the loading panel in waitScreen(), the welcome card with
// welcomeCard(). Settings can hide the lot (display.mascot). Everywhere on the page Pip is clickable (pipButton()).
const PIP_TRAY = inside => `<path class="m-tray" d="M28 100 H132 L124 140 Q123 145 118 145 H42 Q37 145 36 140 Z"/>
  <path class="m-rim" d="M24 99 Q24 95 28 95 H132 Q136 95 136 99 Q136 104 132 104 H28 Q24 104 24 99Z"/>${inside}`;
const PIP_EMPTY_TRAY = `<path class="m-slot" d="M50 118 H110 M58 129 H102"/>`;
const PIP_WINGS_DOWN = `<ellipse class="m-wing" cx="43" cy="97" rx="11" ry="7" transform="rotate(-12 43 97)"/>
  <ellipse class="m-wing" cx="117" cy="97" rx="11" ry="7" transform="rotate(12 117 97)"/>`;
const PIP_FACE = (eyes, mouth) => `<ellipse class="m-cheek" cx="51" cy="82" rx="6" ry="4"/><ellipse class="m-cheek" cx="109" cy="82" rx="6" ry="4"/>${eyes}${mouth}`;
const PIP_OPEN_EYES = (dx, dy, reading = false) => `<g class="m-eyes"><circle class="m-eye" cx="65" cy="66" r="11"/><circle class="m-eye" cx="95" cy="66" r="11"/>
  <g${reading ? ` class="m-read"` : ""}><circle class="m-pupil" cx="${67 + dx}" cy="${68 + dy}" r="5.5"/><circle class="m-pupil" cx="${97 + dx}" cy="${68 + dy}" r="5.5"/>
  <circle class="m-glint" cx="${69 + dx}" cy="${66 + dy}" r="1.9"/><circle class="m-glint" cx="${99 + dx}" cy="${66 + dy}" r="1.9"/></g></g>`;
const PIP_SMILE = `<path class="m-mouth" d="M73 85 Q80 92 87 85"/>`;
const PIP_BODY = `<path class="m-tuft" d="M72 34 Q68 19 76 22 M84 33 Q88 16 97 21"/><ellipse class="m-body" cx="80" cy="78" rx="44" ry="46"/>
  <ellipse class="m-sheen" cx="62" cy="48" rx="16" ry="8" transform="rotate(-28 62 48)"/>`;
const PIP_SHADOW = `<ellipse class="m-shadow" cx="80" cy="147" rx="54" ry="3.5"/>`;
// The standing pose of the tab headers: feet on the ground, the body 14 units down from the tray poses'. `body` is drawn
// with it (its coordinates: the face, wings, a hat), `props` over it in the drawing's own, `back` behind and still.
const PIP_STAND = (body, props = "", back = "") => `${PIP_SHADOW}${back}<path class="m-feet" d="M66 134 V145 M58 146 H72 M94 134 V145 M88 146 H102"/>
  <g class="m-bob"><g transform="translate(0 14)">${PIP_BODY}${body}</g>${props}</g>`;
const PIP_WING = (x, y, turn, cls = "") => `<ellipse class="m-wing${cls}" cx="${x}" cy="${y}" rx="8" ry="14" transform="rotate(${turn} ${x} ${y})"/>`;
const PIP_LEFT = PIP_WING(39, 91, 18), PIP_RIGHT = PIP_WING(121, 91, -18);  // wings at its sides
const PIP_HAPPY_EYES = `<path class="m-happy" d="M55 68 Q65 58 75 68 M85 68 Q95 58 105 68"/>`;
const PIP_SHUT_EYES = `<path class="m-happy" d="M56 65 Q65 73 74 65 M86 65 Q95 73 104 65"/>`;
const PIP_GRIN = `<path class="m-mouth-open" d="M70 82 Q80 100 90 82 Z"/>`;
const PIP_SPARK = (x, y, r = 6) => `<path class="m-spark" d="M${x} ${y - r} Q${x} ${y} ${x + r} ${y} Q${x} ${y} ${x} ${y + r} Q${x} ${y} ${x - r} ${y} Q${x} ${y} ${x} ${y - r}Z"/>`;
const PIP_COIN = (x, y) => `<ellipse class="m-gold" cx="${x}" cy="${y}" rx="13" ry="5"/>`;
const PIP_GEAR = (x, y, r, cls = "m-steel") => {
  const points = Array.from({ length: 32 }, (_, i) => {
    const a = i / 32 * 2 * Math.PI, d = i % 4 < 2 ? r : r * .74;
    return `${(x + d * Math.cos(a)).toFixed(1)} ${(y + d * Math.sin(a)).toFixed(1)}`;
  });
  return `<g class="m-spin"><path class="${cls}" d="M${points.join(" L")}Z"/><circle class="m-prop" cx="${x}" cy="${y}" r="${(r * .3).toFixed(1)}"/></g>`;
};
// For the poses with a prop Pip plays with (PIP_STAND_INS): a drop with its tip at x, y; a heart with its point at x, y
// (in a group of its own, so whatever moves it keeps it in place); a juggled ball, drawn where it rests when nothing
// may move (`still`: the offset along its throw) and thrown from the left wing at x, y when it may.
const PIP_DROP = (x, y, s = 1) => `<path class="m-drop" d="M${x} ${y} Q${x + 3.5 * s} ${y + 6 * s} ${x} ${y + 8 * s} Q${x - 3.5 * s} ${y + 6 * s} ${x} ${y}Z"/>`;
const PIP_HEART = (x, y, s = 1, play = "") => `<g transform="translate(${x} ${y}) scale(${s})"><path class="m-heart${play ? ` m-hide m-play" style="--play:${play}` : ""}"
  d="M0 0 C-10 -8 -11 -18 -4 -20 Q0 -21 1 -15 Q3 -21 8 -19 C15 -15 9 -6 0 0Z"/></g>`;
const PIP_BALL = (x, y, i, [sx, sy]) => `<g class="m-jx" transform="translate(${sx} 0)" style="animation-delay:${-i * 1.6}s">
  <g class="m-jy" transform="translate(0 ${sy})" style="animation-delay:${-i * 1.6}s"><circle class="m-ball c${i + 1}" cx="${x}" cy="${y}" r="6.5"/></g></g>`;
// A part a click plays (pipClick's "play" act): class="m-play" and its one-shot in --play (the .mascot[data-play] rule);
// with m-hide it is seen only then.
const PIP_PLAY = (play, hide = false) => `class="${hide ? "m-hide " : ""}m-play" style="--play:${play}"`;
const PIP_MOODS = {
  excited: { label: "Pip, the mascot, excited, with a microphone", art: PIP_STAND(
    `${PIP_WING(34, 70, -40)}${PIP_FACE(PIP_OPEN_EYES(1, -1), PIP_GRIN)}`,
    `<rect class="m-hat" x="108" y="100" width="9" height="28" rx="4" transform="rotate(22 112 114)"/><circle class="m-steel" cx="119" cy="95" r="12"/>
     <path class="m-spine" d="M110 91 H128 M109 97 H129 M116 84 V106 M123 84 V106"/>${PIP_WING(108, 127, 60)}
     <g class="m-conf">${PIP_SPARK(28, 38, 8)}${PIP_SPARK(135, 52, 7)}${PIP_SPARK(24, 108, 5)}</g>`) },
  focused: { label: "Pip, the mascot, focused, going over its note cards", art: PIP_STAND(
    `${PIP_FACE(`${PIP_OPEN_EYES(0, 3, true)}<path class="m-brow" d="M57 51 L72 53 M103 51 L88 53"/>`, `<path class="m-mouth" d="M74 85 Q80 90 86 85"/>`)}`,
    `<rect class="m-prop" x="56" y="107" width="46" height="31" rx="4" transform="rotate(-9 79 122)"/><rect class="m-prop" x="57" y="108" width="47" height="32" rx="4"/>
     <path class="m-mark" d="M64 117 H90"/><path class="m-slot" d="M64 126 H97 M64 133 H88"/>${PIP_WING(55, 124, -52)}${PIP_WING(107, 124, 52)}`) },
  relaxed: { label: "Pip, the mascot, relaxed, with a warm mug", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_SHUT_EYES, `<path class="m-mouth" d="M72 84 Q80 92 88 84"/>`)}`,
    `<path class="m-prop" d="M128 113 Q142 113 140 122 Q138 130 127 129" style="fill:none;stroke-width:3.5"/><rect class="m-warm" x="97" y="105" width="32" height="31" rx="7"/>
     <path class="m-steam" d="M106 99 Q100 92 106 86 Q111 80 106 74 M119 99 Q113 92 119 86"/>${PIP_WING(100, 125, 62)}`) },
  eager: { label: "Pip, the mascot, eager, sending off a paper plane", art: PIP_STAND(
    `${PIP_LEFT}${PIP_WING(122, 66, 42)}${PIP_FACE(PIP_OPEN_EYES(3, -3), PIP_GRIN)}`,
    `<g class="m-float"><path class="m-prop" d="M101 39 L142 20 L127 56 L119 45 Z"/><path class="m-mark" d="M119 45 L142 20"/></g>
     <path class="m-trail" d="M98 24 Q82 18 66 22 M106 56 Q112 62 108 70"/>`) },
  hopeful: { label: "Pip, the mascot, hopeful, minding a little sprout", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_OPEN_EYES(1, -3), PIP_SMILE)}`,
    `<path class="m-stalk" d="M119 117 Q118 104 121 95"/><path class="m-leaf" d="M120 105 Q105 106 102 91 Q118 89 120 105Z"/><path class="m-leaf" d="M121 96 Q123 81 140 80 Q139 97 121 96Z"/>
     <path class="m-warm" d="M103 117 H136 L131 143 Q130 146 126 146 H113 Q109 146 108 143 Z"/><rect class="m-warm" x="100" y="114" width="39" height="8" rx="3"/>${PIP_WING(103, 130, 55)}
     <g class="m-conf">${PIP_SPARK(130, 40, 7)}${PIP_SPARK(28, 52, 5)}</g>`) },
  cheering: { label: "Pip, the mascot, cheering with pom-poms", art: PIP_STAND(
    `${PIP_WING(36, 66, -48)}${PIP_WING(124, 66, 48)}${PIP_FACE(PIP_HAPPY_EYES, PIP_GRIN)}`,
    `${[[29, 62, "m-warm"], [131, 62, "m-gold"]].map(([x, y, c]) => `<g class="m-float">${[[0, 0], [-8, -5], [8, -5], [-7, 6], [7, 6], [0, -10], [0, 10]]
       .map(([dx, dy]) => `<circle class="${c}" cx="${x + dx}" cy="${y + dy}" r="6"/>`).join("")}</g>`).join("")}
     <g class="m-conf"><rect class="c1" x="46" y="20" width="6" height="6" rx="2"/><circle class="c3" cx="108" cy="22" r="3.5"/><rect class="c4" x="134" y="96" width="6" height="6" rx="2" transform="rotate(25 137 99)"/>
       <circle class="c2" cx="24" cy="100" r="3.5"/><circle class="c1" cx="80" cy="17" r="3"/></g>`) },
  detective: { label: "Pip, the mascot, a detective with a magnifying glass", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(`${PIP_OPEN_EYES(2, 1)}<circle class="m-eye" cx="97" cy="66" r="14"/><circle class="m-pupil" cx="99" cy="68" r="8"/><circle class="m-glint" cx="102" cy="65" r="2.6"/>`,
      `<path class="m-mouth" d="M70 88 Q77 93 86 87"/>`)}
     <path class="m-hat" d="M44 47 Q48 17 80 17 Q112 17 116 47 Q80 37 44 47Z"/><path class="m-hat" d="M44 47 Q31 49 29 58 Q42 57 52 50 Z M116 47 Q129 49 131 58 Q118 57 108 50 Z"/>
     <path class="m-spine" d="M80 18 V40 M60 22 Q56 32 57 43 M100 22 Q104 32 103 43"/><circle class="m-warm" cx="80" cy="17" r="3.5"/>`,
    `<path class="m-rod" d="M110 94 L134 126"/><circle class="m-glass" cx="97" cy="80" r="18"/>${PIP_WING(125, 124, -38)}`) },
  counting: { label: "Pip, the mascot, counting stacks of coins", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(2, 3), `<path class="m-mouth" d="M73 85 Q80 93 87 85"/>`)}`,
    `${[142, 135, 128].map(y => PIP_COIN(34, y)).join("")}${[142, 135, 128, 121, 114].map(y => PIP_COIN(125, y)).join("")}
     ${PIP_WING(47, 113, -38)}${PIP_WING(109, 108, 62)}<g class="m-float"><circle class="m-gold" cx="125" cy="92" r="11"/><path class="m-spine" d="M125 86 V98"/></g>
     <g class="m-conf">${PIP_SPARK(135, 52, 6)}${PIP_SPARK(24, 96, 5)}</g>`) },
  waving: { label: "Pip, the mascot, waving hello", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_OPEN_EYES(0, 0), PIP_GRIN)}`,
    `<g class="m-wave"><ellipse class="m-wing" cx="128" cy="67" rx="9.5" ry="23" transform="rotate(32 128 67)"/></g>
     <path class="m-trail" d="M132 34 Q142 42 142 54 M122 26 Q128 28 132 31"/>
     <g class="m-float"><path class="m-heart" d="M30 48 C20 40 19 30 26 28 Q30 27 31 33 Q33 27 38 29 C45 33 39 42 30 48Z"/></g>`) },
  talking: { label: "Pip, the mascot, reading you the brief", art: PIP_STAND(
    `${PIP_LEFT}${PIP_RIGHT}${PIP_FACE(PIP_OPEN_EYES(0, 0), `<g class="m-talk"><ellipse class="m-mouth-open" cx="80" cy="88" rx="7.5" ry="6.5"/></g>`)}`,
    `<g class="m-waves"><path class="m-trail" d="M127 76 Q134 86 127 96"/><path class="m-trail" d="M137 68 Q149 86 137 104"/></g>`) },
  studying: { label: "Pip, the mascot, studying in a graduation cap", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(0, 3, true), PIP_SMILE)}
     <path class="m-hat" d="M56 35 Q80 27 104 35 L104 45 Q80 38 56 45Z"/><path class="m-hat" d="M36 31 L80 16 L124 31 L80 46Z"/>
     <path class="m-stalk" d="M80 30 L117 35 V50"/><circle class="m-gold" cx="117" cy="53" r="4.5"/>`,
    `<path class="m-tray" d="M44 112 Q62 105 80 114 Q98 105 116 112 V139 Q98 133 80 143 Q62 133 44 139 Z"/>
     <path class="m-slot" d="M53 119 Q63 117 72 121 M53 129 Q63 127 72 131 M88 121 Q97 117 107 119 M88 131 Q97 127 107 129"/><path class="m-spine" d="M80 114 V143"/>
     ${PIP_WING(45, 123, -34)}${PIP_WING(115, 123, 34)}`) },
  busy: { label: "Pip, the mascot, busy at work among turning gears", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(`${PIP_OPEN_EYES(3, 1)}<path class="m-brow" d="M56 52 L73 53 M104 52 L87 53"/>`, `<path class="m-mouth" d="M73 87 Q80 84 87 87"/>`)}`,
    `${PIP_GEAR(121, 117, 21)}${PIP_GEAR(135, 87, 10, "m-gold")}${PIP_WING(103, 112, 70)}<path class="m-trail" d="M26 52 H16 M30 66 H18 M26 80 H20"/>`) },
  dozing: { label: "Pip, the mascot, dozing in a nightcap", art: PIP_STAND(
    `${PIP_WING(41, 95, 10)}${PIP_WING(119, 95, -10)}${PIP_FACE(PIP_SHUT_EYES, `<ellipse class="m-mouth-open" cx="80" cy="88" rx="3.5" ry="4"/>`)}
     <path class="m-hat" d="M46 46 Q56 14 86 19 Q112 22 126 54 Q112 42 114 49 Q82 33 46 46Z"/><path class="m-prop" d="M45 44 Q80 30 115 47 L112 55 Q80 40 48 52Z"/>
     <circle class="m-prop" cx="128" cy="59" r="7"/>`,
    `<path class="m-zzz" d="M18 34 H26 L18 43 H26"/><path class="m-zzz" d="M27 17 H39 L27 30 H39"/>`) },
  tinkering: { label: "Pip, the mascot, tinkering with a wrench", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_OPEN_EYES(2, 2), `<path class="m-mouth" d="M72 86 Q80 93 88 85"/><path class="m-mouth" d="M84 90 Q87 95 89 87"/>`)}
     <path class="m-brow" d="M38 52 Q80 34 122 52" opacity=".55"/><circle class="m-glass" cx="65" cy="43" r="9.5"/><circle class="m-glass" cx="95" cy="43" r="9.5"/>`,
    `<g transform="rotate(32 121 104)"><path class="m-steel" d="M117 92 Q106 88 107 76 Q108 70 113 67 V79 H129 V67 Q135 70 135 77 Q135 89 125 92 V132 Q121 137 117 132 Z"/></g>
     ${PIP_WING(112, 115, 62)}${PIP_GEAR(28, 128, 12, "m-gold")}`) },
  worried: { label: "Pip, the mascot, worried", art: PIP_STAND(
    `${PIP_FACE(`${PIP_OPEN_EYES(0, 2)}<path class="m-brow" d="M55 54 L72 47 M105 54 L88 47"/>`, `<path class="m-mouth" d="M70 89 Q74 83 78 88 Q82 93 86 87 Q88 85 90 87"/>`)}`,
    `${PIP_WING(56, 112, -62)}${PIP_WING(104, 112, 62)}<g class="m-float"><path class="m-drop" d="M128 38 Q139 54 133 60 Q128 65 123 60 Q117 54 128 38Z"/></g>`) },
  waiting: { label: "Pip, the mascot, peeking over an empty tray", art: `${PIP_SHADOW}
    <g class="m-bob">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(0, 1), PIP_SMILE)}</g>
    ${PIP_TRAY(PIP_EMPTY_TRAY)}${PIP_WINGS_DOWN}` },
  ready: { label: "Pip, the mascot, minding a tray with letters in it", art: `${PIP_SHADOW}
    <g transform="rotate(-20 38 82)"><rect class="m-sheet" x="22" y="58" width="32" height="46" rx="4"/><path class="m-mark" d="M28 67 H38 M28 75 H35"/></g>
    <g transform="rotate(20 122 82)"><rect class="m-sheet" x="106" y="58" width="32" height="46" rx="4"/><path class="m-mark" d="M122 67 H132 M125 75 H132"/></g>
    <g class="m-bob">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(0, 1), `<path class="m-mouth-open" d="M72 83 Q80 96 88 83 Z"/>`)}</g>
    ${PIP_TRAY(`<path class="m-star" d="M80 111 L83.5 118 L91 119 L85.5 124.5 L87 132 L80 128.5 L73 132 L74.5 124.5 L69 119 L76.5 118 Z"/>`)}${PIP_WINGS_DOWN}` },
  reading: { label: "Pip, the mascot, reading", art: `${PIP_SHADOW}
    <g class="m-bob">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(0, 3, true), PIP_SMILE)}</g>
    <path class="m-tray" d="M30 104 Q56 95 80 107 Q104 95 130 104 V141 Q104 133 80 145 Q56 133 30 141 Z"/>
    <path class="m-slot" d="M42 114 Q56 110 70 117 M42 126 Q56 122 70 129 M90 117 Q104 110 118 114 M90 129 Q104 122 118 126"/>
    <path class="m-spine" d="M80 107 V145"/>
    <ellipse class="m-wing" cx="32" cy="116" rx="10" ry="7" transform="rotate(-24 32 116)"/><ellipse class="m-wing" cx="128" cy="116" rx="10" ry="7" transform="rotate(24 128 116)"/>` },
  // the loading panel's: its bottom is a ledge (the panel's top edge, 8 units above the drawing's own), the body behind
  // it cut off by the nested svg, the wings over it
  peeking: { label: "Pip, the mascot, peeking over the edge and reading along", box: "24 10 112 98", art: `
    <svg x="0" y="0" width="160" height="100" viewBox="0 0 160 100"><g class="m-bob">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(0, 3, true), PIP_SMILE)}</g></svg>
    <ellipse class="m-wing" cx="52" cy="100" rx="12" ry="7"/><ellipse class="m-wing" cx="108" cy="100" rx="12" ry="7"/>` },
  celebrating: { label: "Pip, the mascot, cheering with both wings up", art: `${PIP_SHADOW}
    <g class="m-conf"><rect class="c1" x="20" y="24" width="7" height="7" rx="2"/><circle class="c2" cx="138" cy="30" r="4"/>
      <rect class="c3" x="128" y="62" width="6" height="6" rx="2" transform="rotate(25 131 65)"/><circle class="c4" cx="26" cy="64" r="3.5"/>
      <rect class="c2" x="104" y="10" width="6" height="6" rx="2" transform="rotate(-20 107 13)"/><circle class="c1" cx="50" cy="8" r="3"/></g>
    <g class="m-bob"><g transform="translate(0 -14)">${PIP_BODY}
      <ellipse class="m-wing" cx="33" cy="66" rx="12" ry="7.5" transform="rotate(-48 33 66)"/><ellipse class="m-wing" cx="127" cy="66" rx="12" ry="7.5" transform="rotate(48 127 66)"/>
      ${PIP_FACE(`<path class="m-happy" d="M55 67 Q65 57 75 67 M85 67 Q95 57 105 67"/>`, `<path class="m-mouth-open" d="M70 80 Q80 98 90 80 Z"/>`)}</g></g>
    ${PIP_TRAY(`<circle class="m-tick-bg" cx="80" cy="123" r="11"/><path class="m-tick" d="M74 123 L78.5 127.5 L87 118"/>`)}` },
  curious: { label: "Pip, the mascot, tilting its head, curious", art: `${PIP_SHADOW}
    <g class="m-bob"><g transform="rotate(-6 80 120)">${PIP_BODY}${PIP_FACE(PIP_OPEN_EYES(2, -2), `<ellipse class="m-mouth-open" cx="80" cy="88" rx="4" ry="5"/>`)}</g>
      <g class="m-bubble"><circle cx="131" cy="30" r="15"/><path d="M118 40 L113 49 L127 43Z"/><text x="131" y="37" text-anchor="middle">?</text></g></g>
    ${PIP_TRAY(PIP_EMPTY_TRAY)}${PIP_WINGS_DOWN}` },
  // Pip with a prop it plays with: each moves in a small calm loop, and a click plays its own one-shot (`lines` are
  // what it says then, `bits` what it throws). Shown in turn with the pose of a moment (PIP_STAND_INS).
  watering: { label: "Pip, the mascot, watering its potted sprout, which grows a new leaf", art: PIP_STAND(
    `${PIP_RIGHT}${PIP_FACE(PIP_OPEN_EYES(-3, 3), PIP_SMILE)}`,
    `<path class="m-stalk" d="M32 124 Q31 116 33 109"/><path class="m-leaf" d="M32 118 Q21 119 19 109 Q30 108 32 118Z"/>
     <path class="m-leaf m-grow m-play" style="--play:mascot-sprout 1.6s ease-in-out;transform-origin:33px 110px" d="M33 110 Q35 100 46 99 Q45 110 33 110Z"/>
     <path class="m-warm" d="M19 128 H47 L43 145 Q42 148 39 148 H27 Q24 148 23 145 Z"/><rect class="m-warm" x="17" y="123" width="32" height="7" rx="3"/>
     <g class="m-pour" style="transform-origin:62px 108px"><path class="m-steel" d="M54 101 L39 90 L36 94 L52 108 Z"/>
       <ellipse class="m-steel" cx="37" cy="92" rx="3" ry="5.5" transform="rotate(55 37 92)"/>
       <path class="m-steel" d="M50 96 H72 L70 114 Q69 117 66 117 H56 Q53 117 52 114 Z"/><path class="m-handle" d="M71 99 Q81 104 70 112"/>
       <g class="m-drops">${PIP_DROP(35, 97, .8)}${PIP_DROP(30, 99, .7)}${PIP_DROP(39, 100, .7)}</g></g>
     ${PIP_WING(67, 113, -50)}<g ${PIP_PLAY("mascot-pop 1.6s ease-out", true)}>${PIP_SPARK(48, 96, 6)}${PIP_SPARK(20, 102, 4)}</g>`),
    lines: ["Look, a brand new leaf! Growth takes time.", "A little care each day. That's the trick!"] },
  sipping: { label: "Pip, the mascot, sipping a warm drink", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_SHUT_EYES, `<path class="m-mouth" d="M74 85 Q79 89 84 85"/>`)}`,
    `<g class="m-sip m-play" style="--play:mascot-gulp 1.6s ease-in-out;transform-origin:112px 120px">
       <path class="m-steam" d="M106 88 Q101 81 106 75 Q110 69 106 63"/><path class="m-steam" d="M117 88 Q112 81 117 75"/>
       <path class="m-cup-handle" d="M122 100 Q133 100 132 108 Q131 116 121 115"/><rect class="m-warm" x="99" y="94" width="25" height="25" rx="6"/>
       <ellipse class="m-coffee" cx="111.5" cy="97.5" rx="9.5" ry="2.6"/>${PIP_WING(104, 118, 62)}</g>
     ${PIP_HEART(110, 70, .8, "mascot-rise 1.8s ease-out")}`),
    lines: ["Ahh. A warm sip, then the next step.", "Breaks count as progress too!"] },
  peering: { label: "Pip, the mascot, peering at a page through a magnifying glass", art: PIP_STAND(
    `${PIP_FACE(`${PIP_OPEN_EYES(0, 4, true)}<path class="m-brow" d="M57 50 Q65 45 72 49 M88 49 Q95 45 103 50"/>`, `<ellipse class="m-mouth-open" cx="80" cy="88" rx="3.5" ry="4"/>`)}`,
    `<g transform="rotate(-6 70 124)"><rect class="m-sheet" x="44" y="108" width="50" height="36" rx="4"/><path class="m-mark" d="M51 117 H74"/>
       <path class="m-slot" d="M51 126 H86 M51 134 H80"/></g>${PIP_WING(46, 128, -50)}
     <g class="m-sweep"><path class="m-rod" d="M91 131 L106 143"/><circle class="m-glass" cx="82" cy="122" r="13"/>
       <g ${PIP_PLAY("mascot-pop 1.6s ease-out", true)}>${PIP_SPARK(82, 122, 7)}</g>${PIP_WING(112, 140, 40)}</g>`),
    lines: ["Found it! A detail worth a closer look.", "Read it twice, apply once!"] },
  letter: { label: "Pip, the mascot, opening an envelope with a letter in it", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(0, 3), `<ellipse class="m-mouth-open" cx="80" cy="88" rx="4.5" ry="5"/>`)}`,
    `<rect class="m-prop" x="52" y="118" width="56" height="28" rx="4"/><path class="m-prop" d="M52 120 L80 104 L108 120 Z"/>
     <g class="m-letter m-play" style="--play:mascot-unseal 1.8s ease-in-out"><rect class="m-sheet" x="60" y="108" width="40" height="32" rx="3"/>
       <path class="m-slot" d="M66 127 H94 M66 134 H88"/>${PIP_HEART(80, 122, .42)}</g>
     <path class="m-prop" d="M52 120 L80 135 L108 120 V142 Q108 146 104 146 H56 Q52 146 52 142 Z"/><path class="m-spine" d="M53 145 L73 131 M107 145 L87 131"/>
     ${PIP_WING(53, 132, -52)}${PIP_WING(107, 132, 52)}${PIP_HEART(80, 100, .7, "mascot-rise 1.8s ease-out .3s")}`),
    lines: ["Ooh, a letter! Good news loves a ready reply.", "Something new came in. Let's read it!"] },
  launching: { label: "Pip, the mascot, flying a paper plane in a loop", art: PIP_STAND(
    `${PIP_RIGHT}${PIP_WING(36, 64, -40)}${PIP_FACE(PIP_OPEN_EYES(-3, -3), PIP_GRIN)}`,
    `<path class="m-trail" d="M62 34 Q50 52 34 54"/>
     <g class="m-loop m-play" style="--play:mascot-loopdeloop 1.5s ease-in-out"><path class="m-prop" d="M22 36 L60 22 L47 52 L41 42 Z"/><path class="m-mark" d="M41 42 L60 22"/></g>
     <g class="m-conf">${PIP_SPARK(128, 38, 6)}${PIP_SPARK(140, 72, 4)}</g>`),
    lines: ["Whoosh! Off it goes. Send yours too!", "A loop-de-loop for every one you send!"] },
  bookish: { label: "Pip, the mascot, in reading glasses, turning the pages of a book", art: PIP_STAND(
    `${PIP_FACE(`${PIP_OPEN_EYES(0, 3, true)}<circle class="m-specs" cx="65" cy="66" r="13"/><circle class="m-specs" cx="95" cy="66" r="13"/><path class="m-specs" d="M78 64 Q80 61 82 64"/>`, PIP_SMILE)}`,
    `<path class="m-tray" d="M42 112 Q61 104 80 113 Q99 104 118 112 V142 Q99 135 80 145 Q61 135 42 142 Z"/>
     <path class="m-sheet" d="M46 114 Q62 107 80 115 V141 Q62 134 46 139 Z"/><path class="m-sheet" d="M80 115 Q98 107 114 114 V139 Q98 134 80 141 Z"/>
     <path class="m-slot" d="M52 121 Q62 118 72 122 M52 130 Q62 127 72 131 M88 122 Q98 118 108 121 M88 131 Q98 127 108 130"/>
     <path class="m-sheet m-page m-play" style="--play:mascot-flip .6s ease-in-out 3" d="M80 115 Q98 107 114 114 V139 Q98 134 80 141 Z"/>
     <path class="m-ribbon" d="M98 140 V150 L101 147 L104 150 V139"/>${PIP_WING(44, 127, -34)}${PIP_WING(116, 127, 34)}`),
    lines: ["Page by page, chapter by chapter!", "Every page makes you a little sharper."] },
  stargazing: { label: "Pip, the mascot, looking at the stars through a telescope", art: PIP_STAND(
    `${PIP_FACE(`<path class="m-happy" d="M56 66 Q65 71 74 66"/><g class="m-eyes"><circle class="m-eye" cx="95" cy="66" r="11"/>
       <circle class="m-pupil" cx="92" cy="63" r="5.5"/><circle class="m-glint" cx="94" cy="61" r="1.9"/></g>`, PIP_SMILE)}`,
    `<g class="m-scope m-play" style="--play:mascot-twirl 1.2s ease-in-out;transform-origin:58px 84px">
       <path class="m-tube" d="M58 84 L31 55"/><path class="m-tube-end" d="M33 57 L24 47"/></g>${PIP_WING(52, 102, -30)}
     <g class="m-conf">${PIP_SPARK(20, 22, 6)}${PIP_SPARK(46, 18, 4)}${PIP_SPARK(130, 28, 5)}</g>
     <g class="m-float"><circle class="m-warm" cx="134" cy="58" r="6"/><ellipse class="m-ring" cx="134" cy="58" rx="11" ry="3.5" transform="rotate(-18 134 58)"/></g>
     <g ${PIP_PLAY("mascot-shoot 1.4s ease-out", true)}><path class="m-shoot" d="M142 18 L120 28"/>${PIP_SPARK(142, 18, 5)}</g>`,
    `<path class="m-leg" d="M42 68 L26 146 M42 68 L50 146 M42 68 L38 146"/>`),
    lines: ["Make a wish! I see a shooting star.", "Aim high. The right role is out there!"] },
  juggling: { label: "Pip, the mascot, juggling three balls", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(0, -4), `<path class="m-mouth" d="M73 85 Q80 92 87 85"/>`)}`,
    `${PIP_WING(30, 104, -62)}${PIP_WING(130, 104, 62)}${[[0, 0], [52, -64], [92, -30]].map((still, i) => PIP_BALL(28, 94, i, still)).join("")}
     <g ${PIP_PLAY("mascot-toss 1.6s ease-out", true)}><path class="m-star" d="M80 52 L83.5 59 L91 60 L85.5 65.5 L87 73 L80 69.5 L73 73 L74.5 65.5 L69 60 L76.5 59 Z"/></g>`),
    lines: ["Keeping it all in the air. You too!", "Whoops, a bonus star! Nice catch!"] },
  drizzle: { label: "Pip, the mascot, staying dry under an umbrella in a light drizzle", art: PIP_STAND(
    `${PIP_LEFT}${PIP_FACE(PIP_OPEN_EYES(-1, -2), PIP_SMILE)}`,
    `<g class="m-rain m-play" style="--play:mascot-hush 1.8s ease-in-out"><path d="M22 70 l-3 9"/><path d="M30 92 l-3 9"/><path d="M19 112 l-3 9"/>
       <path d="M141 64 l-3 9"/><path d="M136 88 l-3 9"/><path d="M142 110 l-3 9"/></g><ellipse class="m-puddle" cx="30" cy="146" rx="13" ry="2.5"/>
     <g class="m-sway m-play" style="--play:mascot-twirl 1.2s ease-in-out;transform-origin:118px 112px">
       <path class="m-handle" d="M92 28 L118 110 Q120 118 112 118"/>
       <g transform="rotate(-17 92 28)"><path class="m-canopy" d="M40 52 Q44 16 92 16 Q140 16 144 52 Q131 45 118 52 Q105 45 92 52 Q79 45 66 52 Q53 45 40 52Z"/>
         <path class="m-canopy-rib" d="M92 16 Q78 30 66 52 M92 16 V52 M92 16 Q106 30 118 52"/><circle class="m-gold" cx="92" cy="14" r="3"/></g></g>
     ${PIP_WING(116, 112, -30)}<g ${PIP_PLAY("mascot-pop 1.8s ease-out", true)}>${PIP_SPARK(24, 84, 7)}${PIP_SPARK(140, 96, 5)}</g>`),
    lines: ["A little rain never stopped us!", "Clouds pass. This one will too."] },
  trophy: { label: "Pip, the mascot, raising a trophy among confetti", art: PIP_STAND(
    `${PIP_LEFT}${PIP_WING(122, 66, 42)}${PIP_FACE(PIP_HAPPY_EYES, PIP_GRIN)}`,
    `<g class="m-float"><g ${PIP_PLAY("mascot-hoist 1.4s ease-in-out")}>
       <path class="m-gold-line" d="M108 26 Q98 26 100 34 Q102 40 110 39 M134 26 Q144 26 142 34 Q140 40 132 39"/>
       <path class="m-gold" d="M106 21 H136 Q136 42 121 46 Q106 42 106 21Z"/><rect class="m-gold" x="118" y="45" width="6" height="8"/>
       <rect class="m-gold" x="112" y="52" width="18" height="6" rx="2"/><path class="m-shine" d="M111 26 Q111 35 116 40"/></g></g>
     <g class="m-conf"><rect class="c1" x="24" y="30" width="6" height="6" rx="2"/><circle class="c3" cx="52" cy="20" r="3.5"/>
       <rect class="c2" x="88" y="14" width="6" height="6" rx="2" transform="rotate(25 91 17)"/><circle class="c4" cx="20" cy="70" r="3"/>
       <circle class="c2" cx="140" cy="66" r="3"/>${PIP_SPARK(144, 20, 5)}</g>`),
    lines: ["We did it! Take a bow, champ!", "A win is a win. Savour it!"], bits: ["confetti", 24] },
  typing: { label: "Pip, the mascot, tapping away on a laptop", art: PIP_STAND(
    `${PIP_FACE(PIP_OPEN_EYES(0, 4, true), `<path class="m-mouth" d="M74 86 Q80 90 86 86"/>`)}`,
    `<ellipse class="m-screenlight" cx="80" cy="102" rx="32" ry="9"/><rect class="m-lid" x="50" y="104" width="60" height="38" rx="5"/>
     ${PIP_HEART(80, 130, .55)}<rect class="m-base" x="44" y="140" width="72" height="6" rx="3"/>
     <g class="m-tap">${PIP_WING(54, 104, -70)}</g><g class="m-tap">${PIP_WING(106, 104, 70)}</g>
     <g ${PIP_PLAY("mascot-pop 1.8s ease-out", true)}><circle class="m-tick-bg" cx="126" cy="44" r="11"/><path class="m-tick" d="M120 44 L124.5 48.5 L132 40"/></g>`),
    lines: ["Tap tap tap... done! Sent with care.", "One more draft, a little better each time!"] },
  floating: { label: "Pip, the mascot, lifted off its feet by a balloon", art: `<ellipse class="m-shadow m-shrink" cx="80" cy="147" rx="44" ry="3.5"/>
    <g class="m-lift m-play" style="--play:mascot-uplift 1.8s ease-in-out"><path class="m-feet" d="M68 132 L65 141 M59 142 H70 M92 132 L95 141 M90 142 H101"/>
      <g class="m-sway" style="transform-origin:130px 76px"><path class="m-string" d="M130 76 Q124 66 128 52"/>
        <ellipse class="m-balloon" cx="128" cy="36" rx="13" ry="16"/><path class="m-balloon" d="M128 51 L125 55 H131 Z"/><ellipse class="m-sheen" cx="123" cy="29" rx="3.5" ry="6" transform="rotate(20 123 29)"/></g>
      <g class="m-bob"><g transform="translate(0 10)">${PIP_BODY}${PIP_LEFT}${PIP_WING(122, 66, 42)}${PIP_FACE(PIP_OPEN_EYES(2, -3), PIP_GRIN)}</g></g></g>`,
    lines: ["Wheee! Spirits up, feet up!", "Up we go! Light as a feather."] },
};
// The moments Pip turns up for, each with its usual pose (the key: the one a spot asks for) and the poses with a prop that
// take turns with it there (pipVary), so the same spot doesn't always show the same Pip.
const PIP_STAND_INS = {
  waiting: { moment: "an empty queue, nothing new", poses: ["watering", "sipping", "bookish", "juggling"] },
  relaxed: { moment: "a calm day, nothing booked", poses: ["sipping", "watering", "bookish"] },
  dozing: { moment: "all quiet, nothing new", poses: ["bookish", "sipping"] },
  reading: { moment: "searching and loading", poses: ["peering", "stargazing", "typing"] },
  busy: { moment: "checking boards, scoring", poses: ["typing", "juggling"] },
  curious: { moment: "nothing matches, looking into it", poses: ["peering", "stargazing"] },
  ready: { moment: "a new match", poses: ["letter", "floating"] },
  eager: { moment: "jobs ready to send", poses: ["launching"] },
  hopeful: { moment: "applied, awaiting replies", poses: ["watering", "launching", "floating"] },
  cheering: { moment: "applied and moving, an offer", poses: ["trophy", "launching"] },
  celebrating: { moment: "all done, a cleared queue", poses: ["trophy", "floating"] },
  focused: { moment: "an interview ahead", poses: ["bookish", "typing", "sipping"] },
  worried: { moment: "something went wrong", poses: ["drizzle"] },
};
function mascot(mood = "waiting", width = 168, box = null) {
  const name = mood in PIP_MOODS ? mood : "waiting", t = document.createElement("template");
  const view = box || PIP_MOODS[name].box || "0 0 160 150", [, , w, tall] = view.split(" ").map(Number);
  t.innerHTML = `<svg class="mascot" data-mood="${name}" viewBox="${view}" width="${width}" height="${Math.round(width * tall / w)}" role="img" aria-label="${PIP_MOODS[name].label}">${PIP_MOODS[name].art}</svg>`;
  return t.content.firstElementChild;
}
// Pip takes turns with its props: a spot that asks for a pose may show one of its stand-ins (PIP_STAND_INS) instead, the
// next in turn on each visit. The pick holds while the page is open (a tab drawn again keeps its Pip), and the turn moves
// on only once a pose has been up for PIP_TURN_MS, so a quick reload shows the same Pip.
const PIP_TURN_MS = 20000, pipTurns = new Map();
function pipVary(mood) {
  const poses = [mood, ...(PIP_STAND_INS[mood]?.poses || [])];
  if (poses.length < 2) return mood;
  if (!pipTurns.has(mood)) {
    const turn = Number(remembered(`pip.turn.${mood}`, "0")) % poses.length || 0;
    pipTurns.set(mood, poses[turn]);
    setTimeout(() => remember(`pip.turn.${mood}`, String((turn + 1) % poses.length)), PIP_TURN_MS);
  }
  return pipTurns.get(mood);
}
// A Pip scrolled out of view holds still: data-away pauses its loops (the .mascot[data-away] rule).
const pipSeen = "IntersectionObserver" in window ? new IntersectionObserver(seen => {
  for (const e of seen) {
    if (!e.target.isConnected) pipSeen.unobserve(e.target);
    else e.target.toggleAttribute("data-away", !e.isIntersecting);
  }
}) : null;
// Pip for a spot on the page: the pose asked for (data-anchor) or the stand-in whose turn it is, held still out of view.
function pipArt(mood, width, box) {
  const art = mascot(pipVary(mood), width, box);
  art.dataset.anchor = mood in PIP_MOODS ? mood : "waiting";
  pipSeen?.observe(art);
  return art;
}
