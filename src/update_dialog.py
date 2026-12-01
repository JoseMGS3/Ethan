"""Native Windows update dialog with a custom Download button."""
import ctypes
import os
from tkinter import messagebox


def ask_download(parent, title, message, download, cancel):
    if os.name == "nt":
        try:
            return _native_dialog(parent, title, message, download, cancel)
        except (OSError, AttributeError):
            pass
    # Older common-controls versions can lack TaskDialogIndirect.
    return messagebox.askyesno(title, message, parent=parent)


def _native_dialog(parent, title, message, download, cancel):
    from ctypes import wintypes as w

    class Button(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("id", ctypes.c_int), ("text", w.LPCWSTR)]

    class Config(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("cbSize", w.UINT), ("hwndParent", w.HWND), ("hInstance", w.HINSTANCE),
            ("dwFlags", w.DWORD), ("dwCommonButtons", w.DWORD),
            ("pszWindowTitle", w.LPCWSTR), ("mainIcon", ctypes.c_void_p),
            ("pszMainInstruction", w.LPCWSTR), ("pszContent", w.LPCWSTR),
            ("cButtons", w.UINT), ("pButtons", ctypes.POINTER(Button)),
            ("nDefaultButton", ctypes.c_int), ("cRadioButtons", w.UINT),
            ("pRadioButtons", ctypes.POINTER(Button)), ("nDefaultRadioButton", ctypes.c_int),
            ("pszVerificationText", w.LPCWSTR), ("pszExpandedInformation", w.LPCWSTR),
            ("pszExpandedControlText", w.LPCWSTR), ("pszCollapsedControlText", w.LPCWSTR),
            ("footerIcon", ctypes.c_void_p), ("pszFooter", w.LPCWSTR),
            ("pfCallback", ctypes.c_void_p), ("lpCallbackData", ctypes.c_ssize_t),
            ("cxWidth", w.UINT),
        ]

    buttons = (Button * 2)(Button(100, download), Button(2, cancel))
    config = Config()
    config.cbSize = ctypes.sizeof(config)
    ancestor = ctypes.windll.user32.GetAncestor
    ancestor.argtypes = [w.HWND, w.UINT]
    ancestor.restype = w.HWND
    config.hwndParent = ancestor(parent.winfo_id(), 2)
    config.dwFlags = 0x8  # allow cancellation using Esc or window close
    config.pszWindowTitle = title
    config.pszMainInstruction = title
    config.pszContent = message
    config.cButtons = len(buttons)
    config.pButtons = buttons
    config.nDefaultButton = 2
    selected = ctypes.c_int()
    fn = ctypes.windll.comctl32.TaskDialogIndirect
    fn.argtypes = [ctypes.POINTER(Config), ctypes.POINTER(ctypes.c_int),
                   ctypes.c_void_p, ctypes.c_void_p]
    fn.restype = ctypes.c_long
    if fn(ctypes.byref(config), ctypes.byref(selected), None, None) != 0:
        raise OSError("TaskDialogIndirect failed")
    return selected.value == 100
