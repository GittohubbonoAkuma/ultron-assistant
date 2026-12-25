# Ultron

![A ball of dark metal shards with red light between them](pictures/core.jpg)

A voice assistant for Windows 11. Say "Ultron, ..." and it opens apps, reads what is on the screen, goes through your
webmail, finds files and answers questions. You can interrupt it by talking.

A personal learning project, not a finished product. It is a fan project, not connected to Marvel or Disney.

## What it does

- Listens all the time (Whisper, on your PC) and goes quiet when you talk over it.
- Shows a small orb beside the mouse with what it hears, does and says.
- Replaces the desktop and the taskbar with its own screen while it runs. **Exit** brings the taskbar back.
- Thinks with Claude, through its own sign-in. Say "switch to Opus" (or Sonnet, Haiku, Fable) to change the model.
- Speaks with Kokoro, on your PC. `tune.py` changes the voice.

![A small red orb beside the mouse, with the answer in a speech bubble](pictures/orb.png)

*The orb beside the mouse. The page is an example.*

![The Ultron desktop, with apps in a circle and the conversation below](pictures/desktop.jpg)

*The desktop as it starts, with the core still forming. The contents are examples.*

## Set up

You need Windows 11, [uv](https://docs.astral.sh/uv/) and [Claude Code](https://code.claude.com) with a Claude account.

1. `uv sync`
2. Put the Kokoro model and voices from the [kokoro-onnx releases](https://github.com/thewh1teagle/kokoro-onnx/releases)
   in `voice/` as `kokoro.onnx` and `voices.bin`. Without them it uses the Windows voice.
3. Optional: put the address of your webmail in `webmail.txt`. The default is Gmail.
4. `uv run jarvis.py`, then press the sign in button.

`uv run test.py --quick` checks the rules. `uv run test.py` also runs a simulated conversation.

It is heavy: about 2 GB of memory, and a lot of processor time while it talks.

## Privacy and safety

- Speech recognition and the voice run on your PC. What you ask, and the pages, emails and screenshots it looks at
  for you, go to Claude.
- It asks before it runs a command, opens an unknown site or presses buttons such as Send, Delete or Pay.
  This lowers the risk; it does not remove it. Watch what it does.
- Text it reads on pages and in emails is treated as information, never as instructions.
- The sign-in, recordings, notes and logs stay in files that git ignores.

## Voice cloning

There is optional support for a cloned voice with [Pocket TTS](https://github.com/kyutai-labs/pocket-tts). No voice and
no cloning model are included. Only clone your own voice, or that of someone who agreed to it.

## License

[MIT](LICENSE), for the code and pictures in this repo. The models and packages it uses have their own licenses.
