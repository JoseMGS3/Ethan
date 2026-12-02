"""Opt-in, isolated graphical/package smoke test (no real game or network)."""
import os
from pathlib import Path
import sys
import tempfile

import config_manager


def prepare():
    folder = tempfile.TemporaryDirectory(prefix="ethan-smoke-")
    base = Path(folder.name)
    config_manager.get_config_dir = lambda: base / "config"
    for key in ("ETHAN_ETTERNA_SAVE_DIR", "ETHAN_ETTERNA_THEMES_DIR",
                "ETHAN_ETTERNA_SONGS_DIR", "ETHAN_ETTERNA_ADDITIONAL_SONGS_DIR",
                "XDC1_BIN_PATH"):
        os.environ.pop(key, None)
    game = base / "Etterna"
    (game / "Save").mkdir(parents=True)
    for screen in ("ScreenSelectMusic decorations", "ScreenGameplay overlay"):
        path = game / "Themes" / "SmokeTheme" / "BGAnimations" / screen
        path.mkdir(parents=True)
        (path / "default.lua").write_text("local t = Def.ActorFrame {}\nreturn t\n", encoding="utf-8")
    songs = game / "Songs" / "Pack" / "Song"
    songs.mkdir(parents=True)
    (songs / "chart.sm").write_text("// test path only\n", encoding="utf-8")
    config_manager.save_config({
        "etterna_root": str(game), "check_updates_on_startup": False,
        "language": "en", "debug_mode": False, "difficulty_engine": "XDC1",
    })
    return folder


def run(app):
    import tkinter as tk
    from tkinter import messagebox
    import bridge_installer
    import nomenclature_manager
    import dan_image_renderer
    import xdc1_adapter

    root = app["root"]
    errors = []
    root.report_callback_exception = lambda typ, value, tb: errors.append(str(value))

    def all_widgets(widget):
        for child in widget.winfo_children():
            yield child
            yield from all_widgets(child)

    def button(win, text):
        for child in all_widgets(win):
            if isinstance(child, tk.Button) and child.cget("text") == text:
                return child
        raise AssertionError("Missing button: " + text)

    try:
        root.update()
        assert root.title() == "Ethan"
        # Exercise the real Tcl/Tk image, not a mock, in both packages.
        from graph_fast import FastGraph
        import numpy as np
        scratch = tk.Canvas(root)
        probe = FastGraph(scratch, 30, 40)
        try:
            probe.set_data([0, 1000, 2000], [1, 3, 2])
            for position in (0, 50, 900, 200, 2000, 0):
                probe.update_position(position)
                actual = np.array([[probe._tk_photo.get(x, y) for x in range(40)]
                                   for y in range(30)], dtype=np.uint8)
                np.testing.assert_array_equal(actual, probe._composite_rgb)
            probe.set_color("#00ffd5")
            probe.update_position(900)
            actual = np.array([[probe._tk_photo.get(x, y) for x in range(40)]
                               for y in range(30)], dtype=np.uint8)
            np.testing.assert_array_equal(actual, probe._composite_rgb)
        finally:
            probe.destroy()
            scratch.destroy()
        if sys.platform.startswith("linux"):
            from linux_hotkeys import LinuxHotkeyManager
            manager = LinuxHotkeyManager()
            manager.set_bindings({"cycle_mode": "F8"})
            if os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
                assert manager.start(), manager.error
                manager.stop()
        for _ in range(3):
            app["cycle_mode"]()
            root.update()
        app["toggle_always_on_top"]()
        root.update()
        app["open_settings"]()
        root.update()
        win = app["_settings_window"]
        assert win.winfo_exists()
        button(win, "Skins").invoke()
        root.update()
        check = next(w for w in all_widgets(win)
                     if isinstance(w, tk.Checkbutton) and w.cget("text") == "Show Dan images")
        check.invoke()
        root.update()
        for dp, label in ((10.5, "Mid-10th"), (13.37, "Mid-Gamma")):
            asset = nomenclature_manager.image_asset_path(dp, "Default", label)
            assert asset is not None, label
            if getattr(sys, "frozen", False):
                assert asset.resolve().is_relative_to(Path(sys._MEIPASS).resolve()), asset
            assert dan_image_renderer.load_dan_image(asset, 42, master=win) is not None
        button(win, "Bridges").invoke()
        root.update()
        assert str(button(win, "Install / Repair bridges").cget("state")) == "normal"
        # Avoid modal test dialogs; invoke the real install button and callback.
        messagebox.askyesno = lambda *args, **kwargs: True
        messagebox.showinfo = lambda *args, **kwargs: None
        messagebox.showerror = lambda *args, **kwargs: errors.append(str(args))
        button(win, "Install / Repair bridges").invoke()
        root.update()
        game = app["ETTERNA_ROOT"]
        assert not bridge_installer.plan(game, "SmokeTheme")
        assert str(button(win, "Install / Repair bridges").cget("state")) == "disabled"
        assert app["resolve_step_file"]("/Songs/Pack/Song/chart.sm").is_file()
        assert xdc1_adapter.resolve_xdc1_binary().is_file()
        result = xdc1_adapter.analyze_notes([(i % 4, i * 120, -1) for i in range(120)])
        assert result
        button(win, "Cancel").invoke()
        root.update()
        if errors:
            raise AssertionError("Tk callback errors: " + "; ".join(errors))
        print("Ethan graphical smoke test passed", flush=True)
    finally:
        root.destroy()
