# ruff: noqa: E501
"""The two ways to install, as the videos word them: the getting-started video's install card (INSTALL) and the lines
on the tour's closing card (WAYS, NO_AI). No command is on screen; developers have the install guide."""

from __future__ import annotations

# (the way's name, what to do)
WAYS = (("With Claude Desktop", "download jobwatch.mcpb, press Install, say “open jobwatch”."),
        ("Without Claude, in a terminal", "install uv, then jobwatch."))
NO_AI = "No AI needed to find, rank and track jobs."  # README: fit scores and AI writing are optional

# (the step, what with, when it pops in: in step with the narration)
STEPS = (("Download", "jobwatch.mcpb", 3.6), ("Press Install", "in Claude Desktop", 6.2), ("Say", "“open jobwatch”", 11.0))

INSTALL = """<!doctype html><meta charset="utf-8"><style>
* { margin: 0; box-sizing: border-box } body { width: 1920px; height: 1080px; overflow: hidden; position: relative;
  font-family: -apple-system, sans-serif; color: #f4f3ff;
  background: radial-gradient(1500px 900px at 85% -10%, #4b2bb8 0%, transparent 60%), #0e0d1f }
.steps { position: absolute; left: 90px; right: 90px; top: 170px; display: flex; gap: 40px }
.lead, .way, .noai { position: absolute; left: 90px; right: 90px; text-align: center }
.lead { top: 40px; font-size: 56px; font-weight: 750; line-height: 1.3 }
.lead span { display: block; font-size: 36px; font-weight: 600; color: #7ee2a8 }
.step { flex: 1; text-align: center; padding: 44px 20px; border-radius: 34px; background: rgba(255,255,255,.09);
  border: 2px solid rgba(255,255,255,.16); opacity: 0; animation: pop .6s cubic-bezier(.2,1.4,.4,1) forwards }
.step b { display: grid; place-items: center; width: 96px; height: 96px; margin: 0 auto 28px; border-radius: 50%;
  font-size: 52px; background: linear-gradient(135deg, #7c5cff, #c55cff) }
.step span { display: block; white-space: nowrap; font-size: 56px; font-weight: 750; line-height: 1.3 }
.step span + span { font-size: 44px; font-weight: 600; color: #cfcbe8 }
.browser { position: absolute; left: 460px; top: 540px; width: 1000px; height: 320px; border-radius: 22px;
  background: #fff; box-shadow: 0 30px 70px rgba(0,0,0,.45); overflow: hidden; color: #2a2150; opacity: 0;
  animation: pop .7s 13s cubic-bezier(.2,1,.3,1) forwards }
.top { background: #e9e6fb; padding: 18px 24px; font-size: 28px; color: #5b5380 }
.top span { background: #fff; border-radius: 22px; padding: 8px 22px; display: inline-block }
h2 { font-size: 70px; margin-top: 72px; text-align: center; letter-spacing: -.02em }
p { font-size: 36px; margin-top: 22px; text-align: center; color: #6a6296 }
.way { bottom: 130px; font-size: 40px; color: #7ee2a8; opacity: 0; animation: pop .6s 15.5s forwards }
.noai { bottom: 44px; font-size: 40px; font-weight: 750; color: #f4f3ff; opacity: 0; animation: pop .6s 20.5s forwards }
@keyframes pop { from { opacity: 0; transform: translateY(50px) scale(.9) } to { opacity: 1; transform: none } }
</style><div class="lead">Two ways to install<span>Option A: with Claude Desktop</span></div><div class="steps">""" + "".join(
    f'<div class="step" style="animation-delay:{at}s"><b>{n}</b><span>{what}</span><span>{with_}</span></div>'
    for n, (what, with_, at) in enumerate(STEPS, 1)) + f"""</div>
<div class="browser"><div class="top"><span>jobwatch.localhost:8765</span></div><h2>Welcome to jobwatch</h2>
<p>It opens in your browser.</p></div>
<p class="way">Option B: without Claude, in a terminal: {WAYS[1][1].rstrip(".")}.</p>
<p class="noai">{NO_AI}</p>"""
