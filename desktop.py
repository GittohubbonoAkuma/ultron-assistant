"""What Ultron can do on this PC, and which actions need the user's yes first.

Every risky action goes through ask() here, in code, so text in an email or a
web page can never talk the model past it.
"""
import base64
import ctypes
import difflib
import io
import json
import math
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

ctypes.windll.shcore.SetProcessDpiAwareness(2)  # real pixels, before any UI library loads

import pyautogui
import pywintypes
import uiautomation as auto
import win32api
import win32con
import win32gui
import win32process
from PIL import ImageGrab
from win32com.shell import shell

HOME = Path.home()
SITES = Path(__file__).with_name("sites.json")  # sites that open without asking
MAIL = Path(__file__).with_name("webmail.txt")  # the address of your webmail; stays on this PC
WEBMAIL = MAIL.read_text("utf-8").strip() if MAIL.exists() else "https://mail.google.com"
KNOWN_SITES = [urlparse(WEBMAIL).hostname, "google.com", "youtube.com"]
BROWSERS = {"firefox": "firefox.exe", "chrome": "chrome.exe", "edge": "msedge.exe", "brave": "brave.exe", "opera": "opera.exe"}
NO_WINDOW = subprocess.CREATE_NO_WINDOW

RISKY = re.compile(
    r"\b(send|submit|post|publish|pay|buy|order|checkout|purchase|transfer|confirm|delete|remove|"
    r"discard|trash|empty|allow|approve|accept|agree|install|uninstall|download|subscribe|"
    r"unsubscribe|share|sign out|log ?out|reset|format|shut ?down|restart|run|execute|enable|"
    r"disable|turn off|turn on|save|ok|yes|continue)\b", re.I)
FOLDERS = {"downloads": "shell:Downloads", "documents": "shell:Personal", "desktop": "shell:Desktop",
           "pictures": "shell:My Pictures", "videos": "shell:My Video", "music": "shell:My Music"}
SAFE_KEYS = {"up", "down", "left", "right", "tab", "shift+tab", "esc", "escape", "pageup", "pagedown",
             "home", "end", "ctrl+a", "ctrl+c", "ctrl+f", "ctrl+t", "ctrl+l", "ctrl+tab",
             "ctrl+home", "ctrl+end", "alt+tab", "alt+left", "alt+right", "f5"}
SAFE_FILES = {".pdf", ".txt", ".md", ".csv", ".json", ".log", ".doc", ".docx", ".xls", ".xlsx", ".ppt",
              ".pptx", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".mp3", ".wav", ".m4a",
              ".mp4", ".mkv", ".mov", ".avi", ".epub"}
SKIP_DIRS = {"appdata", "node_modules", ".git", ".venv", "venv", "__pycache__", ".cache", "$recycle.bin"}
CLICKABLE = {"ButtonControl", "HyperlinkControl", "MenuItemControl", "TabItemControl", "CheckBoxControl",
             "RadioButtonControl", "ComboBoxControl", "EditControl", "ListItemControl", "TreeItemControl",
             "SplitButtonControl", "DataItemControl"}

PRESSABLE = {"ButtonControl", "SplitButtonControl", "HyperlinkControl", "MenuItemControl", "CheckBoxControl", "RadioButtonControl"}


# ---------- decisions (no side effects, covered by test.py) ----------

def risky_click(kind, name):
    """Buttons are checked whatever their length; links and rows only when short,
    so an email subject that happens to say 'order' does not need a yes to open."""
    name = (name or "").strip()
    if not name:
        return True  # cannot tell what it is
    if kind in {"ButtonControl", "MenuItemControl", "SplitButtonControl"} or len(name) <= 25:
        return bool(RISKY.search(name))
    return False


def known_site(url, sites):
    return (urlparse(url).hostname or "").lower().removeprefix("www.") in sites


def web_url(url):
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise ValueError("Only normal web addresses can be opened.")
    return url.replace('"', "%22").replace(" ", "%20")  # it becomes one quoted command-line argument


def typing_risk(text, kind):
    """Why this typing needs a yes, or None. On a button a space is a click, and a line break can send or run things."""
    if kind in PRESSABLE:
        return "A button or link is selected, so typing could press it."
    if any(ord(char) < 32 for char in text):
        return "It has line breaks or tabs, which can send or run things."
    return None


def normal_keys(keys):
    return "+".join(k.strip().lower() for k in keys.split("+"))


def file_needs_yes(path):
    path = Path(path)
    return not path.is_dir() and path.suffix.lower() not in SAFE_FILES


# ---------- the desktop ----------

