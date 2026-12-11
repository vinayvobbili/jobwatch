# ruff: noqa: E501
"""Original drawn pictures for the videos' opening scene: small SVG illustrations on made-up data (Initech, Globex,
Umbrella), in jobwatch's violet look. No real site's logo, colours or page is imitated. The application form is not
drawn: "form" frames real pictures of the demo's forms (realpages.form_stills).

    art("spreadsheet")   # the SVG markup of one picture (viewBox 560 x 420)

The opening shows at most three, each with a two-word label from the video's story; the narration carries the rest.
"""

from __future__ import annotations

import math

INK, PAPER, VIOLET, PINK, AMBER, GREEN, BLUE, MIST = "#2a2150", "#f7f5ff", "#7c5cff", "#ff6b9d", "#ffb547", "#34d399", \
    "#4f8cff", "#d9d3ff"
FONT = 'font-family="-apple-system, Helvetica, Arial, sans-serif"'


def svg(body: str) -> str:
    return (f'<svg viewBox="0 0 560 420" xmlns="http://www.w3.org/2000/svg" role="img" {FONT}>'
            f'<ellipse cx="280" cy="392" rx="210" ry="16" fill="rgba(0,0,0,.28)"/>{body}</svg>')


def paper(x, y, w, h, fill=PAPER, stroke=VIOLET, r=18, extra="") -> str:
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="4" {extra}/>')


def bar(x, y, w, color=MIST, h=12) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2}" fill="{color}"/>'


def text(x, y, s, size=26, fill=INK, weight=700, anchor="start", extra="") -> str:
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}" {extra}>{s}</text>')


def spreadsheet() -> str:
    cols = (40, 190, 360)
    rows = [("Initech", "Applied", GREEN), ("Globex", "Waiting", AMBER), ("Umbrella", "?", MIST),
            ("Hooli", "Applied", GREEN), ("Soylent", "?", MIST)]
    body = [paper(20, 30, 520, 330, fill="#ffffff"),
            f'<rect x="22" y="32" width="516" height="52" rx="16" fill="{VIOLET}"/>',
            text(cols[0], 67, "Company", 24, "#fff"), text(cols[1], 67, "Role", 24, "#fff"),
            text(cols[2], 67, "Status", 24, "#fff")]
    for i, (name, status, color) in enumerate(rows):
        y = 118 + i * 48
        body += [f'<line x1="26" y1="{y + 20}" x2="534" y2="{y + 20}" stroke="{MIST}" stroke-width="2"/>',
                 text(cols[0], y + 10, name, 23), bar(cols[1], y - 6, 110), f'<circle cx="{cols[2] + 12}" '
                 f'cy="{y + 2}" r="11" fill="{color}"/>', text(cols[2] + 32, y + 10, status, 21, "#5b5380", 600)]
    body.append('<g transform="rotate(-9 300 250)">'
                f'<rect x="130" y="212" width="340" height="86" rx="14" fill="rgba(255,255,255,.9)" stroke="{PINK}" '
                'stroke-width="6"/>' + text(300, 250, "LAST UPDATED", 26, PINK, 800, "middle") +
                text(300, 284, "3 weeks ago", 30, PINK, 800, "middle") + "</g>")
    return svg("".join(body))


def boards() -> str:
    cards = [("Umbrella", "U", PINK, 56, 30, 4), ("Globex", "G", BLUE, 40, 112, -3), ("Initech", "I", VIOLET, 24, 194, 2)]
    body = []
    for name, letter, color, x, y, tilt in cards:
        body.append(f'<g transform="rotate({tilt} {x + 230} {y + 80})">' + paper(x, y, 460, 150, fill="#ffffff") +
                    f'<circle cx="{x + 56}" cy="{y + 56}" r="30" fill="{color}"/>' +
                    text(x + 56, y + 67, letter, 32, "#fff", 800, "middle") + text(x + 108, y + 54, name, 32) +
                    bar(x + 108, y + 72, 220) + bar(x + 108, y + 98, 150) +
                    f'<rect x="{x + 330}" y="{y + 40}" width="110" height="46" rx="23" fill="{GREEN}"/>' +
                    text(x + 385, y + 71, "Apply", 22, "#fff", 700, "middle") + "</g>")
    return svg("".join(body))


