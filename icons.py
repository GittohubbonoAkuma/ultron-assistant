"""Pictures of apps, files and windows, as data addresses for the screen."""
import base64
import ctypes
import functools
import io
import time
from ctypes import POINTER, byref, wintypes

import win32gui
import win32process
from comtypes import COMMETHOD, COMError, GUID, HRESULT, CoInitialize, IUnknown
from PIL import Image

kernel32 = ctypes.WinDLL("kernel32")
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetApplicationUserModelId.argtypes = [wintypes.HANDLE, POINTER(wintypes.UINT), wintypes.LPWSTR]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, POINTER(wintypes.DWORD)]
gdi32 = ctypes.WinDLL("gdi32")
gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]


PENDING = -2147483638  # Windows is still fetching the picture
MAIL = b'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect x="3" y="9" width="42" height="31" rx="5" fill="#c4261a"/>
<path d="M5 13l19 15 19-15" fill="none" stroke="#fff" stroke-width="3.4" stroke-linejoin="round"/></svg>'''


class Bitmap(ctypes.Structure):
    _fields_ = [("type", wintypes.LONG), ("width", wintypes.LONG), ("height", wintypes.LONG), ("row", wintypes.LONG),
                ("planes", wintypes.WORD), ("depth", wintypes.WORD), ("bits", ctypes.c_void_p)]


class ImageFactory(IUnknown):
    _iid_ = GUID("{bcc18b79-ba16-442f-80c4-8a59c30c463b}")
    _methods_ = [COMMETHOD([], HRESULT, "GetImage", (["in"], wintypes.SIZE, "size"), (["in"], ctypes.c_int, "flags"),
                           (["out"], POINTER(wintypes.HBITMAP), "bitmap"))]


@functools.lru_cache(400)
def picture(key, size=96):
    """key is a path or a shell: address. Returns a data address, or None if Windows has no picture for it."""
    if key == "mail":
        return "data:image/svg+xml;base64," + base64.b64encode(MAIL).decode()
    CoInitialize()
    try:
        factory = POINTER(ImageFactory)()
        ctypes.OleDLL("shell32").SHCreateItemFromParsingName(ctypes.c_wchar_p(key), None, byref(ImageFactory._iid_), byref(factory))
        for attempt in range(20):
            try:
                handle = factory.GetImage(wintypes.SIZE(size, size), 4)  # 4 = the icon, not a preview of the file
                break
            except COMError as error:
                if error.hresult != PENDING or attempt == 19:
                    return None
                time.sleep(0.1)
    except (OSError, ValueError, COMError):
        return None
    try:
        info = Bitmap()
        gdi32.GetObjectW(handle, ctypes.sizeof(info), byref(info))
        if not info.bits or info.depth != 32:
            return None
        data = ctypes.string_at(info.bits, info.row * info.height)
        image = Image.frombuffer("RGBA", (info.width, info.height), data, "raw", "BGRa", info.row, -1)
    finally:
        gdi32.DeleteObject(handle)
    out = io.BytesIO()
    image.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def window_key(hwnd):
    """Which picture belongs to an open window."""
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    if win32gui.GetClassName(hwnd) == "ApplicationFrameWindow":  # store apps sit inside a shared frame
        inner = win32gui.FindWindowEx(hwnd, 0, "Windows.UI.Core.CoreWindow", None)
        pid = win32process.GetWindowThreadProcessId(inner)[1] if inner else pid
    process = kernel32.OpenProcess(0x1000, False, pid)
    if not process:
        return ""
    try:
        size, name = wintypes.UINT(260), ctypes.create_unicode_buffer(260)
        if kernel32.GetApplicationUserModelId(process, byref(size), name) == 0:
            return "shell:AppsFolder\\" + name.value
        size, name = wintypes.DWORD(1024), ctypes.create_unicode_buffer(1024)
        return name.value if kernel32.QueryFullProcessImageNameW(process, 0, name, byref(size)) else ""
    finally:
        kernel32.CloseHandle(process)
