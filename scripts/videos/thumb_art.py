# ruff: noqa: E501
"""One big picture per video for its title card, so each video's thumbnail (GitHub shows a video's first frame) says
what is inside it, not only the words. Original SVG drawn on made-up data in jobwatch's violet look, built from
pictures.py's helpers (viewBox 560 x 420).

    THUMBS["jobwatch-04-applying"]()    # the SVG markup

`THUMBS` is the one place that says which picture a video wears; a new video must be added here (tests check it).
"""

from __future__ import annotations

from pictures import AMBER, BLUE, GREEN, INK, MIST, PAPER, PINK, VIOLET, bar, paper, svg, text


def _check(cx: float, cy: float, r: float, color: str = GREEN) -> str:
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"/><path d="M{cx - r * .45:.0f} {cy + r * .02:.0f} '
            f'L{cx - r * .1:.0f} {cy + r * .38:.0f} L{cx + r * .5:.0f} {cy - r * .36:.0f}" fill="none" stroke="#fff" '
            f'stroke-width="{r * .24:.0f}" stroke-linecap="round" stroke-linejoin="round"/>')


def tour() -> str:
    """New roles, ranked: three job cards with a rank badge and a NEW tag."""
    body = []
    for i, (name, color, tag) in enumerate((("Initech", VIOLET, "NEW"), ("Globex", BLUE, "NEW"), ("Umbrella", PINK, ""))):
        y = 30 + i * 112
        body += [paper(50 + i * 14, y, 440, 96, fill="#fff", stroke=color),
                 f'<circle cx="{104 + i * 14}" cy="{y + 48}" r="30" fill="{color}"/>',
                 text(104 + i * 14, y + 60, str(i + 1), 34, "#fff", 800, "middle"), text(160 + i * 14, y + 46, name, 30),
                 bar(160 + i * 14, y + 62, 170, MIST, 12)]
        if tag:
            body.append(f'<rect x="{384 + i * 14}" y="{y + 28}" width="84" height="38" rx="19" fill="{AMBER}"/>'
                        + text(426 + i * 14, y + 55, tag, 22, INK, 800, "middle"))
    return svg("".join(body))


def getting_started() -> str:
    """Install and set up: a checklist of four steps, three done, with a download arrow."""
    body = [paper(40, 30, 380, 330, fill="#fff")]
    for i in range(4):
        y = 76 + i * 72
        body += [_check(92, y, 24) if i < 3 else f'<circle cx="92" cy="{y}" r="22" fill="#fff" stroke="{VIOLET}" '
                 'stroke-width="5" stroke-dasharray="8 8"/>', bar(140, y - 12, 230 - (i % 2) * 60, MIST, 20)]
    body.append(f'<circle cx="430" cy="270" r="96" fill="{VIOLET}" stroke="#fff" stroke-width="8"/>'
                '<path d="M430 220 V296 M396 266 L430 300 L464 266" fill="none" stroke="#fff" stroke-width="20" '
                'stroke-linecap="round" stroke-linejoin="round"/>'
                '<path d="M392 328 H468" stroke="#fff" stroke-width="16" stroke-linecap="round"/>')
    return svg("".join(body))


def daily_routine() -> str:
    """30 minutes a day: a clock with a 30-minute wedge and a rising sun."""
    rays = "".join(f'<line x1="{430 + 54 * c:.0f}" y1="{110 + 54 * s:.0f}" x2="{430 + 84 * c:.0f}" y2="{110 + 84 * s:.0f}" '
                   f'stroke="{AMBER}" stroke-width="10" stroke-linecap="round"/>'
                   for c, s in ((1, 0), (.7, -.7), (0, -1), (-.7, -.7), (-1, 0), (.7, .7), (-.7, .7), (0, 1)))
    return svg(f'{rays}<circle cx="430" cy="110" r="40" fill="{AMBER}"/>'
               f'<circle cx="230" cy="220" r="170" fill="#fff" stroke="{VIOLET}" stroke-width="10"/>'
               f'<path d="M230 220 V70 A150 150 0 0 1 360 295 Z" fill="{PINK}" opacity=".85"/>'
               + "".join(f'<line x1="{230 + 150 * c:.0f}" y1="{220 + 150 * s:.0f}" x2="{230 + 134 * c:.0f}" y2="{220 + 134 * s:.0f}" '
                         f'stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
                         for c, s in ((0, -1), (1, 0), (0, 1), (-1, 0)))
               + f'<line x1="230" y1="220" x2="230" y2="96" stroke="{INK}" stroke-width="12" stroke-linecap="round"/>'
               f'<line x1="230" y1="220" x2="330" y2="276" stroke="{INK}" stroke-width="12" stroke-linecap="round"/>'
               f'<circle cx="230" cy="220" r="14" fill="{INK}"/>'
               f'<rect x="372" y="262" width="168" height="86" rx="24" fill="{VIOLET}" stroke="#fff" stroke-width="6"/>'
               + text(456, 322, "30 min", 40, "#fff", 800, "middle"))


