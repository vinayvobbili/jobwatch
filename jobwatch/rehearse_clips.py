"""The rehearsal page's questions as natural speech: each spoken question rendered once with the local neural voice
the drill videos use (Kokoro, through slidecast), as a small mono Opus clip embedded in the page, one set per
interviewer gender, so a male persona asks in a male voice and a female one in a female voice.

Clips are cached by (voice, speed, pronunciation rules, text) outside the repo, so a rebuild renders only the new or
changed questions. Without slidecast or ffmpeg (or when a render fails) the page simply has fewer clips, and says a
missing one with the browser's own voice of the same gender. A person who keeps their own pronunciation rules and pace
(say_rules.py VENDOR_SAY, say_scoped.py SCOPED_SAY, drill_pace.py VOICE_SPEED) in the folder the watchlist names as
prep.scripts has them applied on top of the drill's, so names and acronyms come out as their drill videos say them.
Nothing is run from beside a sheet: a downloaded prep folder never runs its own code."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from . import drill

VOICES = {"female": drill.ANSWERER, "male": drill.INTERVIEWER}   # the drills' own two Kokoro voices
BITRATE = "24k"
CACHE = Path.home() / ".cache" / "jobwatch" / "rehearse-clips"
MIME = "data:audio/ogg;base64,"


def _house(scripts: Path | None, script: str, name: str):
    """The value `name` of <script>.py in the person's own scripts folder (prep.scripts), or None without one."""
    if not scripts:
        return None
    path = Path(scripts).expanduser() / f"{script}.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location(f"_house_{script}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return getattr(module, name, None)
    except Exception:   # a repo's own script is never worth failing the page for
        return None


def house_rules(scripts: Path | None) -> tuple[dict[str, str], float | None]:
    """(the pronunciation rules, the voice speed): the drill's, with the person's own (prep.scripts) on top."""
    rules = {**drill.SAY, **(_house(scripts, "say_rules", "VENDOR_SAY") or {}),
             **(_house(scripts, "say_scoped", "SCOPED_SAY") or {})}
    speed = _house(scripts, "drill_pace", "VOICE_SPEED")
    return rules, float(speed) if speed else None


def kokoro(voice: str, rules: dict[str, str], speed: float | None):
    """One Kokoro voice with the rules and pace given (raises ImportError without slidecast[mlx])."""
    from slidecast import MLXKokoroTTS

    return MLXKokoroTTS(voice=voice, phonetic=rules, **({"speed": speed} if speed else {}))


def ffmpeg_opus(wav: Path, out: Path) -> None:
    """The WAV as mono Opus at BITRATE in an Ogg file, its leading silence trimmed."""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af",
                    "silenceremove=start_periods=1:start_threshold=-50dB", "-ac", "1", "-c:a", "libopus",
                    "-b:a", BITRATE, "-application", "voip", "-f", "ogg", str(out)], check=True, timeout=120)


def _key(voice: str, rules: dict[str, str], speed: float | None, text: str) -> str:
    said = json.dumps([voice, speed, sorted(rules.items()), BITRATE, text], ensure_ascii=False)
    return hashlib.sha256(said.encode("utf-8")).hexdigest()[:32]


def render(texts: list[str], gender: str, rules: dict[str, str], speed: float | None = None,
           make: Callable = kokoro, encode: Callable = ffmpeg_opus, cache: Path = CACHE) -> dict[str, str]:
    """{question: data URI} for one gender's voice. A cached clip is reused; the rest are rendered with make(voice,
    rules, speed) (an object whose synthesize(text, wav_path) writes a WAV) and encode(wav, out)."""
    voice, tts, found = VOICES[gender], None, {}
    cache.mkdir(parents=True, exist_ok=True)
    for text in dict.fromkeys(texts):
        clip = cache / f"{_key(voice, rules, speed, text)}.ogg"
        if not clip.is_file():
            tts = tts or make(voice, rules, speed)
            with tempfile.TemporaryDirectory() as tmp:
                wav, part = Path(tmp) / "q.wav", Path(tmp) / "q.ogg"
                tts.synthesize(text, wav)
                encode(wav, part)
                shutil.move(part, clip)
        found[text] = MIME + base64.b64encode(clip.read_bytes()).decode("ascii")
    return found


def for_sheet(sheet: Path, texts: list[str], genders: list[str], scripts: Path | None = None,
              **kw) -> tuple[dict[str, dict[str, str]], str | None]:
    """({gender: {question: data URI}}, a note when none could be made): what the page embeds, with the person's own
    rules from `scripts` (prep.scripts). Never raises."""
    if not shutil.which("ffmpeg") and "encode" not in kw:
        return {}, "no natural voice: ffmpeg is not installed, so the page uses the browser's voice"
    rules, speed = house_rules(scripts)
    try:
        return {g: render(texts, g, rules, speed, **kw) for g in genders}, None
    except Exception as e:   # no slidecast or mlx, a failed render: the page still works with the browser's voice
        return {}, f"no natural voice, the page uses the browser's: {type(e).__name__}: {e}"
