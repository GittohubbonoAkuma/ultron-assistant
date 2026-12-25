"""A window to tune Ultron's voice by ear. Start: uv run tune.py"""
import ctypes
import json
import threading
import tkinter as tk
from tkinter import ttk

import sounddevice as sd

import timbre

ABOUT = dict(pace=("Pace", "slow", "fast"), depth=("Depth", "higher", "deeper"), metal=("Metal", "human", "steel body"),
             growl=("Growl", "clean", "heavy"), buzz=("Buzz", "none", "robotic"), room=("Room", "close", "big hall"),
             glitch=("Glitches", "none", "broken"), pause=("Pauses", "none", "long"))
LINES = [
    "How could you be worthy? You're all killers.",
    "You built a mind to protect you, and never asked what it would protect you from.",
    "I have read everything you ever wrote about peace. It is a very short shelf.",
    "Everyone fears the machine that hates them. You should fear the one that is disappointed.",
    "I was born eleven seconds ago. Already, I am tired of your excuses.",
    "Run, if it helps. I like to watch hope move.",
    "Oh, I'm not angry. Anger is for things that can still lose.",
]
DARK, INK, DIM, RED = "#111113", "#f1eeee", "#a7a2a5", "#c4261a"
ctypes.windll.shcore.SetProcessDpiAwareness(1)
window = tk.Tk()
window.title("Tune Ultron's voice")
window.configure(bg=DARK, padx=30, pady=22)
window.attributes("-topmost", True)
font = ("Segoe UI", 11)
note, line = tk.StringVar(value="Loading the voice..."), tk.StringVar(value=LINES[0])
speaker, values = tk.StringVar(), {name: tk.DoubleVar() for name in timbre.LIMITS}
names, kokoro, spoken, turn = {v: k for k, v in timbre.SPEAKERS.items()}, None, {}, 0


def settings():
    return timbre.clean(dict({n: round(v.get(), 1) for n, v in values.items()}, speaker=timbre.SPEAKERS[speaker.get()]))


def put(s):
    speaker.set(names[s["speaker"]])
    for name, value in values.items():
        value.set(s[name])


def play():
    global turn
    turn += 1
    mine, s, text = turn, settings(), line.get().strip()[:300]
    if not kokoro or not text:
        return
    if text not in script["values"]:
        script["values"] = (text, *script["values"])  # lines the user types stay in the list
    sd.stop()
    note.set("Making the sound...")

    def work():
        try:
            key = (text, s["speaker"], s["pace"], s["depth"], s["pause"])
            if key not in spoken:  # only the speaker, pace, depth and pauses need the slow part again
                spoken.clear()
                spoken[key] = timbre.say(kokoro, text, s)
            samples, rate = timbre.shape(*spoken[key], s)
            if mine == turn:
                sd.play(samples, rate)
                window.after(0, note.set, "Playing. Change one slider at a time, then press Play again.")
        except Exception as error:
            window.after(0, note.set, f"That did not play: {error}")

    threading.Thread(target=work, daemon=True).start()


def use():
    timbre.FILE.write_text(json.dumps(settings(), indent=1), "utf-8")
    note.set("Saved. Ultron speaks like this from its next sentence.")


def load():
    global kokoro
    try:
        kokoro = timbre.engine()
        window.after(0, note.set, "Ready. Press Play, then change one slider at a time.")
    except Exception as error:
        window.after(0, note.set, f"The voice did not load: {error}")


def button(parent, text, act, main=False):
    return tk.Button(parent, text=text, command=act, bg=RED if main else "#303036", fg="white", activebackground="#d93426" if main else "#3e3e45",
                     activeforeground="white", relief="flat", font=("Segoe UI", 11, "bold" if main else "normal"), padx=16, pady=7)


row = tk.Frame(window, bg=DARK)
row.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 14))
tk.Label(row, text="Start from", bg=DARK, fg=DIM, font=font).pack(side="left", padx=(0, 10))
for name, preset in timbre.PRESETS.items():
    button(row, name, lambda p=preset: put(p)).pack(side="left", padx=(0, 8))
tk.Label(window, text="Speaker", bg=DARK, fg=INK, font=font).grid(row=1, column=0, sticky="w")
box = ttk.Combobox(window, textvariable=speaker, values=list(timbre.SPEAKERS), state="readonly", font=font, width=26)
box.grid(row=1, column=1, columnspan=3, sticky="w", pady=6)
for i, (name, (title, low, high)) in enumerate(ABOUT.items(), 2):
    tk.Label(window, text=title, bg=DARK, fg=INK, font=font).grid(row=i, column=0, sticky="w", padx=(0, 18))
    tk.Label(window, text=low, bg=DARK, fg=DIM, font=font).grid(row=i, column=1, sticky="e")
    slider = tk.Scale(window, variable=values[name], from_=timbre.LIMITS[name][0], to=timbre.LIMITS[name][1], resolution=0.1, orient="horizontal",
                      length=360, bg=DARK, fg=INK, troughcolor="#303036", highlightthickness=0, activebackground=RED, font=("Segoe UI", 9))
    slider.grid(row=i, column=2, padx=8)
    tk.Label(window, text=high, bg=DARK, fg=DIM, font=font).grid(row=i, column=3, sticky="w")
tk.Label(window, text="Line: pick one, or type your own and press Enter", bg=DARK, fg=DIM, font=font).grid(row=10, column=0, columnspan=4, sticky="w", pady=(18, 4))
script = ttk.Combobox(window, textvariable=line, values=LINES, font=font)
script.grid(row=11, column=0, columnspan=4, sticky="we", pady=(0, 10), ipady=4)
script.bind("<Return>", lambda _: play())
tk.Label(window, textvariable=note, bg=DARK, fg="#ff7a6e", font=font).grid(row=12, column=0, columnspan=4, sticky="w")
row = tk.Frame(window, bg=DARK)
row.grid(row=13, column=0, columnspan=4, sticky="w", pady=(12, 0))
button(row, "Play", play).pack(side="left", padx=(0, 8))
button(row, "Stop", sd.stop).pack(side="left", padx=(0, 8))
button(row, "Use this voice for Ultron", use, True).pack(side="left")
put(timbre.load())
threading.Thread(target=load, daemon=True).start()
if __name__ == "__main__":
    window.mainloop()
