"""Self-check. Speaks into files, not the speakers, and touches nothing on the PC. Run: uv run test.py"""
import os
import sys
import time

import numpy as np

import desktop as d
import jarvis as j

# what needs a yes
assert d.risky_click("ButtonControl", "Send") and d.risky_click("ButtonControl", "Send this message to everyone in the list")
assert d.risky_click("HyperlinkControl", "Delete") and d.risky_click("ButtonControl", "")
assert not d.risky_click("HyperlinkControl", "Your order for the sports kit has been received")
assert not d.risky_click("ButtonControl", "Inbox")
assert "enter" not in d.SAFE_KEYS and "win+r" not in d.SAFE_KEYS and "ctrl+enter" not in d.SAFE_KEYS
assert d.normal_keys("Shift + Tab") == "shift+tab"
assert d.file_needs_yes("a.exe") and d.file_needs_yes("a.PS1") and d.file_needs_yes("a") and not d.file_needs_yes("a.pdf")

assert d.typing_risk(" ", "ButtonControl") and d.typing_risk("hi\r", "EditControl") and d.typing_risk("a\n", "EditControl")
assert d.typing_risk("see you at five", "EditControl") is None

# web addresses
sites = ["mail.example.edu", "google.com"]
assert d.known_site("https://mail.example.edu/x", sites) and d.known_site("https://www.google.com", sites)
for bad in ("https://mail.example.edu.evil.com", "https://evil.com/mail.example.edu", "https://script.google.com"):
    assert not d.known_site(bad, sites), bad
for bad in ("file:///C:/x", "javascript://x/%0aalert(1)", "https://google.com@evil.com"):
    try:
        d.web_url(bad)
    except ValueError:
        continue
    raise AssertionError(bad)

# a "no" stops the action before anything runs
hands = d.Desktop(lambda question, detail: False)
for action in (lambda: hands.run_command("exit 0"), lambda: hands.open_url("https://example.com")):
    try:
        action()
    except PermissionError:
        continue
    raise AssertionError("ran without a yes")
hands.ask = lambda question, detail: True
assert "Exit code 0\nhello" in hands.run_command("echo hello")

found = hands.find_files(".pdf", folder="downloads")
assert found.startswith("Nothing found") or "(changed " in found and "\\Downloads\\" in found, found[:200]
assert "Give words" in hands.find_files(" ")

assert d.pick_app("vs code", ["Visual Studio Code", "Code Helper"]) == "Visual Studio Code"
assert d.pick_app("claude", ["Claude - work", "Claude"]) == "Claude" and d.pick_app("zzz", ["Claude"]) is None

# requests that need no Claude, and ones that do
apps = ["Firefox", "Firefox Private Browsing", "Visual Studio Code", "Google Chrome", "Claude", "Claude - work", "Terminal"]
assert d.quick_steps("Open Firefox.", apps) == [("app", "Firefox")]
assert d.quick_steps("open fire fox and VS Code please", apps) == [("app", "Firefox"), ("app", "Visual Studio Code")]
assert d.quick_steps("can you open Chrome", apps) == [("app", "Google Chrome")]
assert d.quick_steps("open my college webmail", apps) == [("webmail", "your webmail")]
assert d.quick_steps("open my downloads folder", apps) == [("folder", "downloads")]
for hard in ("open Firefox and tell me my last 10 emails", "open terminal, run this command", "open my resume",
             "find my resume", "don't open Firefox", "open the"):
    assert d.quick_steps(hard, apps) is None, hard
assert j.CLOCK.match("What time is it?") and j.SLEEP.match("go to sleep.") and not j.SLEEP.match("mute the video")

# wake word, yes and no
assert j.wake_command("Hey Ultron, open Firefox.") == "open Firefox."
assert j.wake_command("Ultron.") == "" and j.wake_command("open Firefox") is None
assert j.wake_command("I was telling him yesterday about Ultron") is None
assert j.yes_or_no("Yes.") is True and j.yes_or_no("No, don't") is False and j.yes_or_no("yes no wait") is False
assert j.yes_or_no("the weather is nice") is None