def window(x: int, y: int, shot: str) -> str:
    """A small browser window holding `shot`, a real picture of a page (blank without one)."""
    clip = f"win-{x}-{y}"
    image = (f'<image href="{shot}" x="{x}" y="{y + 34}" width="480" height="286" preserveAspectRatio="xMidYMin slice" '
             f'clip-path="url(#{clip})"/>') if shot else ""
    dots = "".join(f'<circle cx="{x + 22 + i * 20}" cy="{y + 17}" r="6" fill="{c}"/>'
                   for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")))
    return (f'<clipPath id="{clip}"><rect x="{x}" y="{y}" width="480" height="320" rx="18"/></clipPath>' +
            paper(x, y, 480, 320, fill="#ffffff") +
            f'<rect x="{x}" y="{y}" width="480" height="34" fill="{MIST}" clip-path="url(#{clip})"/>' + dots + image +
            f'<rect x="{x}" y="{y}" width="480" height="320" rx="18" fill="none" stroke="{VIOLET}" stroke-width="4"/>')


def form(shots: list[str] | None = None) -> str:
    """The same form again and again: real pictures of application forms (`shots`, back one first), stacked."""
    back, front = (shots or ["", ""])[:2]
    body = [window(52, 0, back), window(0, 78, front),  # the back one's company shows above the front one
            f'<g transform="translate(480 300) rotate(10)"><circle r="50" fill="{VIOLET}"/>'
            f'<path d="M-22 -8 A24 24 0 1 1 -6 22" fill="none" stroke="#fff" stroke-width="8" stroke-linecap="round"/>'
            f'<path d="M-30 -22 L-16 -4 L-38 0 Z" fill="#fff"/></g>']
    return svg(f'<g transform="translate(14 4)">{"".join(body)}</g>')


def tabs() -> str:
    body = [paper(14, 40, 532, 320, fill="#ffffff"), f'<rect x="16" y="42" width="528" height="60" rx="16" fill="{MIST}"/>']
    colors = [VIOLET, PINK, BLUE, AMBER, GREEN, VIOLET, PINK, BLUE]
    for i, c in enumerate(colors):
        x = 26 + i * 64
        body += [f'<rect x="{x}" y="58" width="58" height="44" rx="10" fill="#fff"/>',
                 f'<circle cx="{x + 16}" cy="80" r="8" fill="{c}"/>', bar(x + 30, 76, 20, MIST, 8)]
    for i in range(5):
        body += [bar(40, 130 + i * 44, 300 - (i % 3) * 50, MIST, 16), bar(380, 130 + i * 44, 120, "#efecff", 16)]
    return svg("".join(body))


def laptop() -> str:
    return svg(f'<rect x="90" y="60" width="380" height="250" rx="22" fill="{INK}" stroke="{VIOLET}" stroke-width="6"/>'
               f'<rect x="108" y="78" width="344" height="214" rx="10" fill="#ede9ff"/>'
               f'<path d="M30 322 H530 L500 352 H60 Z" fill="{MIST}" stroke="{VIOLET}" stroke-width="5"/>'
               f'<rect x="228" y="124" width="104" height="86" rx="16" fill="{VIOLET}"/>'
               f'<path d="M248 126 V104 A32 32 0 0 1 312 104 V126" fill="none" stroke="{VIOLET}" stroke-width="14"/>'
               f'<circle cx="280" cy="162" r="13" fill="#fff"/><rect x="274" y="166" width="12" height="28" rx="5" '
               f'fill="#fff"/>' + bar(180, 238, 200, "#c9c0ff", 14) + bar(210, 262, 140, "#d9d3ff", 12))


def cloud() -> str:
    return svg(f'<path d="M150 300 A80 80 0 0 1 160 142 A110 110 0 0 1 372 116 A100 100 0 0 1 430 300 Z" '
               f'fill="#e8f0ff" stroke="{BLUE}" stroke-width="6" stroke-linejoin="round"/>'
               f'<circle cx="240" cy="210" r="14" fill="{BLUE}"/><circle cx="320" cy="210" r="14" fill="{BLUE}"/>'
               f'<path d="M236 252 Q280 284 324 252" fill="none" stroke="{BLUE}" stroke-width="8" '
               f'stroke-linecap="round"/>' + bar(160, 330, 240, "#c3d6ff", 10))


def inbox() -> str:
    envelopes = [(70, 54, -8, PINK), (240, 40, 7, AMBER)]
    body = []
    for x, y, tilt, color in envelopes:
        body.append(f'<g transform="rotate({tilt} {x + 120} {y + 80})">' + paper(x, y, 250, 160, fill="#fff", stroke=color) +
                    f'<path d="M{x + 6} {y + 10} L{x + 125} {y + 100} L{x + 244} {y + 10}" fill="none" '
                    f'stroke="{color}" stroke-width="5"/></g>')
    body.append(f'<path d="M30 230 H150 L170 270 H390 L410 230 H530 V360 Q530 380 510 380 H50 Q30 380 30 360 Z" '
                f'fill="#fff" stroke="{VIOLET}" stroke-width="5" stroke-linejoin="round"/>' + bar(190, 310, 180, MIST, 14))
    return svg("".join(body))


def calendar() -> str:
    body = [paper(60, 50, 440, 320, fill="#fff"), f'<rect x="62" y="52" width="436" height="72" rx="16" fill="{PINK}"/>',
            text(280, 100, "Follow up", 34, "#fff", 800, "middle"),
            f'<rect x="130" y="30" width="16" height="44" rx="8" fill="{INK}"/><rect x="414" y="30" width="16" '
            f'height="44" rx="8" fill="{INK}"/>']
    for r in range(3):
        for c in range(5):
            x, y = 88 + c * 80, 144 + r * 68
            body.append(f'<rect x="{x}" y="{y}" width="64" height="52" rx="10" fill="{PAPER}"/>')
    for r, c, color in ((0, 1, VIOLET), (1, 3, GREEN), (2, 0, AMBER)):
        body.append(f'<rect x="{88 + c * 80}" y="{144 + r * 68}" width="64" height="52" rx="10" fill="{color}"/>')
    return svg("".join(body))


def papers() -> str:
    body = [paper(130, 40, 300, 330, fill="#fff", stroke=MIST), paper(100, 56, 300, 330, fill="#fff", stroke=BLUE),
            paper(70, 72, 300, 310, fill="#fff"), text(100, 128, "Resume", 32), bar(100, 152, 220), bar(100, 182, 180),
            bar(100, 212, 240), bar(100, 242, 160),
            f'<circle cx="380" cy="320" r="58" fill="{GREEN}"/><path d="M350 322 L372 346 L412 296" fill="none" '
            f'stroke="#fff" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/>']
    return svg("".join(body))


def desk() -> str:
    body = [f'<rect x="20" y="330" width="520" height="40" rx="16" fill="{VIOLET}"/>',
            '<g transform="rotate(-4 210 250)">' + paper(70, 150, 280, 190, fill="#fff") +
            f'<line x1="210" y1="152" x2="210" y2="338" stroke="{VIOLET}" stroke-width="4"/>' +
            bar(92, 188, 100) + bar(92, 218, 80) + bar(92, 248, 100) + bar(230, 188, 100) + bar(230, 218, 90) +
            f'<path d="M266 150 V210 L284 196 L302 210 V150" fill="{PINK}"/></g>',
            f'<path d="M440 330 L440 220 L380 120" fill="none" stroke="{INK}" stroke-width="10" stroke-linecap="round" '
            f'stroke-linejoin="round"/><path d="M340 100 L410 70 L440 130 Z" fill="{AMBER}" stroke="{INK}" '
            f'stroke-width="6" stroke-linejoin="round"/><circle cx="394" cy="144" r="26" fill="rgba(255,205,90,.4)"/>']
    return svg("".join(body))


def stories() -> str:
    body = [f'<path d="M40 40 H400 Q430 40 430 70 V200 Q430 230 400 230 H210 L130 290 V230 H70 Q40 230 40 200 Z" '
            f'fill="#fff" stroke="{VIOLET}" stroke-width="5" stroke-linejoin="round"/>', bar(80, 84, 300, MIST, 16),
            bar(80, 124, 240, MIST, 16), bar(80, 164, 180, MIST, 16),
            f'<path d="M520 190 H190 Q160 190 160 220 V330 Q160 360 190 360 H400 L470 400 V360 H520 Q550 360 550 '
            f'330 V220 Q550 190 520 190 Z" fill="{PINK}" opacity=".9" transform="translate(-20 -20)"/>',
            bar(190, 240, 300, "#ffd0e0", 16), bar(190, 280, 240, "#ffd0e0", 16)]
    return svg("".join(body))


def balance() -> str:
    body = [f'<rect x="262" y="90" width="36" height="270" rx="12" fill="{INK}"/>',
            f'<rect x="170" y="350" width="220" height="24" rx="12" fill="{INK}"/>',
            f'<g transform="rotate(-5 280 100)"><rect x="60" y="88" width="440" height="20" rx="10" fill="{VIOLET}"/>',
            f'<line x1="90" y1="108" x2="90" y2="190" stroke="{INK}" stroke-width="5"/>',
            f'<line x1="470" y1="108" x2="470" y2="190" stroke="{INK}" stroke-width="5"/>',
            paper(20, 190, 140, 120, fill="#fff", stroke=GREEN) + text(90, 238, "Initech", 24, INK, 800, "middle") +
            bar(46, 258, 88, GREEN, 14) + bar(46, 282, 60, MIST, 12),
            paper(400, 190, 140, 120, fill="#fff", stroke=AMBER) + text(470, 238, "Globex", 24, INK, 800, "middle") +
            bar(426, 258, 88, AMBER, 14) + bar(426, 282, 60, MIST, 12), "</g>",
            f'<circle cx="280" cy="86" r="22" fill="{PINK}"/>']
    return svg("".join(body))


def people() -> str:
    spots = [(280, 110, VIOLET, 54), (110, 270, PINK, 46), (450, 270, GREEN, 46)]
    body = [f'<line x1="280" y1="110" x2="110" y2="270" stroke="{MIST}" stroke-width="8" stroke-dasharray="4 14" '
            f'stroke-linecap="round"/><line x1="280" y1="110" x2="450" y2="270" stroke="{MIST}" stroke-width="8" '
            f'stroke-dasharray="4 14" stroke-linecap="round"/>']
    for x, y, color, r in spots:
        body.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/><circle cx="{x}" cy="{y - r * .2:.0f}" '
                    f'r="{r * .32:.0f}" fill="#fff"/><path d="M{x - r * .55:.0f} {y + r * .62:.0f} Q{x} '
                    f'{y - r * .1:.0f} {x + r * .55:.0f} {y + r * .62:.0f} Z" fill="#fff"/>')
    return svg("".join(body))


