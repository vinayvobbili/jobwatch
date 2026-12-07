"""The rehearse page's interviewers: five original, synthetic characters, one per mood, each in three small WebP
portraits (asking, listening, nodding), generated on this computer by a local image model. The prompts describe no
real person and no film or comic character.

    python scripts/interviewer_portraits.py                    # every persona: generate, then encode
    python scripts/interviewer_portraits.py --persona jovial   # one persona again (repeat --persona for more)
    python scripts/interviewer_portraits.py --encode           # only re-encode the last PNGs (size or quality)
    python scripts/interviewer_portraits.py --sheet sheet.png  # a contact sheet of every persona's asking portrait
    python scripts/interviewer_portraits.py --sheet all.png --all-states   # ... with all three states
    python scripts/interviewer_portraits.py --dry-run         # print the commands
    python scripts/interviewer_portraits.py --look "a friendly, composed ..." --seed 11 --portrait dana.webp
                                                              # one original portrait for a sheet's own interviewer

The last form draws one anonymous character from your own description (the `portrait` of a
<sheet>.interviewer.json, see docs/guide/interview-prep.md): the full-size PNG stays beside the WebP as <name>.png.

Each persona's WebPs go to jobwatch/static/interviewer/<persona>/<state>.webp; the page's names, intros and chip
lines for them live in jobwatch/rehearse.py (PERSONAS), keyed the same way.

Needs mflux (`uv tool install mflux`: Apple silicon, MLX), cwebp (`brew install webp`) and, for --sheet only,
ImageMagick (`brew install imagemagick`). The first run downloads the model, Z-Image Turbo quantized to 4 bits
(mflux-community/z-image-turbo-mflux-q4, about 6 GB, Apache 2.0). A persona's asking portrait is drawn from its
prompt; listening and nodding start from it (image to image), so the three are one face. A different seed draws a
different person; look at the PNGs in --raw before encoding. The whole set must stay under BUDGET bytes
(tests/test_rehearse.py checks it): the repo has a download-size limit.
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "jobwatch" / "static" / "interviewer"
RAW = ROOT / ".interviewer-raw"       # the full-size PNGs, a folder per persona; git-ignored
MODEL = "mflux-community/z-image-turbo-mflux-q4"
STEPS = 9
SIZE = (768, 960)                     # drawn at this size (width, height) ...
WEB = (400, 500)                      # ... and shown at about half of this, so it is sharp on a Retina screen
QUALITY = 76
BUDGET = 400_000                      # bytes for every persona together
STATES = ("asking", "listening", "nodding")

FRAME = ("Cinematic close-up portrait, framed from the upper chest up, the face large and filling the upper half of "
         "the frame, of an original fictional character: ")
FINISH = ("Painterly digital illustration with realistic detail, graphic-novel cover style, 85mm, shallow depth of "
          "field, centered, both eyes clearly visible, looking at the viewer. No text, no logos, no other people.")
# (Z-Image Turbo takes no negative prompt, so what to leave out is said in the prompt.)


@dataclass(frozen=True)
class Persona:
    key: str
    seed: int
    look: str                         # who they are and where they sit
    doing: dict                       # state -> what they are doing in it
    keep: tuple = (0.55, 0.5)         # how much of the asking portrait listening and nodding keep


PERSONAS = (
    Persona("stern", 4127,
            "a stern, charismatic woman in her early fifties, the director of a secret mission assembling a new "
            "team. Short dark hair with a silver streak, strong cheekbones, sharp intelligent dark eyes, warm brown "
            "skin, small silver earrings. She wears a high-collared charcoal long coat over a black turtleneck. Dim "
            "command center behind her, softly out of focus and empty of people, with teal and indigo screen glow "
            "and a warm rim light.",
            {"asking": "She is asking a pointed question: lips parted mid-sentence, one eyebrow slightly raised, "
                       "leaning a little toward the viewer.",
             "listening": "She is listening intently in silence: mouth closed, chin resting slightly lower, head "
                          "tilted a little, eyes fixed on the viewer, evaluating.",
             "nodding": "She gives a slight approving nod: chin lowered, eyes softened, a faint knowing smile at "
                        "the corners of her mouth."}),
    Persona("jovial", 5310,
            "a jovial, big-hearted man in his early sixties, an engineering manager who laughs easily. Round face, "
            "rosy cheeks, a full trimmed white beard, bald on top, round tortoiseshell glasses, laugh lines. He "
            "wears a mustard knit cardigan over a checked shirt, shoulders relaxed. Cozy sunlit office behind him, "
            "softly out of focus and empty of people, plants and warm wood shelves, golden afternoon light.",
            {"asking": "He is asking a question with a big warm open-mouthed smile, eyebrows up, eyes crinkled, "
                       "mid-laugh.",
             "listening": "He is listening with a relaxed, amused closed-mouth smile, head tilted, eyes twinkling.",
             "nodding": "He nods with a broad toothy grin, chin dipped, eyes crinkled almost shut with delight."}),
    Persona("warm", 6214,
            "a warm, kind woman in her mid thirties, a patient mentor who wants the candidate to do well. South "
            "Asian, long dark wavy hair tucked behind one ear, soft brown eyes, small gold hoop earrings. She wears "
            "a sage green blouse under a cream blazer. Bright airy meeting room behind her, softly out of focus and "
            "empty of people, with soft daylight from a window and a hint of greenery.",
            {"asking": "She is asking a question gently: a soft encouraging smile, lips slightly parted, eyebrows "
                       "raised kindly.",
             "listening": "She is listening patiently: a gentle closed-mouth smile, head slightly tilted, eyes "
                          "attentive and kind.",
             "nodding": "She nods encouragingly: chin lowered, a warm bright smile, eyes shining with approval."}),
    Persona("skeptical", 7051,
            "a skeptical but professional man in his mid forties, a principal engineer who makes you earn it. "
            "Light olive skin, short salt-and-pepper hair, a close-cropped graying beard, rectangular dark-framed "
            "glasses, arms folded across his chest. He wears a navy crew-neck sweater over a white collared shirt. "
            "Modern glass-walled office behind him, softly out of focus and empty of people, cool blue-gray light.",
            {"asking": "He is asking a probing question: one eyebrow raised high, lips slightly parted, head tilted "
                       "back a little, arms folded.",
             "listening": "He is listening with doubt: mouth pressed into a thin line, brows slightly knit, eyes "
                          "narrowed in thought, arms folded.",
             "nodding": "He gives a slow, grudging nod: brows still a little knit, a small reluctant half-smile of "
                        "approval, arms folded."}),
    Persona("calm", 8423,
            "a calm, composed young man in his late twenties, a panel interviewer with an even expression. Dark "
            "brown skin, short neat black hair with a clean side part, clean-shaven, thin silver-framed glasses. He "
            "wears a navy blazer over a light gray shirt, no tie. Quiet minimalist conference room behind him, "
            "softly out of focus and empty of people, neutral soft light and a pale wall.",
            {"asking": "He is asking a question in an even, neutral way: lips slightly parted, relaxed brows, "
                       "steady gaze.",
             "listening": "He is listening with a composed neutral expression: mouth closed, still and attentive.",
             "nodding": "He gives a small, measured nod: chin slightly lowered, the faintest polite smile."}),
)


def personas(keys: list[str] | None = None) -> list[Persona]:
    """The personas named (all of them when none are); an unknown name is an error."""
    if not keys:
        return list(PERSONAS)
    known = {p.key: p for p in PERSONAS}
    unknown = [k for k in keys if k not in known]
    if unknown:
        raise SystemExit(f"no such persona: {', '.join(unknown)} (there are {', '.join(known)})")
    return [known[k] for k in keys]


def generate_commands(persona: Persona, raw: Path = RAW, model: str = MODEL) -> list[list[str]]:
    """One mflux command per state, asking first: the others start from its PNG."""
    folder = raw / persona.key
    keeps = dict(zip(STATES[1:], persona.keep, strict=True))
    out = []
    for state in STATES:
        cmd = ["mflux-generate-z-image-turbo", "--model", model, "--base-model", "z-image-turbo",
               "--prompt", f"{FRAME}{persona.look} {FINISH} {persona.doing[state]}", "--seed", str(persona.seed),
               "--steps", str(STEPS), "--width", str(SIZE[0]), "--height", str(SIZE[1]),
               "--mlx-cache-limit-gb", "4", "--no-exif", "--output", str(folder / f"{state}.png")]
        if state in keeps:
            cmd += ["--image", str(folder / "asking.png"), str(keeps[state])]
        out.append(cmd)
    return out


def portrait_commands(look: str, seed: int, out: Path, model: str = MODEL, quality: int = QUALITY) -> list[list[str]]:
    """mflux, then cwebp: one portrait of an original character from a description, to out (a .webp), with the
    full-size PNG beside it."""
    png = out.with_suffix(".png")
    draw = ["mflux-generate-z-image-turbo", "--model", model, "--base-model", "z-image-turbo",
            "--prompt", f"{FRAME}{look} {FINISH}", "--seed", str(seed), "--steps", str(STEPS),
            "--width", str(SIZE[0]), "--height", str(SIZE[1]), "--mlx-cache-limit-gb", "4", "--no-exif",
            "--output", str(png)]
    shrink = ["cwebp", "-quiet", "-q", str(quality), "-m", "6", "-sharp_yuv", "-metadata", "none",
              "-resize", str(WEB[0]), str(WEB[1]), str(png), "-o", str(out)]
    return [draw, shrink]


def encode_commands(persona: Persona, raw: Path = RAW, out: Path = OUT, quality: int = QUALITY) -> list[list[str]]:
    """One cwebp command per state: scaled to WEB, metadata dropped."""
    return [["cwebp", "-quiet", "-q", str(quality), "-m", "6", "-sharp_yuv", "-metadata", "none",
             "-resize", str(WEB[0]), str(WEB[1]), str(raw / persona.key / f"{state}.png"),
             "-o", str(out / persona.key / f"{state}.webp")] for state in STATES]


FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"   # ImageMagick has no default font for the labels on macOS


def sheet_command(sheet: Path, out: Path = OUT, states: tuple = ("asking",)) -> list[str]:
    """ImageMagick: a row per state with every persona's portrait side by side, each labelled persona / state."""
    cmd = ["magick", "montage"]
    for state in states:
        for p in PERSONAS:
            cmd += ["-label", f"{p.key} / {state}", str(out / p.key / f"{state}.webp")]
    return [*cmd, "-font", FONT, "-tile", f"{len(PERSONAS)}x{len(states)}", "-geometry", "+12+12",
            "-pointsize", "20", "-background", "#f5f4fb", str(sheet)]


