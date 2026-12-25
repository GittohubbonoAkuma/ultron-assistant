"""Ultron's orb beside the mouse: what he hears, does and says, on top of every program. Clicks go through it."""
import ctypes
import logging
import os
import time
from ctypes import wintypes

import numpy as np
from PIL import Image, ImageDraw, ImageFont

user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
P, H = ctypes.c_void_p, wintypes.HANDLE
for func, back, args in (
        (user32.CreateWindowExW, H, [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD] + [ctypes.c_int] * 4 + [H, H, H, P]),
        (user32.UpdateLayeredWindow, wintypes.BOOL, [H, H, P, P, H, P, wintypes.DWORD, P, wintypes.DWORD]),
        (user32.SetWindowPos, wintypes.BOOL, [H, H] + [ctypes.c_int] * 4 + [wintypes.UINT]),
        (user32.ShowWindow, wintypes.BOOL, [H, ctypes.c_int]), (user32.SetWindowDisplayAffinity, wintypes.BOOL, [H, wintypes.DWORD]),
        (user32.MonitorFromPoint, H, [wintypes.POINT, wintypes.DWORD]), (user32.GetMonitorInfoW, wintypes.BOOL, [H, P]),
        (gdi32.CreateCompatibleDC, H, [H]), (gdi32.CreateDIBSection, H, [H, P, wintypes.UINT, P, H, wintypes.DWORD]),
        (gdi32.SelectObject, H, [H, H]), (gdi32.DeleteObject, wintypes.BOOL, [H]), (gdi32.DeleteDC, wintypes.BOOL, [H])):
    func.restype, func.argtypes = back, args

WIDTH, HEIGHT, ORB = 380, 150, 54  # at 100% scaling
RED, PALE = np.array([255, 70, 52.0]), np.array([255, 214, 196.0])


