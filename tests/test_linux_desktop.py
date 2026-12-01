import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import linux_hotkeys as hotkeys
import linux_debug_terminal as terminal


class DesktopUnitTests(unittest.TestCase):
    def test_portal_trigger(self):
        self.assertEqual(hotkeys.portal_trigger(hotkeys.parse_binding("Ctrl+Shift+Q")),
                         "CTRL+SHIFT+q")
        self.assertEqual(hotkeys.portal_trigger(hotkeys.parse_binding("F1")), "F1")

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux backend")
    def test_wayland_never_falls_back_to_x11(self):
        with patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":99",
                                    "DBUS_SESSION_BUS_ADDRESS": ""}):
            self.assertIsNone(hotkeys.backend_name())

    def test_terminal_uses_argument_list_and_only_own_process(self):
        def which(name):
            return "/usr/bin/" + name if name in ("xterm", "tail") else None
        with patch.object(terminal.shutil, "which", side_effect=which):
            command = terminal.command_for_terminal("/tmp/dir with spaces/debug.log")
            self.assertEqual(command[-1], "/tmp/dir with spaces/debug.log")
            self.assertEqual(command[0], "/usr/bin/xterm")
        with patch.object(terminal, "_process", None), \
             patch.object(terminal, "command_for_terminal", return_value=["xterm"]), \
             patch.object(terminal.subprocess, "Popen") as popen:
            popen.return_value.poll.return_value = None
            terminal.set_visible(True, "/tmp/debug.log")
            terminal.set_visible(True, "/tmp/debug.log")
            popen.assert_called_once()
            terminal.set_visible(False)
            popen.return_value.terminate.assert_called_once()


@unittest.skipUnless(sys.platform.startswith("linux") and os.environ.get("DISPLAY"),
                     "Requires an X11 display (CI: Xvfb)")
class X11IntegrationTests(unittest.TestCase):
    def test_shortcuts_with_other_window_and_no_repeat(self):
        from Xlib import X, XK, display
        from Xlib.ext import xtest
        manager = hotkeys.LinuxHotkeyManager()
        connection = display.Display()
        self.addCleanup(connection.close)
        window = connection.screen().root.create_window(
            10, 10, 100, 100, 0, connection.screen().root_depth,
            X.InputOutput, X.CopyFromParent, event_mask=X.KeyPressMask)
        window.map()
        window.set_input_focus(X.RevertToParent, X.CurrentTime)
        connection.sync()
        with patch.dict(os.environ, {"XDG_SESSION_TYPE": "x11", "WAYLAND_DISPLAY": ""}):
            manager.set_bindings({"cycle_mode": "F8", "toggle_lns": "Ctrl+Q"})
            self.addCleanup(manager.stop)
            self.assertTrue(manager.start(), manager.error)
            def key(name, event):
                xtest.fake_input(connection, event, connection.keysym_to_keycode(XK.string_to_keysym(name)))
                connection.sync()
                time.sleep(0.08)
            key("F8", X.KeyPress)
            time.sleep(0.2)
            self.assertEqual(manager.poll_actions(), ["cycle_mode"])
            self.assertTrue(connection.pending_events() > 0, "Focused window still receives key")
            key("F8", X.KeyRelease)
            key("q", X.KeyPress)
            key("q", X.KeyRelease)
            self.assertEqual(manager.poll_actions(), [])
            key("Control_L", X.KeyPress)
            key("q", X.KeyPress)
            key("q", X.KeyRelease)
            key("Control_L", X.KeyRelease)
            self.assertEqual(manager.poll_actions(), ["toggle_lns"])
            manager.stop()
            self.assertFalse(manager.active)


if __name__ == "__main__":
    unittest.main()