def total_bytes(out: Path = OUT) -> int:
    return sum(f.stat().st_size for f in out.glob("*/*.webp"))


def main(argv: list[str] | None = None, run=subprocess.run) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--persona", action="append", help="only this persona (repeatable); default every one")
    ap.add_argument("--raw", type=Path, default=RAW, help="where the full-size PNGs go")
    ap.add_argument("--out", type=Path, default=OUT, help="where the WebP portraits go")
    ap.add_argument("--quality", type=int, default=QUALITY)
    ap.add_argument("--encode", action="store_true", help="only encode the PNGs already in --raw")
    ap.add_argument("--sheet", type=Path, help="only write a contact sheet of the asking portraits to this file")
    ap.add_argument("--all-states", action="store_true", help="with --sheet: a row per state, not asking alone")
    ap.add_argument("--dry-run", action="store_true", help="print the commands, run nothing")
    ap.add_argument("--look", help="with --portrait: who to draw, and the expression, in your own words")
    ap.add_argument("--seed", type=int, default=1, help="with --portrait: a different seed draws a different person")
    ap.add_argument("--portrait", type=Path, help="draw one original character from --look into this .webp file")
    args = ap.parse_args(argv)
    if args.portrait:
        if not args.look or args.portrait.suffix != ".webp":
            ap.error("--portrait needs a .webp file name and --look")
        cmds = portrait_commands(args.look, args.seed, args.portrait.resolve(), quality=args.quality)
        if args.dry_run:
            print("\n".join(shlex.join(c) for c in cmds))
            return 0
        args.portrait.parent.mkdir(parents=True, exist_ok=True)
        for cmd in cmds:
            print("+", shlex.join(cmd[:2]), "...", cmd[-1], flush=True)
            run(cmd, check=True)
        return 0
    if args.sheet:
        cmds = [sheet_command(args.sheet, args.out, STATES if args.all_states else ("asking",))]
    else:
        cmds = []
        for p in personas(args.persona):
            cmds += ([] if args.encode else generate_commands(p, args.raw)) + \
                encode_commands(p, args.raw, args.out, args.quality)
    if args.dry_run:
        print("\n".join(shlex.join(c) for c in cmds))
        return 0
    if not args.sheet:
        for p in personas(args.persona):
            (args.raw / p.key).mkdir(parents=True, exist_ok=True)
            (args.out / p.key).mkdir(parents=True, exist_ok=True)
    for cmd in cmds:
        print("+", shlex.join(cmd[:2]), "...", cmd[-1], flush=True)
        run(cmd, check=True)
    if args.sheet:
        return 0
    size = total_bytes(args.out)
    over = "" if size <= BUDGET else f": over the {BUDGET:,} budget, lower --quality"
    print(f"{size:,} bytes in {args.out}{over}")
    return 0 if size <= BUDGET else 1


if __name__ == "__main__":
    sys.exit(main())
