"""Plan and install Ethan actors in Etterna themes, including inherited screens.

Inspired by the structural pre-check / fallback strategy in
LeoBlackMT/osumania_map_analyser/bridges/install-bridge.ps1.
Ethan uses its own three actors and keeps gameplay scoped to ScreenGameplay.
"""
import configparser
import os
from pathlib import Path
import re
import tempfile

import etterna_paths

SCREENS = {
    "ScreenSelectMusic decorations": ("daniel_bridge.lua", "daniel_menu_bridge.lua"),
    "ScreenGameplay overlay": ("daniel_gameplay_bridge.lua",),
}


def bundled_dir():
    import sys
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "bridges"
    return Path(__file__).resolve().parent.parent / "bridges"


def _ini(path):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    if path.is_file():
        parser.read(path, encoding="utf-8-sig")
    return parser


def themes(root):
    root = Path(root)
    save_dir = etterna_paths.directory(root, "Save")
    themes_dir = etterna_paths.directory(root, "Themes")
    if not save_dir.is_dir() or not themes_dir.is_dir():
        raise ValueError("Etterna Save or Themes folder not found.")
    return sorted(p.name for p in themes_dir.iterdir()
                  if p.is_dir() and not p.name.startswith("_"))


def preferred_theme(root, names):
    try:
        name = _ini(etterna_paths.directory(root, "Save") / "Preferences.ini").get(
            "Options", "Theme", fallback="")
        for candidate in names:
            if candidate.casefold() == name.casefold():
                return candidate
    except (OSError, configparser.Error, UnicodeError):
        pass
    return next((n for n in names if n.casefold() == "rebirth"), names[0] if names else "")


def _screen(theme, screen):
    bg = theme / "BGAnimations"
    options = [bg / (screen + ".lua"), bg / screen / "default.lua"]
    present = [p for p in options if p.is_file()]
    if len(present) > 1:
        raise ValueError("Ambiguous screen: " + screen)
    return present[0] if present else None


def _inherited(themes_dir, theme, screen):
    visited = {theme.name.casefold()}
    current = theme
    while True:
        metrics = _ini(current / "metrics.ini")
        parent = metrics.get("Global", "FallbackTheme", fallback=None)
        if parent is None:
            base = metrics.get("Global", "IsBaseTheme", fallback="0").strip().lower()
            parent = "" if base in ("1", "true") else "_fallback"
        parent = parent.strip()
        if not parent or parent.casefold() in visited:
            return None
        if Path(parent).name != parent or parent in (".", ".."):
            raise ValueError("Invalid FallbackTheme")
        visited.add(parent.casefold())
        current = themes_dir / parent
        if not current.is_dir() or not current.resolve().is_relative_to(themes_dir.resolve()):
            return None
        found = _screen(current, screen)
        if found:
            return found


def _hook_pattern(name):
    return re.compile(r'''(?m)^[ \t]*t\s*\[\s*#t\s*\+\s*1\s*\]\s*=\s*LoadActor\s*\(\s*["']''' +
                      re.escape(name) + r'''["']\s*\)[ \t]*;?[ \t]*(?:--[^\r\n]*)?\r?$''')


def _inject(raw, names):
    # Restrict to an unambiguous final return t. Avoid rewriting unfamiliar Lua.
    missing = []
    for name in names:
        count = len(_hook_pattern(name).findall(raw))
        if count > 1:
            raise ValueError("Duplicate actor hook: " + name)
        if not count:
            if re.search(r'''LoadActor\s*\(\s*["']''' + re.escape(name) + r'''["']''', raw):
                raise ValueError("Unrecognized actor hook: " + name)
            missing.append(name)
    if not missing:
        return raw
    match = re.search(r"(?m)^([ \t]*)return[ \t]+t[ \t]*;?[ \t]*(?:--[^\r\n]*)?(?:\r?\n[ \t]*)*\Z", raw)
    if not match:
        raise ValueError("Unsupported Lua structure (expected final return t)")
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = "".join(match[1] + 't[#t+1] = LoadActor("' + name + '")' + nl
                    for name in missing)
    return raw[:match.start()] + lines + raw[match.start():]