# talking over Ultron
said = "Good evening! Ultron here. How are you, and what can I do for you?"
assert j.is_echo("Ultron here how are you", said) and not j.is_echo("wait open my email first", said)
assert j.MURMUR.match("Okay.") and not j.MURMUR.match("Okay open Firefox")
assert j.sentences("Done. You have two dead") == (["Done."], "You have two dead")

# notes
import tempfile
from pathlib import Path
from types import SimpleNamespace as Fake

j.NOTES = Path(tempfile.mkdtemp()) / "notes.md"
aloud, answers = [], [False, True]


def need(*_):
    if not answers.pop(0):
        raise PermissionError


bot = Fake(say=aloud.append, desktop=Fake(need=need))
j.Assistant.remember(bot, "My physics exam\nis on 4 January")
assert "physics exam is on 4 January" in j.NOTES.read_text("utf-8") and len(aloud) == 1
try:
    j.Assistant.forget(bot, "physics")
    raise AssertionError("forgot without a yes")
except PermissionError:
    assert "physics" in j.NOTES.read_text("utf-8")
j.Assistant.forget(bot, "physics")
assert j.NOTES.read_text("utf-8") == "" and "No note" in j.Assistant.forget(bot, " ")

# holding Ctrl+Alt needs no "Ultron"; the same words without it are ignored
for called, wanted in ((time.time() + 2, ["open my notes"]), (0, [])):
    got = []
    bot = Fake(answer=None, called=called, busy=False, awake_until=0, hush=lambda: None, request=got.append)
    j.Assistant.heard(bot, "open my notes")
    assert got == wanted, got
assert j.sentences("The talk by Prof. A. Rao is at noon. Go") == (["The talk by Prof. A. Rao is at noon."], "Go")
# a damaged voice file still gives a voice, and no setting breaks the sound
import timbre

assert timbre.clean({"depth": 99, "speaker": "nobody", "metal": "x"}) == dict(timbre.PRESETS["Heavier"], depth=10)
tone = np.sin(np.arange(24000) / 20)
for edge in (0, 1):
    out, rate = timbre.shape(tone, 24000, timbre.clean({n: v[edge] for n, v in timbre.LIMITS.items()}))
    assert np.isfinite(out).all() and 0.8 < np.abs(out).max() < 0.9 and 15000 < rate <= 24000
assert j.covers((-8, -8, 1928, 1016), (0, 0, 1920, 1008)) and not j.covers((1920, 0, 3840, 1080), (0, 0, 1920, 1008))
assert not j.is_echo("stop", "I will stop there") and not j.is_echo("what do you mean by the first one", "You have two deadlines. The first one is due on Friday, and by the way, what a week.")
assert all(j.wake_command(f"{w}, open Firefox") == "open Firefox" for w in ("Eltron", "Hey Altron", "Eultron", "Hey, Healtron"))
assert not any(j.wake_command(s) for s in ("The electron moves left", "Ultra wide monitors are nice", "Walton is calling", "Turn on the light", "A neutron star is dense", "Open the patron page", "I went alone to the shop"))
assert j.wake_command("Healtron") == "" and j.wake_command("Heyltron, open Firefox") == "open Firefox"
for text, name in {"switch to Opus": "opus", "Use sonnet please.": "sonnet", "can you change your model to Haiku?": "haiku", "Fable.": "fable",
                   "switch to opus 5.6": "opus", "switch to Firefox": None, "open the haiku I wrote": None, "write me a sonnet": None,
                   "use the haiku I wrote yesterday in the email": None}.items():
    assert j.model_name(text) == name, (text, j.model_name(text))
assert j.WHICH.match("Which model are you using?") and j.WHICH.match("switch models")
print("rules: passed")

assert j.clauses("Good evening! Ultron here. Hi") == ["Good evening! Ultron here.", "Hi"]
if "--quick" in sys.argv:
    sys.exit()