def resume() -> str:
    return svg(paper(120, 20, 320, 360, fill="#fff") + f'<circle cx="190" cy="92" r="34" fill="{VIOLET}"/>' +
               bar(240, 72, 150, INK, 16) + bar(240, 102, 100) + "".join(bar(150, 160 + i * 38, 260 - (i % 2) * 70)
                                                                         for i in range(6)))


def titles() -> str:
    tags = [("Software Engineer", VIOLET, 40, 40), ("Data Engineer", PINK, 120, 150), ("Platform Lead", GREEN, 70, 260)]
    return svg("".join(f'<rect x="{x}" y="{y}" width="400" height="84" rx="42" fill="{c}"/>' +
                       text(x + 200, y + 55, name, 32, "#fff", 800, "middle") for name, c, x, y in tags))


PICTURES = {fn.__name__: fn for fn in (spreadsheet, boards, form, tabs, laptop, cloud, inbox, calendar, papers, desk,
                                       stories, balance, people, resume, titles)}


def art(key: str, shots: list[str] | None = None) -> str:
    """The SVG of picture `key` (a name in PICTURES); `shots` go into the one that shows real pages, "form"."""
    return form(shots) if key == "form" else PICTURES[key]()


# -- "a lot of moving parts": four meshing gears, each carrying one part of a job hunt ---------------------------------