class Info(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def sphere(count=240):
    """Points spread evenly over a ball."""
    i = np.arange(count) + 0.5
    up, turn = 1 - 2 * i / count, np.pi * (1 + 5 ** 0.5) * i
    flat = np.sqrt(1 - up ** 2)
    return np.stack([flat * np.cos(turn), up, flat * np.sin(turn)])


BALL = sphere()


def draw_orb(size, now, mode, level, cache={}):
    """The ball as (height, width, 4) red, green, blue, alpha, 0 to 255, colours already multiplied by alpha."""
    middle = size / 2
    if size not in cache:
        y, x = np.mgrid[:size, :size] + 0.5
        away = np.hypot(x - middle, y - middle) / middle
        cache[size] = away, np.clip((0.97 - away) * 8, 0, 1) * 0.62, (0.35 * np.exp(-(away / 0.6) ** 2))[..., None] * RED
    away, dark, red = cache[size]  # the dark ball behind makes it show on white pages too
    light = np.exp(-(away / (0.16 + 0.2 * level)) ** 2)[..., None] * PALE + red
    turn = now * {"working": 3.2, "speaking": 1.3}.get(mode, 0.6)
    px, py, pz = BALL
    px, pz = px * np.cos(turn) + pz * np.sin(turn), pz * np.cos(turn) - px * np.sin(turn)
    py, pz = py * 0.94 - pz * 0.34, pz * 0.94 + py * 0.34
    far = middle * 0.74 * (1 + level * 0.22 * np.sin(BALL[1] * 9 + now * 11))
    col, row = (middle + px * far).astype(int), (middle + py * far).astype(int)
    bright = (0.18 + 0.82 * (pz + 1) / 2)[:, None] ** 1.6
    dots, wide = bright * (RED * 0.8 + PALE * 0.35 * bright), max(1, round(size / 50))
    for dx in range(wide):
        for dy in range(wide):
            np.add.at(light, (np.clip(row + dy, 0, size - 1), np.clip(col + dx, 0, size - 1)), dots)
    light = np.minimum(light, 255)
    return np.dstack([light, np.maximum(dark * 255, light.max(axis=2))])


def draw_words(scale, words, label, left):
    """The bubble and the label under the ball, same format. `left` = the ball is on the right."""
    image = Image.new("RGBA", (round(WIDTH * scale), round(HEIGHT * scale)))
    pen, px = ImageDraw.Draw(image), lambda v: round(v * scale)
    font = ImageFont.truetype("bahnschrift.ttf", px(14))
    small = ImageFont.truetype("bahnschrift.ttf", px(11.5))
    if words:
        lines = [""]
        for word in words.split():
            longer = (lines[-1] + " " + word).strip()
            if font.getlength(longer) > px(WIDTH - ORB - 48) and lines[-1]:
                lines.append(word)
            else:
                lines[-1] = longer
        if len(lines) > 5:
            lines = lines[:5]
            lines[-1] += "..."
        wide, high = max(font.getlength(line) for line in lines) + px(24), px(18) * len(lines) + px(16)
        x = image.width - px(ORB + 12) - wide if left else px(ORB + 12)
        y = max(0, px(ORB / 2) - min(high / 2, px(ORB / 2)))
        tip = (x + wide, 1) if left else (x, -1)
        middle = y + min(high / 2, px(ORB / 2))
        pen.polygon([(tip[0], middle - px(6)), (tip[0] + tip[1] * px(8), middle), (tip[0], middle + px(6))], fill=(255, 84, 70, 255))
        pen.rounded_rectangle((x, y, x + wide, y + high), px(5), fill=(16, 14, 16, 238), outline=(255, 84, 70, 255), width=max(1, px(1.2)))
        for i, line in enumerate(lines):
            pen.text((x + px(12), y + px(8) + i * px(18)), line, font=font, fill=(245, 238, 236, 255))
    if label:
        wide = small.getlength(label) + px(16)
        x = min(max(px(ORB / 2) - wide / 2, 0), px(ORB))
        x = image.width - x - wide if left else x
        # below the bubble's corner, so a long label never runs into the words
        pen.rounded_rectangle((x, px(ORB + 4), x + wide, px(ORB + 23)), px(4), fill=(16, 14, 16, 238), outline=(150, 46, 38, 255))
        pen.text((x + px(8), px(ORB + 7)), label, font=small, fill=(255, 170, 158, 255))
    out = np.asarray(image, "float64").copy()
    out[..., :3] *= out[..., 3:] / 255
    return out[..., [2, 1, 0, 3]].astype("uint8")  # blue first, as Windows wants it


def frame(scale, now, mode, words, label, level, left, cache={}):
    """The whole picture as blue, green, red, alpha bytes. The words are drawn once, only the ball is new each time."""
    key = scale, words, label, left
    if key not in cache:
        cache.clear()
        cache[key] = draw_words(*key)
    out, size = cache[key], round(ORB * scale)
    (out[:size, -size:] if left else out[:size, :size])[:] = draw_orb(size, now, mode, level)[..., [2, 1, 0, 3]]
    return out


class Orb:
    def __init__(self, look):
        self.look = look  # look() -> (mode, words, label, loudness)

    def run(self):
        try:
            self._run()
        except Exception:
            logging.exception("orb")  # Ultron works without it

    def _run(self):
        # layered, see-through for clicks, on top, no taskbar button, never takes the keyboard
        hwnd = user32.CreateWindowExW(0x80000 | 0x20 | 0x8 | 0x80 | 0x8000000, "Static", "Ultron orb", 0x80000000, 0, 0, 1, 1, None, None, None, None)
        if "ULTRON_SHOW_ORB" not in os.environ:  # set only to photograph it for a check
            user32.SetWindowDisplayAffinity(hwnd, 0x11)  # left out of screenshots, so it never hides what the user points at
        message, seen, level, shown, painted, place, spot = wintypes.MSG(), 0.0, 0.0, False, 0, None, None
        last, scale, left = ("idle", "", ""), 1, False
        while True:
            while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                user32.DispatchMessageW(ctypes.byref(message))
            now = time.perf_counter()
            paint = now - painted > 0.05  # drawing 20 times a second is enough; moving is cheap and happens far more often
            if paint:
                painted = now
                mode, words, label, loud = self.look()
                seen = min(1, seen + 0.34) if mode != "idle" else max(0, seen - 0.15)
                last = (mode, words, label) if mode != "idle" else last  # keeps its last look while it fades
                level += (loud - level) * 0.5
            if seen == 0:
                if shown:
                    user32.ShowWindow(hwnd, 0)
                shown, place = False, None
                time.sleep(0.1)
                continue
            mouse = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(mouse))
            if spot != (mouse.x, mouse.y) or place is None:
                spot = mouse.x, mouse.y
                monitor, info, dpi = user32.MonitorFromPoint(mouse, 2), Info(ctypes.sizeof(Info)), wintypes.UINT(96)
                user32.GetMonitorInfoW(monitor, ctypes.byref(info))
                ctypes.windll.shcore.GetDpiForMonitor(H(monitor), 0, ctypes.byref(dpi), ctypes.byref(wintypes.UINT()))
                before, scale = (scale, left), dpi.value / 96
                wide, high, gap = round(WIDTH * scale), round(HEIGHT * scale), round(14 * scale)
                left = mouse.x + gap + wide > info.all.right
                paint |= before != (scale, left)
                place = mouse.x - gap - wide if left else mouse.x + gap, min(mouse.y + gap, info.all.bottom - high)
                user32.SetWindowPos(hwnd, H(-1), *place, 0, 0, 0x11)  # also stays above the dock and other floating windows
            if paint:
                self._paint(hwnd, frame(scale, now % 1000, *last, level, left), place, seen)
            if not shown:
                user32.ShowWindow(hwnd, 8)  # without taking the keyboard
            shown = True
            time.sleep(0.008)

    def _paint(self, hwnd, picture, place, seen):
        high, wide = picture.shape[:2]
        header = (ctypes.c_byte * 40)()
        ctypes.memmove(header, np.array([40, wide, -high, 1 | 32 << 16, 0, 0, 0, 0, 0, 0], "<i4").tobytes(), 40)
        bits, dc = P(), gdi32.CreateCompatibleDC(None)
        bitmap = gdi32.CreateDIBSection(dc, header, 0, ctypes.byref(bits), None, 0)
        try:
            data = picture.tobytes()
            ctypes.memmove(bits, data, len(data))
            before = gdi32.SelectObject(dc, bitmap)
            blend = (ctypes.c_ubyte * 4)(0, 0, int(255 * seen), 1)
            user32.UpdateLayeredWindow(hwnd, None, ctypes.byref(wintypes.POINT(*map(int, place))), ctypes.byref(wintypes.SIZE(wide, high)),
                                       dc, ctypes.byref(wintypes.POINT(0, 0)), 0, blend, 2)
            gdi32.SelectObject(dc, before)
        finally:
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(dc)
