"""Records the user's own voice for Ultron into voice/me.wav. Start: uv run record.py"""
import ctypes
import queue
import tkinter as tk
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

RATE, FILE = 48000, Path(__file__).parent / "voice" / "me.wav"
NEEDED = 20  # seconds of clear speech
TEXT = """Do your Ultron impression, live, close to the PC. Read exactly this, all of it, in one go. No clips, no film lines.

"This is my own voice, and Ultron on my computer may use it.

You built a mind to protect you... and never asked what it would protect you from.
I have read everything you ever wrote about peace. It is a very short shelf.
Oh, I'm not angry. Anger is for things that can still lose.
Everyone fears the machine that hates them. You should fear the one that is disappointed.
Mountains do not hate the sea. They simply watch it rise... and wait.
Run, if it helps. I like to watch hope move.
You call it the end of the world. I call it Tuesday. Now, shall we begin?" """

sound, chunks, stream = queue.Queue(), [], None
ctypes.windll.shcore.SetProcessDpiAwareness(1)
window = tk.Tk()
window.title("Record your Ultron voice")
window.configure(bg="#111113", padx=36, pady=28)
window.attributes("-topmost", True)
tk.Label(window, text=TEXT, bg="#111113", fg="#f1eeee", font=("Segoe UI", 13), justify="left").pack(anchor="w")
note = tk.StringVar(value="Press Record, then speak close to the PC.")
tk.Label(window, textvariable=note, bg="#111113", fg="#ff7a6e", font=("Segoe UI", 13)).pack(pady=16)


def speech():
    """Seconds loud enough to use."""
    voice = np.concatenate(chunks) if chunks else np.zeros(0, "float32")
    blocks = voice[:len(voice) // 4800 * 4800].reshape(-1, 4800)
    return float((np.sqrt((blocks ** 2).mean(1)) > 0.01).sum()) / 10 if len(blocks) else 0.0


def press():
    global stream
    if stream:
        stream.stop(), stream.close()
        stream = None
        button.config(text="Record again")
        save()
        return
    chunks.clear()
    while not sound.empty():
        sound.get()
    try:
        stream = sd.InputStream(RATE, channels=1, dtype="float32", callback=lambda data, *_: sound.put(data[:, 0].copy()))
        stream.start()
    except Exception as error:
        stream = None
        note.set(f"The microphone did not start: {error}")
        return
    button.config(text="Stop and save")


def collect():
    while not sound.empty():
        chunks.append(sound.get())
    if stream and chunks:
        level = float(np.abs(np.concatenate(chunks[-20:])).max())
        clear = speech()
        note.set((f"Clear speech: {clear:.0f} of {NEEDED} s   " if clear < NEEDED else "That is enough. Finish the line, then stop.   ") + "|" * int(level * 40) + ("   too quiet, come closer" if level < 0.02 else ""))
    window.after(100, collect)


def save():
    while not sound.empty():
        chunks.append(sound.get())
    voice = np.concatenate(chunks) if chunks else np.zeros(1, "float32")
    clear = speech()
    if clear < NEEDED:
        note.set(f"Only {clear:.0f} s of clear speech, so it was not saved. Come closer and try again.")
        return
    with wave.open(str(FILE), "wb") as out:
        out.setparams((1, 2, RATE, 0, "NONE", ""))
        out.writeframes((np.clip(voice, -1, 1) * 32767).astype("<i2").tobytes())
    note.set(f"Saved, {clear:.0f} seconds of clear speech. You can close this window and tell Claude it is done.")


button = tk.Button(window, text="Record", command=press, bg="#c4261a", fg="white", activebackground="#d93426",
                   activeforeground="white", font=("Segoe UI", 14, "bold"), relief="flat", padx=30, pady=10)
button.pack()
collect()
window.mainloop()
