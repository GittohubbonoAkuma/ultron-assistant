"""Ultron's voice: the user's own cloned voice or a ready-made Kokoro speaker, plus effects. The settings are in voice.json; tune.py changes them."""
import json
import logging
import re
from pathlib import Path

import numpy as np

FOLDER = Path(__file__).parent
FILE = FOLDER / "voice.json"
SPEAKERS = {"My voice (cloned)": "me", "Onyx (deep)": "am_onyx", "Fenrir (rough)": "am_fenrir", "Michael (warm)": "am_michael", "Adam (plain)": "am_adam",
            "George (British)": "bm_george", "Lewis (British, low)": "bm_lewis", "Daniel (British, crisp)": "bm_daniel"}
PRESETS = {
    "My voice": dict(speaker="me", pace=10, depth=0, metal=0, growl=0, buzz=0, room=0, glitch=0, pause=0.4),
    "Living metal": dict(speaker="bm_george", pace=8.6, depth=5.5, metal=6, growl=2.5, buzz=0, room=1.5, glitch=0, pause=0.7),
    "Heavier": dict(speaker="am_onyx", pace=9.6, depth=6, metal=6, growl=5, buzz=0, room=2, glitch=0, pause=0.5),
    "Colder": dict(speaker="bm_lewis", pace=8.4, depth=3, metal=1, growl=0, buzz=0, room=5, glitch=0, pause=0.8),
    "Broken machine": dict(speaker="bm_george", pace=9.4, depth=4, metal=3, growl=1, buzz=4, room=1, glitch=4, pause=0.4),
}
LIMITS = dict(pace=(6, 13), depth=(0, 10), metal=(0, 10), growl=(0, 10), buzz=(0, 10), room=(0, 10), glitch=(0, 10), pause=(0, 1.5))


def clean(settings):
    """Anything missing or out of range is replaced, so a file changed by hand cannot silence Ultron."""
    good = dict(PRESETS["Heavier"])
    if isinstance(settings, dict):
        if settings.get("speaker") in SPEAKERS.values():
            good["speaker"] = settings["speaker"]
        for name, (low, high) in LIMITS.items():
            if isinstance(settings.get(name), (int, float)):
                good[name] = min(high, max(low, settings[name]))
    return good


def load():
    try:
        return clean(json.loads(FILE.read_text("utf-8")))
    except (OSError, ValueError):
        return clean(None)


def slower(s):
    return 1 - 0.034 * s["depth"]  # playing it slower is what makes it deeper


def say(kokoro, text, s):
    """The plain speaker. It talks faster when the voice is deep, so depth does not change the pace."""
    speed = min(2.0, max(0.5, s["pace"] / 10 / slower(s)))
    parts = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):  # one at a time, so each gets its own melody and its own silence
        samples, rate = kokoro.create(sentence, voice=s["speaker"], speed=speed, lang="en-us" if s["speaker"][0] == "a" else "en-gb")
        parts.append(np.asarray(samples, "float64"))
        if sentence[-1:] in ".!?":
            parts.append(np.zeros(int(rate * slower(s) * s["pause"] * (1.6 if sentence.endswith("...") else 1))))
    return np.concatenate(parts), rate


def shape(samples, rate, s):
    out = samples.copy()

    def echoes(times, strength):
        dry = out.copy()
        for seconds, share in times:
            late = int(rate * seconds)
            if late < len(out):
                out[late:] += strength * share * dry[:-late]

    if s["buzz"]:
        depth = 0.06 * s["buzz"]
        out *= 1 - depth / 2 + depth / 2 * np.sin(2 * np.pi * 52 * np.arange(len(out)) / rate)
    if s["metal"]:  # the voice rings inside steel tubes of unrelated lengths; two are almost equal, which gives the shimmer
        out = np.concatenate([out, np.zeros(int(rate * 0.15))])  # room for the ring to die away
        size = 2 * len(out)
        pitch = np.fft.rfftfreq(size, 1 / rate)
        ring = sum(1 / (1 - 0.8 * np.exp(-2j * np.pi * pitch * tube)) - 1 for tube in (0.00131, 0.00187, 0.00191, 0.00293, 0.00417))
        wet = np.fft.irfft(np.fft.rfft(out, size) * ring * pitch / (pitch + 900), size)[:len(out)]  # steel is bright, not boomy
        out += 0.16 * s["metal"] * wet * out.std() / max(1e-9, wet.std())
    if s["growl"]:
        sound, pitch = np.fft.rfft(out), np.fft.rfftfreq(len(out), 1 / rate)
        low = np.fft.irfft(sound / (1 + (pitch / 220) ** 4), len(out))
        drive = 1 + 0.18 * s["growl"]
        out = np.tanh(drive * (out + 0.1 * s["growl"] * low))
    echoes(((0.043, 0.3), (0.071, 0.24), (0.113, 0.18), (0.167, 0.12)), s["room"] / 10)
    if s["glitch"]:
        chance, step = np.random.default_rng(4), int(rate * 0.05)
        for i in range(0, len(out) - step, step):
            if chance.random() < 0.022 * s["glitch"]:
                out[i:i + step] = np.repeat(out[i:i + step:7], 7)[:step]
    return (out * 0.85 / max(0.01, float(np.abs(out).max()))).astype("float32"), int(rate * slower(s))


class Engine:
    """Loads a voice when it is first used. Same create() as Kokoro."""

    def __init__(self):
        self.ready = {}

    def _get(self, name, load):
        if name not in self.ready:
            self.ready[name] = load()
        return self.ready[name]

    def create(self, text, voice, speed, lang):
        if voice == "me":
            try:
                model, state = self._get("me", clone)  # the clone has its own pace, so speed is not used
                return model.generate_audio(state, text).numpy(), model.sample_rate
            except Exception:
                logging.exception("cloned voice")
                voice, lang = "am_onyx", "en-us"
        return self._get("kokoro", kokoro).create(text, voice=voice, speed=speed, lang=lang)


def clone():
    """The user's own recorded voice, copied by Pocket TTS (Kyutai, CC BY 4.0). It runs on this PC only."""
    import torch
    from pocket_tts import TTSModel
    torch.set_num_threads(4)  # leave room for the ears
    model = TTSModel.load_model(config=FOLDER / "voice" / "pocket.yaml")
    return model, model.get_state_for_audio_prompt(FOLDER / "voice" / "me-clip.wav")


def kokoro():
    import onnxruntime
    from kokoro_onnx import Kokoro
    few = onnxruntime.SessionOptions()
    few.intra_op_num_threads = 4  # leave room for the ears, or Ultron cannot be interrupted
    few.add_session_config_entry("session.intra_op.allow_spinning", "0")
    model = onnxruntime.InferenceSession(str(FOLDER / "voice" / "kokoro.onnx"), few)
    return Kokoro.from_session(model, str(FOLDER / "voice" / "voices.bin"))


def engine():
    return Engine()
