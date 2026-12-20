"""The picture on each Short's thumbnail: a drawing of the feature in jobwatch's own look (white cards, the green
"From you" and orange "Check" tags, the accent colours), with made-up data only (Initech, Globex, Acme, invented
people and round amounts). short_thumb.py calls `hero(thumb)`; the styles are short_thumb_heroes.css.
"""

from __future__ import annotations

import html

PIP_SIZE = 360


def tag(text: str, colour: str = "violet") -> str:
    return f'<em class="tag {colour}">{html.escape(text)}</em>'


def fill() -> str:
    rows = [("Full name", "Alex Rivera", tag("From you", "green")),
            ("Email", "alex@example.com", tag("From you", "green")),
            ("Why this role?", "Write a few lines...", tag("Check", "orange"))]
    fields = "".join(f'<div class="frow"><small>{a}</small><div class="field"><span>{b}</span>{c}</div></div>'
                     for a, b, c in rows)
    return (f'<div class="hero"><div class="sheet"><div class="bar"></div>{fields}</div>'
            f'<div class="go">Press Fill</div></div>')


def score() -> str:
    chips = "".join(f'<div class="chip {k}"><i>{m}</i>{html.escape(t)}</div>'
                    for k, m, t in (("yes", "\u2713", "Python"), ("yes", "\u2713", "APIs"), ("no", "!", "Kubernetes")))
    return (f'<div class="hero"><div class="sheet split"><div class="dial"><b>87</b><small>fit</small></div>'
            f'<div class="chips">{chips}</div></div></div>')


def resume() -> str:
    skills = '<mark>Python</mark> &middot; <mark>SQL</mark> &middot; <mark>Kubernetes</mark>'
    return (f'<div class="hero"><div class="sheet paper"><div class="name"></div><div class="ln w70"></div>'
            f'<div class="skills">{skills}</div><div class="ln"></div><div class="ln w90"></div>'
            f'<div class="ln w60"></div>'
            f'<div class="ln"></div></div><div class="seal"><b>92%</b><small>match</small></div>'
            f'<div class="stamp">Tailored</div></div>')


def prep() -> str:
    qs = ("Tell me about yourself", "A time you led a project", "Why this company?")
    rows = "".join(f'<div class="q"><i>{i}</i>{html.escape(q)}</div>' for i, q in enumerate(qs, 1))
    return (f'<div class="hero"><div class="sheet"><div class="head">Likely questions</div>{rows}'
            f'<div class="mock">\U0001F3A4 Mock interview</div></div></div>')


def queue() -> str:
    jobs = (("1", "Staff Engineer", "Initech", "Next"), ("2", "Platform Lead", "Globex", ""),
            ("3", "Data Engineer", "Acme", ""))
    rows = "".join(f'<div class="job{" first" if n == "1" else ""}"><i>{n}</i>'
                   f'<span><b>{t}</b><small>{c}</small></span>{tag(x, "green") if x else ""}</div>'
                   for n, t, c, x in jobs)
    steps = "".join(f"<span>{s}</span>" for s in ("Tailor", "Referral", "Apply"))
    return f'<div class="hero"><div class="stack">{rows}</div><div class="steps">{steps}</div></div>'


def applications() -> str:
    tiles = "".join(f'<div class="tile"><b>{n}</b><small>{t}</small></div>'
                    for n, t in (("12", "Applied"), ("5", "Waiting"), ("2", "Interview")))
    return (f'<div class="hero"><div class="sheet"><div class="tiles">{tiles}</div>'
            f'<div class="job"><span><b>Platform Engineer</b><small>Globex</small></span>'
            f'{tag("They owe a reply", "orange")}</div></div></div>')


def referrals() -> str:
    people = (("MO", "Know well", "green", " star"), ("PR", "A little", "orange", ""),
              ("JL", "A little", "orange", ""))
    cards = "".join(f'<div class="person{star}"><i>{a}</i>{tag(t, c)}</div>' for a, t, c, star in people)
    return (f'<div class="hero"><div class="sheet"><div class="head">At Initech</div>'
            f'<div class="people">{cards}</div><div class="ask">\u2B50 Ask first</div></div></div>')


def comps() -> str:
    cols = (("Offer A", "$170K", "a"), ("Offer B", "$195K", "b"))
    bars = "".join(f'<div class="col {k}"><b>{v}</b><div class="bar"></div><small>{n}</small></div>'
                   for n, v, k in cols)
    return (f'<div class="hero"><div class="sheet"><div class="bars">{bars}</div>'
            f'<div class="crown">\u2605 per year</div></div></div>')


def company() -> str:
    tiles = "".join(f'<div class="tile"><b>{n}</b><small>{t}</small></div>'
                    for n, t in (("8", "Open jobs"), ("3", "Contacts"), ("2", "Applied"), ("$", "Pay")))
    return (f'<div class="hero"><div class="sheet"><div class="search">\U0001F50D Acme</div>'
            f'<div class="grid">{tiles}</div></div></div>')


def chat(question: str) -> str:
    return (f'<div class="ask">{html.escape(question)}</div>'
            f'<div class="typing"><i></i><i></i><i></i></div>')


HEROES = {"fill": fill, "score": score, "resume": resume, "prep": prep, "queue": queue,
          "applications": applications, "referrals": referrals, "comps": comps, "company": company}


def hero(thumb) -> str:
    """The picture (HTML) for a Thumb: a drawing of the feature, or Ask Pip's chat."""
    if thumb.hero == "chat":
        return chat(thumb.question)
    return HEROES[thumb.hero]()
