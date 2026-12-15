"""Spot checks for en_pair only. No lyric recognition or quality judgment."""

import sys
import wave
from pathlib import Path

import numpy as np

for path in sorted(Path(sys.argv[1]).glob("*.wav")):
    with wave.open(str(path)) as stream:
        assert stream.getframerate() == 44100 and stream.getnchannels() == 1
        samples = np.frombuffer(stream.readframes(stream.getnframes()), "<i2") / 32768
    print(path, "score_seconds rms estimated_hz")
    for t in (0.3, 0.8, 1.36, 1.875, 2.25, 2.92, 3.65, 4.5):
        center = round((t + 0.2) * 44100)
        x = samples[center - 2205 : center + 2205]
        rms = np.sqrt(np.mean(x * x))
        corr = np.correlate(x, x, "full")[len(x) - 1 :]
        # Lag range for this fixture only, roughly 222–420 Hz.
        hz = 44100 / (corr[105:200].argmax() + 105)
        print(t, round(rms, 5), "rest" if t == 1.875 else round(hz, 1))
