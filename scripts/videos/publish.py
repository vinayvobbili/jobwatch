"""Copy the rendered videos into the repo's site/ folder, their one home (posters too).

    python scripts/videos/publish.py [--out DIR]
    python scripts/videos/publish.py --posters-only    # redraw the pictures after a change to the title card
    python scripts/videos/publish.py --thumbnails DIR  # the same cards without the play button, to upload on YouTube
    python scripts/videos/publish.py --first-frames DIR  # with the button, no length: github_copies.py --thumbs DIR

Overwrites site/jobwatch-demo.{mp4,jpg} and, for each tutorial, site/tutorials/NAME.mp4 and site/tutorials/NAME.jpg
(a 1280 x 720 poster drawn from the video's title card with a play button and its length, which needs Playwright).
Each video's captions (NAME.vtt, see captions.py) go beside its mp4. `--captions-only` copies only those. PyPI's page
(docs/pypi-videos.html) shows the posters: after redrawing them, raise the `?v=` on its image addresses.
GitHub Pages serves site/; that page links the files there
(https://vinayvobbili.github.io/jobwatch/...), so each rebuild adds one copy to git, not two. README.md plays uploads
made from these (github_copies.py --thumbs). The animated demo, site/demo.gif, is its own recording:
scripts/videos/gif.py.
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
    """The picture beside a video's mp4, drawn from its title card (cards.title_card), not read off the video (a
    render can open on an older card), with a play button and the video's length so it reads as a video."""
    draw(name, target(name, root).with_suffix(".jpg"), clock(seconds(video)))


def clock(length: float) -> str:
    return f"{round(length) // 60}:{round(length) % 60:02d}"


def draw(name: str, dest: Path, length: str = "", button: bool = False) -> None:
    """`name`'s title card at 1280 x 720 (YouTube's thumbnail size)."""
    import swap_title_card

    with tempfile.TemporaryDirectory() as tmp:
        frame(swap_title_card.card_picture(name, Path(tmp) / "card.png", length, button), dest, 0, 1280)


def seconds(video: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def much_shorter(out: Path, names: list[str], root: Path = ROOT) -> list[str]:
    """The renders under 80% as long as the copy they would replace: most likely an old render left in `out`."""
    found = []
    for name in names:
        dest = target(name, root)
        if dest.exists():
            new, old = seconds(out / name / f"{name}.mp4"), seconds(dest)
            if new < 0.8 * old:
                found.append(f"{name}: {new:.1f} s would replace {old:.1f} s")
    return found


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--captions-only", action="store_true", help="copy only the captions (the .vtt files)")
    ap.add_argument("--shorter-ok", action="store_true", help="publish a render much shorter than site/'s copy")
    ap.add_argument("--posters-only", action="store_true", help="only redraw site/'s pictures from the title cards")
    ap.add_argument("--thumbnails", type=Path, metavar="DIR",
                    help="only draw YouTube thumbnails into DIR (no play button: YouTube adds its own)")
    ap.add_argument("--first-frames", type=Path, metavar="DIR",
                    help="only draw the GitHub copies' first frames into DIR, for github_copies.py --thumbs "
                         "(a play button, no length: that player draws no button and shows the length)")
    args = ap.parse_args(argv)
    if pictures := args.thumbnails or args.first_frames:
        import thumb_art

        pictures.mkdir(parents=True, exist_ok=True)
        for name in thumb_art.THUMBS:
            draw(name, pictures / f"{name}.jpg", button=bool(args.first_frames))
            print(f"drew {name}'s {'first frame' if args.first_frames else 'thumbnail'}")
        return
    if args.posters_only:
        import thumb_art

        for name in thumb_art.THUMBS:
            poster(name, target(name))
            print(f"drew {name}'s poster")
        return
    names = ([TOUR] if (args.out / TOUR / f"{TOUR}.mp4").exists() else []) + tutorial_names(args.out)
    if not args.shorter_ok and (short := much_shorter(args.out, names)):
        raise SystemExit("\n".join([*short, "Nothing published. Check --out; --shorter-ok if the cut is meant."]))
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
