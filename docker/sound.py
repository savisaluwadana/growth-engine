"""Sound for videos: the voice (Kokoro, Apache 2.0) and three simple music beds made by the code below.

  sound.py speak FOLDER   reads {"lines": [...], "voice": "af_heart"} and writes FOLDER/voice-1.wav, voice-2.wav ...
  sound.py beds FOLDER    writes calm.wav, bright.wav and steady.wav
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

RATE = 44100
LANGUAGE = {"a": "en-us", "b": "en-gb", "e": "es", "f": "fr-fr", "h": "hi", "i": "it", "p": "pt-br"}


def speak(folder):
    from kokoro_onnx import Kokoro
    job = json.load(sys.stdin)
    models = Path(os.environ.get("VOICE_MODELS", "/app/models"))
    voice, seconds = Kokoro(str(models / "kokoro-v1.0.onnx"), str(models / "voices-v1.0.bin")), []
    for number, line in enumerate(job["lines"], 1):
        sound, rate = voice.create(line, voice=job["voice"], speed=1.05, lang=LANGUAGE[job["voice"][0]])
        sound = sound / max(float(np.abs(sound).max()), 0.01) * 0.8
        sf.write(folder / f"voice-{number}.wav", sound, rate)
        seconds.append(round(len(sound) / rate, 2))
    print(json.dumps({"seconds": seconds}))


# ---- Music beds: soft chords and plucks, 8 bars that repeat without a gap ----

def tone(note):
    return 440 * 2 ** ((note - 69) / 12)


def add(track, start, sound):
    """Mixes a sound in. What runs past the end comes back at the start, so the loop has no gap."""
    places = (np.arange(len(sound)) + int(start * RATE)) % len(track)
    np.add.at(track, places, sound)


def pad(note, seconds, side):
    t = np.arange(int((seconds + 1.6) * RATE)) / RATE
    wave = sum(np.sin(2 * np.pi * tone(note) * h * (1 + side * 0.0011) * t + h) / h ** 2.2 for h in (1, 2, 3, 4))
    return wave * np.clip(t / 0.9, 0, 1) * np.clip((seconds + 1.6 - t) / 1.6, 0, 1)


def pluck(note, length):
    t = np.arange(int(length * RATE)) / RATE
    wave = sum(np.sin(2 * np.pi * tone(note) * h * t) * np.exp(-t * (3.2 + 2.4 * h)) / h ** 1.4 for h in (1, 2, 3, 4, 5))
    return wave * np.clip(t / 0.004, 0, 1) * np.clip((length - t) / 0.05, 0, 1)


def soft_kick():
    t = np.arange(int(0.32 * RATE)) / RATE
    return np.sin(2 * np.pi * (55 * t + 5 * (1 - np.exp(-t * 28)))) * np.exp(-t * 11) * np.clip((0.32 - t) / 0.05, 0, 1)


BEDS = {
    # beats a minute, chords (as notes), pluck pattern in half beats, how loud the plucks are, kick on the beat
    "calm": (76, [(57, 60, 64, 71), (53, 57, 60, 67), (48, 55, 64, 67), (55, 59, 62, 69)], (0, 3, 6), 0.16, False),
    "bright": (104, [(48, 55, 64, 71), (57, 60, 64, 67), (53, 57, 60, 64), (55, 59, 62, 69)], (0, 2, 3, 5, 6), 0.22, True),
    "steady": (92, [(50, 57, 60, 65), (46, 53, 58, 65), (53, 57, 60, 67), (48, 55, 60, 64)], (0, 2, 4, 5, 7), 0.17, True),
}


def bed(beats, chords, pattern, loud, kick):
    beat, bars = 60 / beats, chords * 2
    sides = [np.zeros(int(len(bars) * 4 * beat * RATE)) for _ in range(2)]
    for n, chord in enumerate(bars):
        start = n * 4 * beat
        for side, track in enumerate(sides):
            for note in chord:
                add(track, start, pad(note, 4 * beat, side * 2 - 1) * 0.055)
            for step, half in enumerate(pattern):
                note = chord[(step + n) % len(chord)] + 12
                add(track, start + half * beat / 2 + side * 0.012, pluck(note, 1.4) * loud * (0.7 if (step + side) % 2 else 1))
            for b in range(4) if kick else ():
                add(track, start + b * beat, soft_kick() * 0.16)
    both = np.stack(sides, axis=1)
    return both / np.abs(both).max() * 0.6


def beds(folder):
    for name, settings in BEDS.items():
        sf.write(folder / f"{name}.wav", bed(*settings), RATE, subtype="PCM_16")


if __name__ == "__main__":
    {"speak": speak, "beds": beds}[sys.argv[1]](Path(sys.argv[2]))