MODULE = 14  # pitch radius = MODULE * teeth / 2, the same for all, so any two mesh
GEARS = ((18, VIOLET), (14, PINK), (16, BLUE), (13, AMBER))  # teeth, colour
TURNS = (-25, 35, -32)  # the direction (degrees) from each gear to the next
SECONDS_PER_TOOTH = 0.45


def gear_path(cx: float, cy: float, teeth: int, phase: float) -> str:
    """A gear's outline: `teeth` teeth, the first centred at `phase` degrees."""
    pitch = MODULE * teeth / 2
    outer, inner, step = pitch + MODULE * 0.85, pitch - MODULE * 1.05, 360 / teeth
    points = []
    for k in range(teeth):
        at = phase + k * step
        for off, r in ((-0.34, inner), (-0.17, outer), (0.17, outer), (0.34, inner)):
            a = math.radians(at + off * step)
            points.append(f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}")
    return "M" + " L".join(points) + " Z"


def gear_train() -> list[tuple[float, float, int, float, str]]:
    """(cx, cy, teeth, phase, colour) of each gear: each touches the one before, its teeth in that one's gaps."""
    teeth, colour = GEARS[0]
    train = [(210.0, 260.0, teeth, 0.0, colour)]
    for (teeth, colour), way in zip(GEARS[1:], TURNS, strict=True):
        cx, cy, before, phase, _ = train[-1]
        far = MODULE * (before + teeth) / 2
        met = ((way - phase) / (360 / before)) % 1  # where the gear before has its teeth, seen along the contact line
        train.append((cx + far * math.cos(math.radians(way)), cy + far * math.sin(math.radians(way)), teeth,
                      way + 180 + (met - 0.5) * 360 / teeth, colour))
    return train


