"""The rehearse page's interviewer: three small WebP portraits of Director Imara Vale (asking, listening, nodding),
generated on this computer by a local image model. She is an original, synthetic character: the prompts describe no
real person and no film or comic character.

    python scripts/interviewer_portraits.py            # generate, then encode into jobwatch/static/interviewer/
    python scripts/interviewer_portraits.py --encode   # only re-encode the last PNGs (another size or quality)
    python scripts/interviewer_portraits.py --dry-run  # print the commands

Needs mflux (`uv tool install mflux`: Apple silicon, MLX) and cwebp (`brew install webp`). The first run downloads the
model, Z-Image Turbo quantized to 4 bits (mflux-community/z-image-turbo-mflux-q4, about 6 GB, Apache 2.0). Asking is
drawn from the prompt; listening and nodding start from it (image to image), so the three are one face. A different
--seed draws a different woman; look at the PNGs in --raw before encoding. The encoded set must stay under BUDGET
bytes (tests/test_rehearse.py checks it): the repo has a download-size limit.
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "jobwatch" / "static" / "interviewer"
RAW = ROOT / ".interviewer-raw"       # the full-size PNGs; git-ignored
MODEL = "mflux-community/z-image-turbo-mflux-q4"
SEED = 4127
STEPS = 9
SIZE = (768, 960)                     # drawn at this size (width, height) ...
WEB = (480, 600)                      # ... and shown at about half of this, so it is sharp on a Retina screen
QUALITY = 80
BUDGET = 400_000                      # bytes for the whole set

LOOK = ("Cinematic close-up portrait, framed from the upper chest up, her face large and filling the upper half of "
        "the frame, of an original fictional character: a stern, charismatic woman in her early fifties, the "
        "director of a secret mission assembling a new team. Short dark hair with a silver streak, strong "
        "cheekbones, sharp intelligent dark eyes, warm brown skin, small silver earrings. She wears a high-collared "
        "charcoal long coat over a black turtleneck. Dim command center behind her, softly out of focus and empty of "
        "people, with teal and indigo screen glow and a warm rim light. Painterly digital illustration with realistic "
        "detail, graphic-novel cover style, 85mm, shallow depth of field, centered, both eyes clearly visible, "
        "looking at the viewer. No text, no logos, no other people.")
# (Z-Image Turbo takes no negative prompt, so what to leave out is said in the prompt.)
# name -> (what she is doing, how much of the asking portrait to keep: None draws it from the prompt alone)
STATES = {
    "asking": ("She is asking a pointed question: lips parted mid-sentence, one eyebrow slightly raised, leaning a "
               "little toward the viewer.", None),
    "listening": ("She is listening intently in silence: mouth closed, chin resting slightly lower, head tilted a "
                  "little, eyes fixed on the viewer, evaluating.", 0.55),
    "nodding": ("She gives a slight approving nod: chin lowered, eyes softened, a faint knowing smile at the "
                "corners of her mouth.", 0.5),
}


def generate_commands(raw: Path = RAW, seed: int = SEED, model: str = MODEL) -> list[list[str]]:
    """One mflux command per state, asking first: the others start from its PNG."""
    base = raw / "asking.png"
    out = []
    for name, (doing, keep) in STATES.items():
        cmd = ["mflux-generate-z-image-turbo", "--model", model, "--base-model", "z-image-turbo",
               "--prompt", f"{LOOK} {doing}", "--seed", str(seed),
               "--steps", str(STEPS), "--width", str(SIZE[0]), "--height", str(SIZE[1]),
               "--mlx-cache-limit-gb", "4", "--no-exif", "--output", str(raw / f"{name}.png")]
        if keep is not None:
            cmd += ["--image", str(base), str(keep)]
        out.append(cmd)
    return out


def encode_commands(raw: Path = RAW, out: Path = OUT, quality: int = QUALITY) -> list[list[str]]:
    """One cwebp command per state: scaled to WEB, metadata dropped."""
    return [["cwebp", "-quiet", "-q", str(quality), "-m", "6", "-sharp_yuv", "-metadata", "none",
             "-resize", str(WEB[0]), str(WEB[1]), str(raw / f"{name}.png"), "-o", str(out / f"{name}.webp")]
            for name in STATES]


def total_bytes(out: Path = OUT) -> int:
    return sum((out / f"{name}.webp").stat().st_size for name in STATES if (out / f"{name}.webp").is_file())


def main(argv: list[str] | None = None, run=subprocess.run) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--raw", type=Path, default=RAW, help="where the full-size PNGs go")
    ap.add_argument("--out", type=Path, default=OUT, help="where the WebP portraits go")
    ap.add_argument("--quality", type=int, default=QUALITY)
    ap.add_argument("--encode", action="store_true", help="only encode the PNGs already in --raw")
    ap.add_argument("--dry-run", action="store_true", help="print the commands, run nothing")
    args = ap.parse_args(argv)
    cmds = ([] if args.encode else generate_commands(args.raw, args.seed)) + \
        encode_commands(args.raw, args.out, args.quality)
    if args.dry_run:
        print("\n".join(shlex.join(c) for c in cmds))
        return 0
    args.raw.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    for cmd in cmds:
        print("+", shlex.join(cmd[:2]), "...", cmd[-1], flush=True)
        run(cmd, check=True)
    size = total_bytes(args.out)
    over = "" if size <= BUDGET else f": over the {BUDGET:,} budget, lower --quality"
    print(f"{size:,} bytes in {args.out}{over}")
    return 0 if size <= BUDGET else 1


if __name__ == "__main__":
    sys.exit(main())