RED = win32gui.CreateSolidBrush(win32api.RGB(255, 84, 70))  # kept here, as Windows needs it as long as rings exist


def ring(left, top, right, bottom, seconds=5):
    """A red frame on top of everything that lets clicks through."""
    def show():
        width, height = right - left, bottom - top
        look = win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_TOPMOST | \
            win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE
        kind = win32gui.WNDCLASS()
        kind.lpszClassName, kind.lpfnWndProc = "UltronRing", win32gui.DefWindowProc
        kind.hbrBackground = RED
        try:
            win32gui.RegisterClass(kind)
        except pywintypes.error:
            pass  # already registered by an earlier ring
        hwnd = win32gui.CreateWindowEx(look, "UltronRing", "", win32con.WS_POPUP, left, top, width, height, 0, 0, 0, None)
        frame = win32gui.CreateRoundRectRgn(0, 0, width, height, 24, 24)
        win32gui.CombineRgn(frame, frame, win32gui.CreateRoundRectRgn(6, 6, width - 6, height - 6, 16, 16), win32con.RGN_DIFF)
        win32gui.SetWindowRgn(hwnd, frame, True)
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
        for step in range(int(seconds * 20)):
            win32gui.SetLayeredWindowAttributes(hwnd, 0, 215 + round(40 * math.sin(step / 3)), win32con.LWA_ALPHA)
            win32gui.PumpWaitingMessages()
            time.sleep(0.05)
        win32gui.DestroyWindow(hwnd)

    threading.Thread(target=show, daemon=True).start()


