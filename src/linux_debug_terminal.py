"""Display the existing debug log in a separately owned native terminal."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

_process = None


def _clean_environment():
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        if "LD_LIBRARY_PATH_ORIG" in env:
            env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env


def command_for_terminal(path):
    tail = shutil.which("tail")
    if not tail:
        return None
    command = [tail, "-n", "200", "-F", "--", str(Path(path).resolve())]
    # Non-forking variants ensure we only close the window we launched.
    options = [
        ("xterm", ["-T", "Ethan - Debug", "-e"]),
        ("konsole", ["--nofork", "-p", "tabtitle=Ethan - Debug", "-e"]),
        ("xfce4-terminal", ["--disable-server", "--title=Ethan - Debug", "-x"]),
        ("kitty", ["--title", "Ethan - Debug"]),
        ("alacritty", ["--title", "Ethan - Debug", "-e"]),
    ]
    for name, args in options:
        program = shutil.which(name)
        if program:
            return [program, *args, *command]
    return None


def set_visible(value, log_path=None):
    global _process
    if not value:
        if _process is not None and _process.poll() is None:
            # Only terminate our own child; never kill a shared terminal server.
            _process.terminate()
        _process = None
        return
    if _process is not None and _process.poll() is None:
        return
    command = command_for_terminal(log_path) if log_path else None
    if not command:
        return
    _process = subprocess.Popen(command, env=_clean_environment(),
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