def _hub(kind: int) -> str:
    """The little picture on a gear's hub: a job board, a spreadsheet, a form, a calendar."""
    if kind == 0:
        return paper(-34, -28, 68, 56, r=8) + bar(-24, -16, 40, VIOLET, 9) + bar(-24, -2, 48, h=7) + \
            bar(-24, 12, 26, GREEN, 10)
    if kind == 1:
        return paper(-34, -28, 68, 56, r=6) + "".join(
            f'<path d="M-34 {y} H34" stroke="{VIOLET}" stroke-width="3"/>' for y in (-9, 9)) + \
            f'<path d="M-10 -28 V28 M14 -28 V28" stroke="{VIOLET}" stroke-width="3"/>'
    if kind == 2:
        return paper(-28, -34, 56, 68, r=8) + "".join(paper(-18, y, 36, 11, r=3) for y in (-22, -4, 14))
    return paper(-32, -28, 64, 58, r=8) + f'<rect x="-32" y="-28" width="64" height="17" rx="7" fill="{PINK}"/>' + \
        "".join(f'<circle cx="{x}" cy="{y}" r="5" fill="{VIOLET}"/>' for x in (-16, 0, 16) for y in (2, 17))


def gears() -> str:
    """Four meshing gears turning, each with one part of the hunt on its hub."""
    wheels = []
    for n, (cx, cy, teeth, phase, colour) in enumerate(gear_train()):
        way = "normal" if n % 2 == 0 else "reverse"
        wheels.append(
            f'<g style="transform-origin: {cx:.1f}px {cy:.1f}px; animation: spin {teeth * SECONDS_PER_TOOTH:.2f}s '
            f'linear infinite {way}"><path d="{gear_path(cx, cy, teeth, phase)}" fill="{colour}" stroke="#fff" '
            f'stroke-opacity=".35" stroke-width="3"/></g>'
            f'<g transform="translate({cx:.1f} {cy:.1f})"><circle r="{MODULE * teeth / 2 - 38:.0f}" fill="{INK}" '
            f'fill-opacity=".85"/>{_hub(n)}</g>')
    return ('<svg class="gears" viewBox="0 0 920 460" xmlns="http://www.w3.org/2000/svg" role="img">'
            f'<style>@keyframes spin {{ to {{ transform: rotate(360deg); }} }}</style>{"".join(wheels)}</svg>')