class Desktop:
    """All methods run on one worker thread (Windows accessibility objects are tied to it)."""

    def __init__(self, ask):
        self.ask = ask  # ask(question, detail) -> bool, blocks until the user answers
        self.refs = {}
        self.shot_from, self.shot_scale = (0, 0), 1.0  # the corner and size of the last screenshot
        self.apps = None
        self.running = None

    def need(self, question, detail=""):
        if not self.ask(question, detail):
            raise PermissionError("The user said no, or did not answer. Do not try another way; ask what they want.")

    # --- windows ---

    def _windows(self):
        found = []

        def each(hwnd, _):
            pid = win32process.GetWindowThreadProcessId(hwnd)[1]
            # our own windows first: asking them for their title from here would freeze Ultron
            if pid == os.getpid() or not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowText(hwnd):
                return
            if win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
                return  # docks and floating bars, not programs
            cloaked = ctypes.c_int(0)
            ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
            if not cloaked.value and win32gui.GetClassName(hwnd) != "Progman":
                found.append(hwnd)

        win32gui.EnumWindows(each, None)
        return found  # front to back

    def _front(self):
        """Bring the front window that is not Ultron into focus and return it."""
        for hwnd in self._windows():
            if not win32gui.IsIconic(hwnd):
                self._focus(hwnd)
                return hwnd
        raise RuntimeError("No window is open.")

    def _focus(self, hwnd):
        if win32gui.GetForegroundWindow() == hwnd:
            return
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        for attempt in range(3):
            if attempt:  # Windows lets a program change the front window only after a key press; F24 does nothing in programs
                win32api.keybd_event(win32con.VK_F24, 0, 0, 0)
                win32api.keybd_event(win32con.VK_F24, 0, win32con.KEYEVENTF_KEYUP, 0)
            here = win32api.GetCurrentThreadId()
            there = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow() or hwnd)[0]
            joined = there != here and ctypes.windll.user32.AttachThreadInput(here, there, True)
            try:
                win32gui.BringWindowToTop(hwnd)
                win32gui.SetForegroundWindow(hwnd)
            except pywintypes.error:
                pass  # checked below
            finally:
                if joined:
                    ctypes.windll.user32.AttachThreadInput(here, there, False)
            time.sleep(0.3)
            if win32gui.GetForegroundWindow() == hwnd:
                return
        if win32gui.GetForegroundWindow() != hwnd:
            raise RuntimeError("Windows did not let that window come to the front. Ask the user to click it.")

    def list_windows(self):
        return "\n".join(win32gui.GetWindowText(h) for h in self._windows()) or "No windows are open."

    def focus_window(self, title):
        for hwnd in self._windows():
            if title.lower() in win32gui.GetWindowText(hwnd).lower():
                self._focus(hwnd)
                return "In front: " + win32gui.GetWindowText(hwnd)
        return "No open window matches. Open windows:\n" + self.list_windows()

    # --- seeing ---

    def read_window(self, whole_window=False):
        text = self._read(whole_window)
        if len(self.refs) < 3:  # apps built on a browser only describe themselves after being asked once
            time.sleep(1.5)
            text = self._read(whole_window)
        return text

    def _read(self, whole_window):
        hwnd = self._front()
        root = auto.ControlFromHandle(hwnd)
        if not whole_window:  # in a browser, read the page rather than the toolbars
            for control, _ in auto.WalkControl(root, maxDepth=12):
                if control.ControlTypeName == "DocumentControl" and not control.IsOffscreen:
                    root = control
                    break
        self.refs = {}
        lines, size, last, stop = [], 0, "", time.time() + 20
        for control, _ in auto.WalkControl(root, maxDepth=60):
            if size > 20000 or time.time() > stop:
                lines.append("(cut off here; scroll down and read again for more)")
                break
            kind, name = control.ControlTypeName, (control.Name or "").strip()
            if kind == "EditControl":
                if control.IsPassword:
                    name += " (password box: only the user may fill this in)"
                else:
                    try:
                        name += " = " + (control.GetValuePattern().Value or "")[:3000]
                    except Exception:
                        pass
            if not name or (name == last and kind not in CLICKABLE):
                continue
            last = name
            if kind in CLICKABLE:
                ref = len(self.refs) + 1
                self.refs[ref] = control
                line = f"[{ref}] {kind[:-7]}: {name}"
            else:
                line = name
            lines.append(line)
            size += len(line)
        return f"Window: {win32gui.GetWindowText(hwnd)}\n" + "\n".join(lines)

    def front_title(self):
        return next((win32gui.GetWindowText(h) for h in self._windows()), "none")[:150]

    def screenshot(self):
        self._front()
        mouse = win32api.GetCursorPos()
        left, top, right, bottom = win32api.GetMonitorInfo(win32api.MonitorFromPoint(mouse, 2))["Monitor"]
        image = ImageGrab.grab((left, top, right, bottom), all_screens=True)
        self.shot_from, self.shot_scale = (left, top), max(1.0, image.width / 1366)
        image = image.resize((round(image.width / self.shot_scale), round(image.height / self.shot_scale)))
        data = io.BytesIO()
        image.convert("RGB").save(data, "JPEG", quality=80)
        x, y = (round((m - o) / self.shot_scale) for m, o in zip(mouse, self.shot_from))
        return base64.b64encode(data.getvalue()).decode(), f"The mouse points at x={x}, y={y} in this picture."

    def _shot_point(self, x, y):
        return tuple(round(v * self.shot_scale) + o for v, o in zip((x, y), self.shot_from))

    # --- touching ---

    def _click(self, control, x, y, double):
        at_point = auto.ControlFromPoint(x, y)
        owner = win32process.GetWindowThreadProcessId(win32gui.GetAncestor(win32gui.WindowFromPoint((x, y)), win32con.GA_ROOT))[1]
        if at_point is None or owner == os.getpid():
            raise PermissionError("Ultron's own window is there. Its buttons are only for the user.")
        control = control or at_point
        kind, name = control.ControlTypeName, control.Name
        parent = control
        for _ in range(3):  # icons and text inside a button take the button's name
            parent = parent.GetParentControl()
            if parent is None:
                break
            if parent.ControlTypeName in {"ButtonControl", "HyperlinkControl", "MenuItemControl"} or not name:
                kind, name = parent.ControlTypeName, parent.Name or name
                control = parent
        if kind == "HyperlinkControl":
            self._check_link(control, name)
        if risky_click(kind, name):
            self.need(f"Can I click {name[:80] or 'this unnamed item'}?", name or f"Unnamed item at {x}, {y}")
        front = self._front()
        pyautogui.click(x, y, clicks=2 if double else 1)
        time.sleep(0.8)
        return f"Clicked {name or 'item'} in {win32gui.GetWindowText(front)}. Read the window again to see the result."

    def _check_link(self, control, name):
        try:
            target = control.GetValuePattern().Value or ""
        except Exception:
            target = ""
        if target.startswith(("http://", "https://")) and not known_site(target, self._sites()):
            self.need(f"Can I follow this link to {urlparse(target).hostname}?", f"{name}\n{target}")

    def click(self, ref, double=False):
        control = self.refs.get(ref)
        if control is None or not control.Exists(0, 0):
            return "That number is out of date. Read the window again."
        self._front()
        try:
            control.GetScrollItemPattern().ScrollIntoView()
            time.sleep(0.2)
        except Exception:
            pass
        box = control.BoundingRectangle
        if box.width() <= 0 or box.height() <= 0:
            return "That item is not visible. Scroll and read the window again."
        return self._click(control, box.xcenter(), box.ycenter(), double)

    def point_at(self, ref=None, x=None, y=None):
        """Shows the user where something is, without touching it."""
        control = self.refs.get(ref)
        if control is not None and control.Exists(0, 0):
            box = control.BoundingRectangle
            if box.width() <= 0 or box.height() <= 0:
                return "That item is not visible. Scroll and read the window again."
            ring(box.left - 10, box.top - 10, box.right + 10, box.bottom + 10)
        elif x is not None and y is not None:
            x, y = self._shot_point(x, y)
            ring(x - 45, y - 45, x + 45, y + 45)
        else:
            return "Give the number from the last read_window, or x and y from the last screenshot."
        return "A red ring is around it for a few seconds."

    def click_at(self, x, y, double=False):
        self._front()
        return self._click(None, *self._shot_point(x, y), double)

    def type_text(self, text):
        self._front()
        focused = auto.GetFocusedControl()
        if risk := typing_risk(text, focused.ControlTypeName if focused is not None else ""):
            self.need(f"Can I type this? {risk}", text)
            self._front()
            focused = auto.GetFocusedControl()
        if focused is not None and getattr(focused, "IsPassword", False):
            raise PermissionError("That is a password box. Ask the user to type it themselves.")
        for part in re.split(r"(\n)", text.replace("\r\n", "\n").replace("\r", "\n")):
            if part == "\n":
                pyautogui.press("enter")
            else:
                for char in part:
                    auto.SendUnicodeChar(char)
        return "Typed."

    def press_keys(self, keys):
        keys = normal_keys(keys)
        self._front()
        if keys not in SAFE_KEYS:
            self.need(f"Can I press {keys.replace('+', ' ')}?", keys)
            self._front()
        pyautogui.hotkey(*keys.split("+"))
        time.sleep(0.4)
        return f"Pressed {keys}."

    def scroll(self, direction):
        left, top, right, bottom = win32gui.GetWindowRect(self._front())
        pyautogui.moveTo((left + right) // 2, (top + bottom) // 2)
        pyautogui.scroll(-900 if direction == "down" else 900)
        time.sleep(0.4)
        return f"Scrolled {direction}."

    # --- opening ---

    def installed(self):
        if self.apps is None:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json"],
                capture_output=True, encoding="utf-8", timeout=30, creationflags=NO_WINDOW).stdout
            self.apps = {a["Name"]: a["AppID"] for a in json.loads(out)}
        return self.apps

    def open_folder(self, name):
        subprocess.Popen(["explorer.exe", FOLDERS[name]])

    def open_app(self, name):
        app = pick_app(name, self.installed())
        if app is None:
            close = difflib.get_close_matches(name, self.apps, 5, 0.4)
            self.apps = None  # it may have just been installed; look again next time
            return "No installed app has that name. Similar: " + (", ".join(close) or "none")
        if RISKY.search(app):
            self.need(f"Can I open {app}?", app)
        before = self._windows()
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + self.apps[app]])
        stop = time.time() + 15
        while time.time() < stop:
            time.sleep(0.3)
            now = self._windows()
            new = [h for h in now if h not in before]
            if new or (now and before and now[0] != before[0]):
                time.sleep(1)  # let it draw
                return f"Started {app}. In front now: {win32gui.GetWindowText(self._windows()[0])}"
        return f"Started {app}, but no new window appeared. It may still be loading, or it was already in front."

    def _sites(self):
        try:
            return json.loads(SITES.read_text("utf-8"))
        except FileNotFoundError:
            return KNOWN_SITES

    def open_url(self, url, browser="firefox"):
        url = web_url(url)
        sites = self._sites()
        if not known_site(url, sites):
            host = urlparse(url).hostname.lower().removeprefix("www.")
            self.need(f"Can I open {host}? I'll remember it.", url)
            SITES.write_text(json.dumps(sites + [host], indent=1), "utf-8")
        kind = "MozillaWindowClass" if browser == "firefox" else "Chrome_WidgetWin_1"
        titles = lambda: {h: win32gui.GetWindowText(h) for h in self._windows() if win32gui.GetClassName(h) == kind}
        before = titles()
        try:
            win32api.ShellExecute(0, "open", BROWSERS[browser], f'"{url}"', None, win32con.SW_SHOWNORMAL)
        except pywintypes.error:
            return f"{browser} is not installed."
        stop = time.time() + 5
        while time.time() < stop:  # with several browser windows open, find the one that got the page
            time.sleep(0.5)
            changed = [h for h, title in titles().items() if before.get(h) != title]
            if not changed and time.time() > stop - 1:  # same title as before: the browser uses its front window
                changed = list(titles())[:1]
            if changed:
                time.sleep(1.5)  # let the page load
                self._focus(changed[0])
                return f"Opened {url} in {browser}, and it is in front: {win32gui.GetWindowText(changed[0])}"
        return f"Opened {url} in {browser}. Read the window to check that it is the right one."

    def find_files(self, name="", kind="any", folder=None):
        if not name.strip() and not folder:
            return "Give words from the name, a folder, or both."
        start = shell.SHGetKnownFolderPath(getattr(shell, "FOLDERID_" + folder.capitalize())) if folder else HOME
        words, hits, stop = name.lower().split(), [], time.time() + 25
        for place, dirs, files in os.walk(start):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            names = (files if kind != "folder" else []) + (dirs if kind != "file" else [])
            for item in names:
                if all(w in item.lower() for w in words):
                    hits.append(os.path.join(place, item))
            if time.time() > stop:
                break
        late = " (stopped early, there may be more)" if time.time() > stop else ""

        def newest(path):
            try:
                return -os.path.getmtime(path)
            except OSError:
                return 0

        def line(path):
            return f"{path}  (changed {time.strftime('%d %b %Y %H:%M', time.localtime(-newest(path)))})"

        return "\n".join(map(line, sorted(hits, key=newest)[:30])) + late if hits else "Nothing found" + late

    def open_path(self, path, how="open"):
        path = Path(os.path.expandvars(path)).expanduser()
        if str(path).startswith("\\\\") or not path.exists():
            return "That file or folder is not on this PC."
        if how == "show_in_explorer":
            subprocess.Popen(f'explorer.exe /select,"{path}"')
        elif how == "vscode":
            code = shutil.which("code")
            if not code:
                return "VS Code's code command was not found."
            # Code.exe directly: the .cmd launcher would let cmd.exe interpret the file name
            subprocess.Popen([str(Path(code).parents[1] / "Code.exe"), str(path)])
        else:
            if file_needs_yes(path):
                self.need(f"Can I open {path.name}? This kind of file can run code.", str(path))
            os.startfile(path)
        time.sleep(1.5)
        return f"Opened {path}."

    def run_command(self, command, visible=False):
        self.need("Can I run this command?", command)
        if visible:
            encoded = base64.b64encode(command.encode("utf-16-le")).decode()
            subprocess.Popen(["powershell", "-NoExit", "-EncodedCommand", encoded],
                             cwd=HOME, creationflags=subprocess.CREATE_NEW_CONSOLE)
            return "Running in a new terminal window. Read the window to see the output."
        self.running = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", command], cwd=HOME,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, errors="replace", creationflags=NO_WINDOW)
        try:
            out = self.running.communicate(timeout=120)[0]
            return f"Exit code {self.running.returncode}\n{out[-10000:]}"
        except subprocess.TimeoutExpired:
            self.kill_command()
            return "Stopped: it took over two minutes. Use visible for long commands."
        finally:
            self.running = None

    def kill_command(self):
        running = self.running
        if running:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(running.pid)], capture_output=True, creationflags=NO_WINDOW)