def _same_actor(installed, bundled):
    """Git and Windows may use different newlines for identical Lua scripts."""
    return installed.replace(b"\r\n", b"\n") == bundled.replace(b"\r\n", b"\n")


def change_details(changes, root, theme):
    """Describe each planned change, without modifying or guessing its version."""
    base = etterna_paths.directory(root, "Themes").resolve() / theme
    actors = {actor for group in SCREENS.values() for actor in group}
    details = []
    for path in changes:
        if path.name in actors:
            reason = "outdated" if path.is_file() else "missing"
            display = path.name
        else:
            reason = "hook"
            display = path.relative_to(base).as_posix()
        details.append((display, reason))
    return details


def plan(root, name, source=None):
    """Return changed files only; never write during validation."""
    if name not in themes(root):
        raise ValueError("Select a valid theme.")
    directory = etterna_paths.directory(root, "Themes").resolve()
    theme = directory / name
    if theme.resolve().parent != directory.resolve():
        raise ValueError("Linked theme folders are not supported.")
    source = Path(source) if source is not None else bundled_dir()
    changes = {}
    for screen, actors in SCREENS.items():
        target = _screen(theme, screen)
        if target is not None and not target.resolve().is_relative_to(theme.resolve()):
            raise ValueError("Linked screen outside the selected theme.")
        if target is None:
            inherited = _inherited(directory, theme, screen)
            if inherited is None:
                raise ValueError("Missing screen or fallback: " + screen)
            if not inherited.resolve().is_relative_to(directory.resolve()):
                raise ValueError("Linked fallback screen outside Themes.")
            parent_text = inherited.read_bytes().decode("utf-8-sig")
            if any(actor in parent_text for actor in actors):
                raise ValueError("Fallback already loads Ethan actors; select its theme instead.")
            parent_path = "/Themes/" + inherited.relative_to(directory).as_posix()
            if any(c in parent_path for c in ('"', "\\", "\n", "\r")):
                raise ValueError("Unsupported fallback path")
            target = theme / "BGAnimations" / screen / "default.lua"
            raw = 'local t = Def.ActorFrame { LoadActor("' + parent_path + '") }\nreturn t\n'
        else:
            raw = target.read_bytes().decode("utf-8-sig")
        patched = _inject(raw, actors).encode("utf-8")
        if not target.is_file() or target.read_bytes() != patched:
            changes[target] = patched
        for actor in actors:
            path = target.parent / actor
            if not path.resolve().is_relative_to(theme.resolve()):
                raise ValueError("Linked actor outside the selected theme.")
            data = (source / actor).read_bytes()
            if not path.is_file() or not _same_actor(path.read_bytes(), data):
                changes[path] = data
    for path in changes:
        if not path.resolve().is_relative_to(theme.resolve()):
            raise ValueError("Linked paths outside the selected theme are not supported.")
    return changes


def _atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temporary = Path(temp.name)
        try:
            temp.write(data)
        except BaseException:
            temp.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def install(root, name, source=None):
    changes = plan(root, name, source)
    originals = {p: p.read_bytes() if p.exists() else None for p in changes}
    # Save all original files before modifying any theme file.
    for path, original in originals.items():
        if original is not None:
            backup = path.with_name(path.name + ".ethan-backup")
            counter = 1
            while backup.exists() and backup.read_bytes() != original:
                backup = path.with_name(path.name + ".ethan-backup." + str(counter))
                counter += 1
            if not backup.exists():
                with backup.open("xb") as stream:
                    stream.write(original)
    written = []
    try:
        for path, data in changes.items():
            _atomic_write(path, data)
            written.append(path)
    except OSError:
        for path in reversed(written):
            if originals[path] is None:
                path.unlink(missing_ok=True)
            else:
                _atomic_write(path, originals[path])
        raise
    return len(changes)