# a simulated conversation in real time: speech recognition is real, the speakers, the mic and Claude are not
import queue
import threading

from comtypes import CoInitialize
from comtypes.client import CreateObject


def spoken(line, volume=0.5):
    CoInitialize()
    stream, voice = CreateObject("SAPI.SpMemoryStream"), CreateObject("SAPI.SpVoice")
    stream.Format.Type = 18  # 16 kHz, 16 bit, mono
    voice.AudioOutputStream = stream
    voice.Speak(line)
    return np.frombuffer(bytes(stream.GetData()), np.int16).astype("float32") / 32768 * volume


class SilentSpeaker:
    def __init__(self, rate, **_):
        self.rate = rate

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def write(self, data):
        time.sleep(len(data) / self.rate)

    def abort(self):
        pass


j.sd.OutputStream = SilentSpeaker
j.Assistant._listen = lambda self: None
bot = j.Assistant(lambda kind, value: None)
bot.say("Ready.")
stop = time.time() + 90  # the voice takes a while to load
while bot.speaking and time.time() < stop:
    time.sleep(0.2)
bot.awake_until = 0
asked = []
bot.request = lambda text: asked.append((time.time(), text))
sound = queue.Queue()
j.full_speed()
ears = j.load_ears()
j.transcribe(ears, spoken("warm up"))
threading.Thread(target=bot._conversation, args=(ears, j.ThreadPoolExecutor(1), sound), daemon=True).start()
hiss = np.random.default_rng(1)


def hear(samples, then=0.0):
    samples = np.concatenate([samples, np.zeros(int(then * j.RATE), "float32")])
    for i in range(0, len(samples) - j.BLOCK, j.BLOCK):
        time.sleep(j.BLOCK / j.RATE)
        sound.put(((samples[i:i + j.BLOCK] + hiss.normal(0, 0.002, j.BLOCK)).astype("float32"), bot.speaking, time.time()))


def wait_for(check, seconds=10):
    stop = time.time() + seconds
    while not check() and time.time() < stop:
        hear(np.zeros(j.BLOCK * 2, "float32"))
    return check()


hear(spoken("I think the match starts at seven tonight."), 3)
assert not asked, asked  # talk that is not for Ultron goes nowhere

command = spoken("Hey Ultron, open Calculator.")
hear(command)
ended = time.time()
assert wait_for(lambda: asked) and "calculator" in asked[0][1].lower(), asked
print(f"command understood {asked[0][0] - ended:.1f}s after the last word: {asked[0][1]}")

line = "You have two deadlines this week. The first one is your physics assignment, and it is due on Friday evening."
bot.say(line)
wait_for(lambda: bot.said and bot.unsaid < len(j.clauses(line)), 15)
hear(spoken("The first one is your physics assignment", 0.12), 2.5)
assert len(asked) == 1 and bot.speech <= 1, "answered its own echo"
print("own echo ignored")

bot.say(line + " " + line)
time.sleep(3)
cut = {}


def watch():
    start, speech = time.time(), bot.speech
    while time.time() - start < 8 and "words" not in cut:
        if bot.waiting:
            cut.setdefault("silent", time.time() - start)
        if bot.speech != speech:
            cut["words"] = time.time() - start
        time.sleep(0.01)


threading.Thread(target=watch, daemon=True).start()
cut_in = spoken("Wait, please open my downloads folder instead.", 0.12)
hear(cut_in[np.argmax(np.abs(cut_in) > 0.005):])
assert wait_for(lambda: len(asked) == 2), "could not be interrupted"
assert "downloads" in asked[1][1].lower() and wait_for(lambda: not bot.speaking, 3)
print(f"interrupted by: {asked[1][1]} (silent after {cut['silent']:.1f}s, gave up its sentence after {cut['words']:.1f}s)")
print("conversation: passed", flush=True)
os._exit(0)  # the listening thread never ends by itself
