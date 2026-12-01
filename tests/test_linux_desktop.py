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
            self.assertEqual(command[-1], str(Path("/tmp/dir with spaces/debug.log").resolve()))
            self.assertEqual(command[0], "/usr/bin/xterm")
        with patch.object(terminal, "_process", None), \
             patch.object(terminal, "_lifetime", None), \
             patch.object(terminal.shutil, "which", return_value="/usr/bin/cat"), \
             patch.object(terminal, "command_for_terminal", return_value=["xterm"]), \
             patch.object(terminal.subprocess, "Popen") as popen:
            from unittest.mock import MagicMock
            lifetime, child = MagicMock(), MagicMock()
            child.poll.return_value = None
            popen.side_effect = [lifetime, child]
            terminal.set_visible(True, "/tmp/debug.log")
            terminal.set_visible(True, "/tmp/debug.log")
            self.assertEqual(popen.call_count, 2)
            terminal.set_visible(False)
            lifetime.stdin.close.assert_called_once()
            child.terminate.assert_not_called()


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


@unittest.skipUnless(sys.platform.startswith("linux") and os.environ.get("DBUS_SESSION_BUS_ADDRESS")
                     and os.environ.get("ETHAN_PORTAL_TEST") == "1",
                     "Requires an isolated D-Bus session (CI)")
class PortalIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_consent_activation_deactivation_and_session_close(self):
        import asyncio
        from dbus_next import Message, MessageType, Variant
        from dbus_next.aio import MessageBus

        desktop = "/org/freedesktop/portal/desktop"
        service = "org.freedesktop.portal.Desktop"
        iface = "org.freedesktop.portal.GlobalShortcuts"
        bus = await MessageBus().connect()
        await bus.request_name(service)
        state = {}
        manager = hotkeys.LinuxHotkeyManager()
        closed = asyncio.Event()

        def handle(msg):
            if msg.message_type != MessageType.METHOD_CALL:
                return
            if msg.interface == "org.freedesktop.portal.Session" and msg.member == "Close":
                closed.set()
                return Message.new_method_return(msg)
            if msg.interface != iface:
                return
            opts = msg.body[-1]
            sender = msg.sender[1:].replace(".", "_")
            request = desktop + "/request/" + sender + "/" + opts["handle_token"].value
            if msg.member == "CreateSession":
                session = desktop + "/session/" + sender + "/" + opts["session_handle_token"].value
                state["session"] = session
                results = {"session_handle": Variant("s", session)}
            elif msg.member == "BindShortcuts":
                state["shortcuts"] = msg.body[1]
                results = {"shortcuts": Variant("a(sa{sv})", msg.body[1])}
            else:
                return
            # Deliver the response before returning the method reply: exercises
            # the race-free AddMatch-before-request subscription.
            bus.send(Message.new_signal(request, "org.freedesktop.portal.Request",
                                        "Response", "ua{sv}", [0, results]))
            return Message.new_method_return(msg, "o", [request])

        async def eventually(predicate):
            for _ in range(150):
                if predicate():
                    return
                await asyncio.sleep(0.02)
            self.fail("Portal operation timed out: " + str(manager.error))

        def emit(member):
            bus.send(Message.new_signal(desktop, iface, member, "osta{sv}",
                                        [state["session"], "cycle_mode", 123, {}]))

        bus.add_message_handler(handle)
        try:
            with patch.dict(os.environ, {"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-test"}):
                manager.set_bindings({"cycle_mode": "F8"})
                manager.start()
                await eventually(lambda: manager.active)
                self.assertEqual(state["shortcuts"][0][1]["preferred_trigger"].value, "F8")
                emit("Activated")
                emit("Activated")
                await asyncio.sleep(0.15)
                self.assertEqual(manager.poll_actions(), ["cycle_mode"])
                emit("Deactivated")
                emit("Activated")
                await asyncio.sleep(0.15)
                self.assertEqual(manager.poll_actions(), ["cycle_mode"])
                await asyncio.to_thread(manager.stop)
                await eventually(closed.is_set)
                self.assertFalse(manager.active)
        finally:
            await asyncio.to_thread(manager.stop)
            bus.disconnect()


@unittest.skipUnless(sys.platform.startswith("linux") and os.environ.get("DISPLAY")
                     and os.environ.get("ETHAN_PORTAL_TEST") == "1",
                     "Requires isolated X11 display")
class TerminalIntegrationTests(unittest.TestCase):
    def test_real_xterm_and_log_lifetime(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "debug.log"
            log.write_text("Ethan debug test\n")
            try:
                terminal.set_visible(True, log)
                child = terminal._process
                self.assertIsNotNone(child)
                time.sleep(0.3)
                self.assertIsNone(child.poll())
                terminal.set_visible(False)
                self.assertEqual(child.wait(timeout=5), 0)
            finally:
                terminal.set_visible(False)


if __name__ == "__main__":
    unittest.main()
