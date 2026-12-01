"""Optional Linux hotkeys. X11 observes only configured key states.
Wayland registers actions through the desktop portal, never via raw input.
Neither backend requires root or logs keyboard input.
"""
import asyncio
import os
import queue
import threading
import uuid

import config_manager


def backend_name():
    if not os.sys.platform.startswith("linux"):
        return None
    session = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if session == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
        return "wayland" if os.environ.get("DBUS_SESSION_BUS_ADDRESS") else None
    if os.environ.get("DISPLAY"):
        return "x11"
    return None


def parse_binding(spec, language="en"):
    parts = config_manager.keybind_to_tk(spec, language)[1:-1].split("-")
    mods = {"Control": "CTRL", "Alt": "ALT", "Shift": "SHIFT"}
    return tuple(mods[p] for p in parts[:-1]), parts[-1]


def portal_trigger(binding):
    modifiers, key = binding
    return "+".join((*modifiers, key))


class LinuxHotkeyManager:
    def __init__(self):
        self._bindings = {}
        self._actions = queue.Queue()
        self._thread = None
        self._stop = threading.Event()
        self._active = threading.Event()
        self._ready = threading.Event()
        self.error = None

    @property
    def supported(self):
        return backend_name() is not None

    @property
    def active(self):
        return self._active.is_set()

    def set_bindings(self, bindings, language="en"):
        parsed = {action: parse_binding(spec, language) for action, spec in bindings.items()}
        if parsed != self._bindings:
            self.stop()
            self._bindings = parsed

    def start(self):
        backend = backend_name()
        if not backend:
            return False
        if self._thread and self._thread.is_alive():
            return self.active
        self._stop = threading.Event()
        self._active.clear()
        self._ready.clear()
        self.error = None
        self._thread = threading.Thread(
            target=self._run, args=(backend, self._stop), daemon=True,
            name="EthanLinuxHotkeys")
        self._thread.start()
        # Wayland consent may take minutes; never wait for it on the Tk thread.
        if backend == "x11":
            self._ready.wait(1.0)
        return self.active

    def stop(self):
        self._stop.set()
        self._active.clear()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        if not self._thread or not self._thread.is_alive():
            self._thread = None
        while not self._actions.empty():
            try:
                self._actions.get_nowait()
            except queue.Empty:
                break

    def poll_actions(self, limit=20):
        actions = []
        for _ in range(limit):
            try:
                actions.append(self._actions.get_nowait())
            except queue.Empty:
                break
        return actions

    def _run(self, backend, stop):
        try:
            if backend == "x11":
                self._x11(stop)
            else:
                asyncio.run(self._wayland(stop))
        except Exception as exc:
            self.error = str(exc)
            print("[Keybinds] Linux global shortcuts unavailable:", exc)
        finally:
            self._active.clear()
            self._ready.set()

    def _x11(self, stop):
        from Xlib import XK, display
        connection = display.Display()
        try:
            def code(key):
                sym = XK.string_to_keysym(key)
                return connection.keysym_to_keycode(sym) if sym else 0

            mods = {
                "CTRL": {code("Control_L"), code("Control_R")},
                "SHIFT": {code("Shift_L"), code("Shift_R")},
                "ALT": {code("Alt_L"), code("Alt_R"), code("Meta_L"), code("Meta_R")},
                "LOGO": {code("Super_L"), code("Super_R")},
            }
            bindings = {action: (frozenset(mod), code(key))
                        for action, (mod, key) in self._bindings.items()}
            if any(not k for _, k in bindings.values()):
                raise ValueError("A configured key is absent from the X11 keyboard map")

            def down(keys, key):
                return bool(key and keys[key // 8] & (1 << (key % 8)))

            def pressed_codes():
                keys = connection.query_keymap()
                held = {k for _, k in bindings.values() if down(keys, k)}
                modifiers = frozenset(name for name, codes in mods.items()
                                      if any(down(keys, k) for k in codes))
                return held, modifiers

            previous, _ = pressed_codes()
            if stop.is_set():
                return
            self._active.set()
            self._ready.set()
            while not stop.wait(0.008):
                held, modifiers = pressed_codes()
                for action, (required, key) in bindings.items():
                    if key in held - previous and modifiers == required:
                        self._actions.put(action)
                previous = held
        finally:
            connection.close()

    async def _wayland(self, stop):
        from dbus_next import Message, MessageType, Variant
        from dbus_next.aio import MessageBus

        destination = "org.freedesktop.portal.Desktop"
        desktop = "/org/freedesktop/portal/desktop"
        interface = destination.replace(".Desktop", ".GlobalShortcuts")
        bus = None
        session = None
        active = set()
        pending = {}

        async def cancellable(awaitable, timeout=120):
            task = asyncio.ensure_future(awaitable)
            deadline = asyncio.get_running_loop().time() + timeout
            try:
                while not task.done():
                    if stop.is_set():
                        raise asyncio.CancelledError()
                    if asyncio.get_running_loop().time() >= deadline:
                        raise TimeoutError("Desktop shortcut portal timed out")
                    await asyncio.wait((task,), timeout=0.1)
                return task.result()
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

        async def call(path, iface, member, signature="", body=None):
            reply = await cancellable(bus.call(Message(
                destination=destination, path=path, interface=iface,
                member=member, signature=signature, body=body or [])), 15)
            if reply.message_type == MessageType.ERROR:
                raise RuntimeError(reply.error_name + ": " + str(reply.body))
            return reply.body

        def receive(message):
            if message.message_type != MessageType.SIGNAL:
                return
            if message.interface == "org.freedesktop.portal.Request" and message.member == "Response":
                future = pending.get(message.path)
                if future is not None and not future.done():
                    future.set_result(message.body)
            elif message.path == desktop and message.interface == interface:
                if len(message.body) >= 2 and message.body[0] == session:
                    action = message.body[1]
                    if message.member == "Activated" and action in self._bindings and action not in active:
                        active.add(action)
                        if self.active and not stop.is_set():
                            self._actions.put(action)
                    elif message.member == "Deactivated":
                        active.discard(action)
            elif message.interface == "org.freedesktop.portal.Session" and message.member == "Closed":
                if message.path == session:
                    stop.set()

        async def request(member, signature, body, options):
            token = "ethan_" + uuid.uuid4().hex
            options["handle_token"] = Variant("s", token)
            sender = bus.unique_name[1:].replace(".", "_")
            path = desktop + "/request/" + sender + "/" + token
            future = asyncio.get_running_loop().create_future()
            pending[path] = future
            try:
                returned = await call(desktop, interface, member, signature, body + [options])
                if returned != [path]:
                    raise RuntimeError("Unexpected portal request path")
                code, results = await cancellable(future)
                if code != 0:
                    raise RuntimeError("Desktop shortcut permission denied or cancelled")
                return results
            finally:
                pending.pop(path, None)

        try:
            bus = await cancellable(MessageBus().connect(), 10)
            bus.add_message_handler(receive)
            # Subscribe before issuing requests so immediate responses aren't lost.
            for iface in ("org.freedesktop.portal.Request", interface, "org.freedesktop.portal.Session"):
                reply = await cancellable(bus.call(Message(
                    destination="org.freedesktop.DBus", path="/org/freedesktop/DBus",
                    interface="org.freedesktop.DBus", member="AddMatch",
                    signature="s", body=["type='signal',sender='" + destination + "',interface='" + iface + "'"])), 10)
                if reply.message_type == MessageType.ERROR:
                    raise RuntimeError("Unable to subscribe to desktop portal")
            results = await request("CreateSession", "a{sv}", [], {
                "session_handle_token": Variant("s", "ethan_" + uuid.uuid4().hex)})
            session = results["session_handle"].value
            names = {"toggle_topmost": "Toggle always on top", "cycle_mode": "Switch layout",
                     "open_settings": "Open Ethan settings", "toggle_lns": "Toggle long notes"}
            shortcuts = [[action, {"description": Variant("s", names.get(action, action)),
                                  "preferred_trigger": Variant("s", portal_trigger(binding))}]
                         for action, binding in self._bindings.items()]
            result = await request("BindShortcuts", "oa(sa{sv})sa{sv}", [session, shortcuts, ""], {})
            bound = result.get("shortcuts")
            if bound is None or not bound.value:
                raise RuntimeError("No global shortcuts were granted")
            if {item[0] for item in bound.value} != set(self._bindings):
                raise RuntimeError("Not all requested global shortcuts were granted")
            if not stop.is_set():
                self._active.set()
            self._ready.set()
            while not stop.is_set() and bus.connected:
                await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            pass
        finally:
            if bus:
                if session:
                    try:
                        await asyncio.wait_for(bus.call(Message(
                            destination=destination, path=session,
                            interface="org.freedesktop.portal.Session", member="Close")), 0.5)
                    except Exception:
                        pass
                bus.disconnect()
