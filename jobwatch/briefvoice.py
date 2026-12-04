"""The voice that reads the morning brief (daybrief.py) when this computer can make it itself: Kokoro through
slidecast's MLXKokoroTTS, the voice the drill videos use (drill.py), on a Mac with Apple silicon and
`pip install 'jobwatch[video]'`. Without it the page reads the brief with a browser voice that runs on this computer
(index.html).

It runs in a process of its own that ends when the brief is made, so the model's memory goes back at once and the
page's long-running process never holds it. Nothing is sent anywhere: the words go to that process on its standard
input, and the sound comes back through a temporary folder in jobwatch's data folder, deleted as soon as it is read.
The first time, Kokoro's weights (about 350 MB) and its English dictionary are downloaded; after that it runs offline.
"""

from __future__ import annotations

import importlib.util
import json
import os
import platform
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from .drill import SAY, kokoro_env

VOICE = "af_heart"
SPEED = 1.0                        # the brief keeps Kokoro's own pace, whatever slidecast's default for videos is
LABEL = "Kokoro, on this computer"
TIMEOUT = 150                      # seconds for the whole brief, a first download included
FOLDER_PREFIX = ".brief-voice-"


class VoiceFailed(RuntimeError):
    """Kokoro couldn't make the brief: the message says why."""


def available() -> bool:
    """Whether Kokoro can run here: nothing is imported or loaded to find out."""
    return (sys.platform == "darwin" and platform.machine() == "arm64"
            and all(importlib.util.find_spec(name) for name in ("slidecast", "mlx_audio")))


def speak(texts: list[str], folder: Path, run: Callable[..., subprocess.CompletedProcess] = subprocess.run
          ) -> list[bytes]:
    """One WAV for each text. Tried offline first, so a brief makes no network request once the voice is on this
    computer; only if that fails is it tried again able to download it. Raises VoiceFailed."""
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=FOLDER_PREFIX, dir=folder) as tmp:
        said = ""
        for offline in (True, False):
            env = {**os.environ, **kokoro_env(), **({"HF_HUB_OFFLINE": "1"} if offline else {})}
            try:
                done = run([sys.executable, "-m", "jobwatch.briefvoice", tmp], input=json.dumps(texts),
                           capture_output=True, text=True, timeout=TIMEOUT, env=env)
            except subprocess.TimeoutExpired:
                raise VoiceFailed(f"it took longer than {TIMEOUT} seconds") from None
            except OSError as e:
                raise VoiceFailed(str(e)) from None
            wavs = [Path(tmp, f"{i}.wav") for i in range(len(texts))]
            if done.returncode == 0 and all(w.is_file() for w in wavs):
                return [w.read_bytes() for w in wavs]
            lines = [line for line in (done.stderr or "").splitlines() if line.strip()]
            said = lines[-1] if lines else f"exit {done.returncode}"
        raise VoiceFailed(said[:300])


def main(argv: list[str] | None = None) -> None:
    """The child process: a JSON list of texts on standard input, 0.wav, 1.wav, ... written into the folder named."""
    out = Path((sys.argv[1:] if argv is None else argv)[0])
    texts = json.load(sys.stdin)
    from slidecast import MLXKokoroTTS

    voice = MLXKokoroTTS(voice=VOICE, speed=SPEED, phonetic=SAY)
    for i, text in enumerate(texts):
        voice.synthesize(text, out / f"{i}.wav")


if __name__ == "__main__":
    main()
