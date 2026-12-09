"""Playing an alert: a Mac sound, one of Smart-Swap's own chimes, a spoken
message, or the person's own sound file.

Smart-Swap's chimes are made here, from sine tones, the first time they are
needed, so they are original and carry no licence. They are written to the
data folder as WAV files.
"""

import math
import struct
import subprocess
import wave
from pathlib import Path

from . import paths
from .settings import SPEAK

SYSTEM_DIRS = (Path("/System/Library/Sounds"), Path.home() / "Library" / "Sounds")
RATE = 44_100

# name -> notes as (frequency Hz, start s, length s, loudness 0-1)
CHIMES = {
    "Smart-Swap Chime": [(880.0, 0.0, 0.55, 0.55), (1318.5, 0.12, 0.7, 0.45)],
    "Smart-Swap Soft": [(659.3, 0.0, 0.9, 0.5)],
    "Smart-Swap Alert": [(1046.5, 0.0, 0.25, 0.5), (880.0, 0.14, 0.25, 0.5), (698.5, 0.28, 0.5, 0.5)],
}


def system_sounds() -> list[str]:
    names = set()
    for folder in SYSTEM_DIRS:
        if folder.is_dir():
            names.update(p.stem for p in folder.iterdir() if p.suffix.lower() in (".aiff", ".aif", ".wav", ".caf", ".m4a"))
    return sorted(names)


def chime_samples(notes) -> list[int]:
    """Bell-like notes: a fundamental with a soft overtone and a quick fade."""
    total = max(start + length for _, start, length, _ in notes) + 0.05
    out = [0.0] * int(total * RATE)
    for freq, start, length, loud in notes:
        first = int(start * RATE)
        for i in range(int(length * RATE)):
            t = i / RATE
            attack = min(1.0, t / 0.006)
            fade = math.exp(-5.0 * t / length)
            tone = math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(2 * math.pi * 2 * freq * t)
            out[first + i] += loud * attack * fade * tone / 1.25
    peak = max(1e-9, max(abs(v) for v in out))
    scale = 0.9 / peak  # every chime at the same, full level
    return [int(max(-1.0, min(1.0, v * scale)) * 32767) for v in out]


def chime_file(name: str) -> Path:
    folder = paths.ensure_data_dir() / "sounds"
    folder.mkdir(exist_ok=True)
    path = folder / f"{name}.wav"
    if not path.exists():
        samples = chime_samples(CHIMES[name])
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return path


def sound_path(choice: str) -> Path | None:
    """The file for a sound choice: a chime, a Mac sound by name, or a path."""
    if choice in CHIMES:
        return chime_file(choice)
    for folder in SYSTEM_DIRS:
        for suffix in (".aiff", ".aif", ".wav", ".caf", ".m4a"):
            candidate = folder / f"{choice}{suffix}"
            if candidate.exists():
                return candidate
    path = Path(choice).expanduser()
    return path if path.is_file() else None


def speak_command(text: str, volume: int) -> list[str]:
    return ["say", f"[[volm {max(0, min(volume, 100)) / 100:.2f}]] {text}"]


def play_command(choice: str, volume: int, text: str = "") -> list[str] | None:
    """The command that plays a choice: `say` for Speak, else `afplay`."""
    if choice == SPEAK:
        return speak_command(text, volume) if text else None
    path = sound_path(choice)
    if path is None:
        return None
    return ["afplay", "-v", f"{max(0, min(volume, 100)) / 100:.2f}", str(path)]


def play(choice: str, volume: int, text: str = "", wait: bool = False) -> bool:
    """Play the chosen sound, or speak `text`. Returns False if nothing played."""
    command = play_command(choice, volume, text)
    if command is None:
        return False
    if wait:
        subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True
