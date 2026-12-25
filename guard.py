"""Brings the Windows taskbar back when Ultron ends, however it ends. Started by jarvis.py with its process id."""
import ctypes
import sys

SYNCHRONIZE, FOREVER, SHOW = 0x100000, 0xFFFFFFFF, 8
user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
kernel32.OpenProcess.restype = user32.FindWindowW.restype = ctypes.c_void_p
user32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
user32.FindWindowExW.restype = ctypes.c_void_p
kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]

if len(sys.argv) > 1:
    process = kernel32.OpenProcess(SYNCHRONIZE, False, int(sys.argv[1]))
    if process:
        kernel32.WaitForSingleObject(process, FOREVER)
user32.ShowWindow(user32.FindWindowW("Shell_TrayWnd", None), SHOW)
other = None  # the taskbars of the other monitors
while other := user32.FindWindowExW(None, other, "Shell_SecondaryTrayWnd", None):
    user32.ShowWindow(other, SHOW)
