"""Classic Win32 console for the windowed executable. Never detach a borrowed console."""
import ctypes
import os
import sys

_owned = False
_stream = None
_previous = None


def set_visible(value):
    global _owned, _stream, _previous
    if os.name != "nt":
        return
    from ctypes import wintypes
    kernel = ctypes.windll.kernel32
    kernel.GetConsoleWindow.restype = wintypes.HWND
    if not value:
        if _owned:
            if _stream is not None:
                sys.stdout, sys.stderr = _previous
                _stream.close()
            kernel.FreeConsole()
            _owned, _stream, _previous = False, None, None
        return
    if _owned or kernel.GetConsoleWindow():
        return
    if not kernel.AllocConsole():
        raise OSError("AllocConsole failed")
    _owned = True
    try:
        kernel.SetConsoleTitleW("Ethan - Debug")
        kernel.SetConsoleOutputCP(65001)
        # A console close event terminates attached processes on Windows.
        # Disable the classic console close menu; use Settings to detach.
        user = ctypes.windll.user32
        user.GetSystemMenu.argtypes = [wintypes.HWND, wintypes.BOOL]
        user.GetSystemMenu.restype = wintypes.HMENU
        user.DeleteMenu.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
        hwnd = kernel.GetConsoleWindow()
        if hwnd:
            menu = user.GetSystemMenu(hwnd, False)
            if menu:
                user.DeleteMenu(menu, 0xF060, 0)
                user.DrawMenuBar(hwnd)
        _previous = (sys.stdout, sys.stderr)
        _stream = open("CONOUT$", "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = _stream
    except Exception:
        set_visible(False)
        raise
