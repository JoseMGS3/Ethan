"""Display debug.log in a native terminal without terminating Ethan.

A small child cat process lives only while Ethan holds its stdin pipe.
GNU tail follows the log and exits when that child exits. This also works
with terminal servers (GNOME), without killing their shared process.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys

_process = None
_lifetime = None


def _clean_environment():
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        if "LD_LIBRARY_PATH_ORIG" in env:
            env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env


def command_for_terminal(path, lifetime_pid=None):
    tail = shutil.which("tail")
    if not tail:
        return None
    command = [tail, "-n", "200", "-F"]
    if lifetime_pid is not None:
        command += ["--pid=" + str(lifetime_pid), "--sleep-interval=0.2"]
    command += ["--", str(Path(path).resolve())]
    options = [
        ("xterm", ["-T", "Ethan - Debug", "-e"]),
        ("konsole", ["--nofork", "-p", "tabtitle=Ethan - Debug", "-e"]),
        ("xfce4-terminal", ["--disable-server", "--title=Ethan - Debug", "-x"]),
        ("kitty", ["--title", "Ethan - Debug"]),
        ("alacritty", ["--title", "Ethan - Debug", "-e"]),
        ("gnome-terminal", ["--wait", "--title=Ethan - Debug", "--"]),
    ]
    for name, args in options:
        program = shutil.which(name)
        if program:
            return [program, *args, *command]
    return None


def _stop_lifetime():
    global _lifetime
    if _lifetime is not None:
        if _lifetime.stdin is not None:
            _lifetime.stdin.close()
        try:
            _lifetime.wait(timeout=0.3)
        except subprocess.TimeoutExpired:
            _lifetime.terminate()
        _lifetime = None


def set_visible(value, log_path=None):
    global _process, _lifetime
    if not value:
        _stop_lifetime()
        # tail exits when the lifetime child exits; do not kill shared terminal
        # servers or unrelated terminals. A hold-open profile may retain a window.
        if _process is not None:
            _process.poll()
        _process = None
        return
    if _process is not None and _process.poll() is None:
        return
    _stop_lifetime()
    command = command_for_terminal(log_path) if log_path else None
    cat = shutil.which("cat")
    if not command or not cat:
        return
    env = _clean_environment()
    _lifetime = subprocess.Popen([cat], env=env, stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        command = command_for_terminal(log_path, _lifetime.pid)
        if command:
            _process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        start_new_session=True)
        else:
            _stop_lifetime()
    except BaseException:
        _stop_lifetime()
        raise
