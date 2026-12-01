"""Classic Win32 console for the windowed executable. Never detach a borrowed console."""
import ctypes
import os
import sys
import threading

_owned = False
_stream = None
_previous = None


class _ConsoleStream:
    """Keep in-flight writes safe when the main thread detaches the console."""
    def __init__(self, stream):
        self.stream = stream
        self.lock = threading.Lock()

    def write(self, value):
        with self.lock:
            if self.stream is not None:
                try:
                    return self.stream.write(value)
                except (OSError, ValueError, UnicodeError):
                    pass
            return len(value)

    def flush(self):
        with self.lock:
            if self.stream is not None:
                try:
                    self.stream.flush()
                except (OSError, ValueError):
                    pass

    def close(self):
        with self.lock:
            if self.stream is not None:
                try:
                    self.stream.close()
                finally:
                    self.stream = None

    def isatty(self):
        return True

    @property
    def encoding(self):
        return "utf-8"


def set_visible(value, log_path=None):
    global _owned, _stream, _previous
    if os.name != "nt":
        if sys.platform.startswith("linux"):
            import linux_debug_terminal
            linux_debug_terminal.set_visible(value, log_path)
        return
    from ctypes import wintypes
    kernel = ctypes.windll.kernel32
    kernel.GetConsoleWindow.restype = wintypes.HWND
    if not value:
        if _owned:
            if _stream is not None:
                sys.stdout, sys.stderr = _previous
                try:
                    _stream.close()
                except OSError:
                    pass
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
        _stream = _ConsoleStream(open("CONOUT$", "w", encoding="utf-8", buffering=1))
        sys.stdout = sys.stderr = _stream
    except Exception:
        set_visible(False)
        raise
