"""Keep the Windows look; choose an installed font and native Tk DPI on Linux."""
import math
import os
import tkinter.font as tkfont


def scale_override(default):
    try:
        value = float(os.environ.get("DANIEL_FONT_SCALE", default))
        return value if math.isfinite(value) and value > 0 else default
    except ValueError:
        return default


def linux_font_settings(root):
    # Tk's scaling is pixels per point. Ethan layouts are in pixels, so
    # compensate point sizes to retain the same physical canvas proportions.
    scaling = float(root.tk.call("tk", "scaling"))
    scale = scale_override(1.0 / max(0.5, min(scaling, 4.0)))
    family = tkfont.nametofont("TkDefaultFont", root=root).actual("family")
    return family, scale