def ai_runs() -> str:
    """Where the AI runs: a laptop with a lock stays home, one small page travels to a cloud."""
    return svg(f'<rect x="20" y="130" width="250" height="170" rx="16" fill="{INK}" stroke="{VIOLET}" stroke-width="6"/>'
               f'<rect x="34" y="144" width="222" height="142" rx="8" fill="#ede9ff"/>'
               f'<path d="M4 308 H286 L266 336 H24 Z" fill="{MIST}" stroke="{VIOLET}" stroke-width="5"/>'
               f'<rect x="108" y="190" width="74" height="62" rx="12" fill="{VIOLET}"/>'
               f'<path d="M122 192 V176 A23 23 0 0 1 168 176 V192" fill="none" stroke="{VIOLET}" stroke-width="11"/>'
               f'<circle cx="145" cy="216" r="9" fill="#fff"/><rect x="141" y="219" width="8" height="18" rx="4" fill="#fff"/>'
               + _check(250, 140, 26)
               + f'<path d="M296 210 H330" stroke="{PINK}" stroke-width="12" stroke-dasharray="4 22" stroke-linecap="round"/>'
               f'<path d="M318 186 L346 210 L318 234" fill="none" stroke="{PINK}" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>'
               + paper(290, 120, 54, 66, fill="#fff", stroke=PINK, r=8)
               + f'<g transform="translate(62 42) scale(.82)"><path d="M380 280 A50 50 0 0 1 392 182 A66 66 0 0 1 516 168 A60 60 0 0 1 540 280 Z" fill="#e8f0ff" '
               f'stroke="{BLUE}" stroke-width="6" stroke-linejoin="round"/>'
               + text(460, 250, "AI", 56, BLUE, 800, "middle") + "</g>")


def applying() -> str:
    """Applying: a filled form with a check, and a paper plane flying out."""
    body = [paper(40, 70, 330, 300, fill="#fff"), bar(72, 104, 120, INK, 16)]
    for i in range(3):
        y = 150 + i * 62
        body += [f'<rect x="72" y="{y}" width="266" height="40" rx="10" fill="{PAPER}" stroke="{MIST}" stroke-width="3"/>',
                 bar(86, y + 14, 120 - i * 14, VIOLET, 12)]
    body += [_check(330, 340, 40),
             f'<path d="M520 40 L330 120 L396 150 L420 220 L452 168 L520 40 Z" fill="{PINK}" stroke="#fff" stroke-width="6" '
             f'stroke-linejoin="round"/><path d="M396 150 L520 40 L420 220" fill="none" stroke="#fff" stroke-width="5" '
             f'stroke-linejoin="round"/><path d="M300 60 Q250 10 200 40" fill="none" stroke="{MIST}" stroke-width="8" '
             f'stroke-dasharray="4 16" stroke-linecap="round"/>']
    return svg("".join(body))


def tracking() -> str:
    """Tracking: a pipeline of stage dots, the last one with a bell."""
    stages = ((70, VIOLET, "Applied"), (210, BLUE, "Screen"), (350, AMBER, "Interview"))
    body = [f'<path d="M70 230 H460" stroke="{MIST}" stroke-width="14" stroke-linecap="round"/>'
            f'<path d="M70 230 H350" stroke="{VIOLET}" stroke-width="14" stroke-linecap="round"/>']
    for x, color, name in stages:
        body += [f'<circle cx="{x}" cy="230" r="44" fill="{color}" stroke="#fff" stroke-width="8"/>',
                 text(x, 316, name, 26, "#fff", 700, "middle")]
    body += [_check(70, 230, 26), '<circle cx="350" cy="230" r="16" fill="#fff"/>',
             f'<g transform="translate(22 34)"><path d="M460 90 A44 44 0 0 1 504 134 V164 L524 196 H396 L416 164 V134 A44 44 0 0 1 460 90 Z" '
             f'fill="{PINK}" stroke="#fff" stroke-width="6" stroke-linejoin="round"/><circle cx="460" cy="214" r="16" '
             f'fill="{PINK}" stroke="#fff" stroke-width="5"/></g>']
    return svg("".join(body))


