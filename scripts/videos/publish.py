"""Copy the rendered videos into the repo's site/ folder, their one home (posters too).

    python scripts/videos/publish.py [--out DIR]

Overwrites site/jobwatch-demo.{mp4,jpg} and, for each tutorial, site/tutorials/NAME.mp4 and site/tutorials/NAME.jpg
(a poster frame, 640 wide; the tour's poster is its title card picture, drawn afresh, which needs Playwright). Each
video's captions (NAME.vtt, see captions.py) go beside its mp4. `--captions-only` copies only those.
GitHub Pages serves site/; the README links the files there
(https://vinayvobbili.github.io/jobwatch/...), so each rebuild adds one copy to git, not two. The README's animated
demo, site/demo.gif, is its own recording: scripts/videos/gif.py.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "scripts" / "demo" / "out" / "videos"
TOUR = "jobwatch-demo"


def tutorial_names(out: Path) -> list[str]:
    """Rendered tutorials, in order (jobwatch-01-..., jobwatch-02-...)."""
    return sorted(p.name for p in out.glob("jobwatch-0[1-9]-*") if (p / f"{p.name}.mp4").exists())


def target(name: str, root: Path = ROOT) -> Path:
    """Where a video's mp4 goes: the one copy, in site/."""
    if name == TOUR:
        return root / "site" / f"{name}.mp4"
    return root / "site" / "tutorials" / f"{name}.mp4"


def caption_target(name: str, root: Path = ROOT) -> Path:
    """Where a video's captions go: beside its mp4."""
    return target(name, root).with_suffix(".vtt")


def frame(video: Path, dest: Path, at: float, width: int) -> None:
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(at), "-i", str(video), "-frames:v", "1",
         "-vf", f"scale={width}:-1", "-q:v", "3", str(dest)])


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def poster(name: str, video: Path, root: Path = ROOT) -> None:
    """The picture beside a video's mp4. The tour's is drawn from its title card (thumb_art.py's picture), not read
    off the video: the tour's render can open on an older, plain card. A tutorial's is its video's frame at 1.5 s."""
    dest = target(name, root).with_suffix(".jpg")
    if name != TOUR:
        frame(video, dest, 1.5, 640)
        return
    import swap_title_card

    with tempfile.TemporaryDirectory() as tmp:
        frame(swap_title_card.card_picture(name, Path(tmp) / "card.png"), dest, 0, 960)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--captions-only", action="store_true", help="copy only the captions (the .vtt files)")
    args = ap.parse_args(argv)
    names = ([TOUR] if (args.out / TOUR / f"{TOUR}.mp4").exists() else []) + tutorial_names(args.out)
    for name in names:
        video = args.out / name / f"{name}.mp4"
        captions = args.out / name / f"{name}.vtt"
        if captions.exists():
            shutil.copyfile(captions, caption_target(name))
        if args.captions_only:
            print(f"published {name}'s captions")
            continue
        dest = target(name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(video, dest)
        poster(name, video)
        print(f"published {name}")


if __name__ == "__main__":
    main()