ALIASES = {"vs code": "visual studio code", "vscode": "visual studio code", "explorer": "file explorer"}


def quick_steps(text, apps):
    """[(what, name), ...] for plain "open X" or "open X and Y" requests, which need no Claude; None for anything else."""
    match = re.match(r"(?:please |can you |could you )*(?:open|launch|start)(?: up)? (.+?)(?: please| for me)?[.!?]*$",
                     text.strip(), re.I)
    if not match:
        return None
    steps = []
    for part in re.split(r",? and |, ", match[1].lower()):
        part = re.sub(r"^(?:open |launch |start )?(?:the |my )?|(?: app| folder)$", "", part.strip())
        want = ALIASES.get(part, part)
        same = [a for a in apps if a.lower().replace(" ", "") == want.replace(" ", "")]
        within = [a for a in apps if re.search(rf"\b{re.escape(want)}\b", a.lower())]
        if part in FOLDERS:
            steps.append(("folder", part))
        elif re.fullmatch(r"(\w+ ){0,2}web ?mail", part):
            steps.append(("webmail", "your webmail"))
        elif same or len(within) == 1:  # only when there is no doubt which app is meant
            steps.append(("app", (same or within)[0]))
        else:
            return None
    return steps


def pick_app(name, apps):
    want = name.lower().strip()
    want = ALIASES.get(want, want)
    for test in (lambda n: n == want, lambda n: n.startswith(want), lambda n: want in n):
        hits = [n for n in apps if test(n.lower())]
        if hits:
            return min(hits, key=len)
    return None