def interview_prep() -> str:
    """Interview prep: a question bubble answered by a bubble with a check, and a microphone."""
    return svg(f'<path d="M40 30 H330 Q360 30 360 60 V160 Q360 190 330 190 H160 L96 240 V190 H70 Q40 190 40 160 Z" fill="#fff" '
               f'stroke="{VIOLET}" stroke-width="6" stroke-linejoin="round"/>' + text(200, 138, "?", 110, VIOLET, 800, "middle")
               + f'<path d="M520 150 H260 Q230 150 230 180 V290 Q230 320 260 320 H470 L520 366 V320 H540 Q560 320 560 290 Z" '
               f'fill="{PINK}" transform="translate(-30 0)"/>' + bar(260, 206, 220, "#ffd0e0", 16) + bar(260, 242, 170, "#ffd0e0", 16)
               + _check(486, 296, 30, GREEN)
               + f'<rect x="60" y="270" width="52" height="86" rx="26" fill="{INK}" stroke="{VIOLET}" stroke-width="5"/>'
               f'<path d="M42 320 Q42 376 86 376 Q130 376 130 320" fill="none" stroke="{INK}" stroke-width="8" stroke-linecap="round"/>')


def comps_contacts() -> str:
    """Comps and contacts: bars comparing offers with a coin on top, and a person to ask."""
    body = [f'<path d="M30 360 H350" stroke="{INK}" stroke-width="8" stroke-linecap="round"/>']
    for x, h, color in ((50, 150, BLUE), (150, 230, GREEN), (250, 190, AMBER)):
        body.append(f'<rect x="{x}" y="{360 - h}" width="80" height="{h}" rx="12" fill="{color}"/>'
                    f'<circle cx="{x + 40}" cy="{360 - h - 4}" r="30" fill="{AMBER}" stroke="#fff" stroke-width="5"/>'
                    + text(x + 40, 360 - h + 8, "$", 32, "#fff", 800, "middle"))
    body += [f'<path d="M370 250 L440 150" stroke="{MIST}" stroke-width="8" stroke-dasharray="4 14" stroke-linecap="round"/>',
             f'<circle cx="470" cy="110" r="60" fill="{VIOLET}"/><circle cx="470" cy="96" r="20" fill="#fff"/>'
             f'<path d="M434 142 Q470 80 506 142 Z" fill="#fff"/>',
             f'<circle cx="400" cy="290" r="44" fill="{PINK}"/><circle cx="400" cy="280" r="14" fill="#fff"/>'
             f'<path d="M374 312 Q400 262 426 312 Z" fill="#fff"/>']
    return svg("".join(body))


THUMBS = {
    "jobwatch-demo": tour,
    "jobwatch-01-getting-started": getting_started,
    "jobwatch-02-daily-routine": daily_routine,
    "jobwatch-03-where-the-ai-runs": ai_runs,
    "jobwatch-04-applying": applying,
    "jobwatch-05-tracking": tracking,
    "jobwatch-06-interview-prep": interview_prep,
    "jobwatch-07-comps-and-contacts": comps_contacts,
}


# The videos' own subtitles as they break on the cards with a play button (the web pages' posters and GitHub's first
# frames): at most five lines of about 17 letters, so they stay above GitHub's control bar, which covers the bottom
# third of a player, and left of the button.
LINES = {
    "jobwatch-demo": ("New roles at the", "companies you", "watch, ranked", "for you."),
    "jobwatch-01-getting-started": ("Getting started:", "from install to", "your first", "ranked jobs."),
    "jobwatch-02-daily-routine": ("Your daily", "routine:", "30 minutes", "a day."),
    "jobwatch-03-where-the-ai-runs": ("Where the", "AI runs,", "and what leaves", "your computer."),
    "jobwatch-04-applying": ("Applying:", "the queue,", "the extension,", "and jobs from", "elsewhere."),
    "jobwatch-05-tracking": ("Tracking", "applications:", "stages,", "follow-ups and", "what you sent."),
    "jobwatch-06-interview-prep": ("Interview prep:", "a sheet, your", "own stories,", "and practice."),
    "jobwatch-07-comps-and-contacts": ("Comps and", "contacts: compare", "options, and ask", "the right person."),
}


def art(name: str) -> str:
    """The SVG on `name`'s title card."""
    return THUMBS[name]()
