"""The tour's Ask Pip scene: the chat opened from the Interviews tab, one suggested question, the answer streaming in.

It has to read with the sound off, so the page behind is covered by a headline (plainly not part of the app) and the
chat is drawn large beside it. The answer is canned (nothing calls a model) and says only what the chat reads: the
demo's applications and their next steps (jobwatch/demo/seed.py), dated from today as the seed dates them.
"""

from __future__ import annotations

from datetime import date, timedelta

from common import Scene, cue_times
from screenshots import canned_chat  # common puts scripts/ on the path

SAY = ("Got a question? Ask Pip, on any tab. It answers from your own jobs and applications. "
       "Ask what's coming up, and there are your interviews, and the offer to decide on.")
QUESTION = "What interviews and next steps do I have coming up?"  # one of the Interviews tab's suggestions

# The chat at 1.35 times its size, filling the right half of the window: its text has to be read in a video.
BIG_CHAT = """.cd-pop { zoom: 1.35; width: 470px !important; height: 494px !important; left: auto !important;
  top: auto !important; right: 22px !important; bottom: 18px !important }
.cd-pop .cd-msg.cd-bot { font-size: 15.5px }"""

# Under the chat (z-index 9) and over the page: violet, never black, so it can't be taken for the app's own page.
HEADLINE = """() => {
  const cover = document.createElement('div');
  cover.id = 'pip-headline';
  cover.innerHTML = `<style>
    #pip-headline { position: fixed; inset: 0; z-index: 8; opacity: 0; transition: opacity .45s ease; color: #fff;
      background: radial-gradient(700px 500px at 10% 0%, rgba(236,72,153,.55), transparent 70%),
        linear-gradient(135deg, rgba(67,56,202,.96), rgba(124,58,237,.95)) }
    #pip-headline div { position: absolute; left: 56px; top: 50%; transform: translateY(-50%) }
    #pip-headline b { display: block; font: 800 92px/1 -apple-system, system-ui, sans-serif; letter-spacing: -.03em }
    #pip-headline span { display: block; margin-top: 22px; font: 600 38px/1.35 -apple-system, system-ui, sans-serif;
      white-space: nowrap }
    #pip-headline em { font-style: normal; color: #fde68a; font-weight: 800 }
    #pip-headline .art { position: static; transform: none; margin-bottom: 18px; width: 170px; height: 150px }
  </style><div><div class="art"></div><b>Ask Pip</b>
    <span>Answers from <em>your own</em><br><em>jobs and applications</em></span></div>`;
  cover.querySelector('.art').append(mascot('waving', 170));
  document.body.append(cover);
  requestAnimationFrame(() => requestAnimationFrame(() => { cover.style.opacity = 1; }));
}"""


def reply(today: date | None = None) -> str:
    """The canned answer, its dates the seeded next steps': the Umbrella call in 2 days, the Initech panel in 3."""
    today = today or date.today()
    call, panel = ((today + timedelta(days=n)) for n in (2, 3))

    def day(d: date) -> str:
        return f"{d:%a} {d.month}/{d.day}"

    def when(d: date, hour: str) -> str:  # one word to the stream (no plain space), so its ** never show
        return f"**{day(d)}, {hour}**".replace(" ", "\u00a0")

    return ("Two interviews are coming up:\n\n"
            f"- {when(call, '2:15 PM')}: recruiter call with Umbrella.\n"
            f"- {when(panel, '10 AM')}: Initech panel with Dana Lee and Sam Ortiz.\n\n"
            "Also next: decide on the **Vandelay** offer.")


def ask_pip(rec, demo):
    from stories import ring  # here, not at the top: stories imports this module

    canned_chat(reply(), wait=0.5, every=0.11)
    at = dict(zip(("It answers", "Ask what's"), cue_times(SAY, ("It answers", "Ask what's")), strict=True))
    rec.page.add_style_tag(content=BIG_CHAT)
    rec.hold(0.3)
    fab = ring(rec, ".cd-fab", hold=0.9)
    rec.page.evaluate(HEADLINE)
    rec.click(fab, after=0.6)
    rec.page.locator(".cd-pop .cd-suggest").wait_for(timeout=15000)
    rec.hold_until(at["Ask what's"] - 1.2)
    question = rec.page.locator(".cd-pop").get_by_role("button", name=QUESTION, exact=True)
    ring(rec, question, hold=0.8)
    rec.click(question, after=0.3)
    rec.page.locator(".cd-pop").get_by_text("Vandelay").first.wait_for(timeout=20000)  # the last line has arrived
    rec.page.mouse.move(1270, 40)
    rec.hold(5.0)  # time to read it with the sound off


def scene() -> Scene:
    return Scene(SAY, ask_pip, start="interviews", name="ask-pip", demo="more")
