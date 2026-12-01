"""Resolve Etterna's physical paths and its virtual Songs/ paths.

Portable installs retain the historical root/Save, root/Themes, root/Songs
layout. Linux users may explicitly point each directory to a separate mount
or user-data location without modifying the game installation.
"""
import os
from pathlib import Path

_OVERRIDES = {
    "Save": "ETHAN_ETTERNA_SAVE_DIR",
    "Themes": "ETHAN_ETTERNA_THEMES_DIR",
    "Songs": "ETHAN_ETTERNA_SONGS_DIR",
    "AdditionalSongs": "ETHAN_ETTERNA_ADDITIONAL_SONGS_DIR",
}


def directory(root, name):
    root = Path(root).expanduser()
    value = os.environ.get(_OVERRIDES.get(name, ""), "").strip() if os.name != "nt" else ""
    if value:
        override = Path(value).expanduser()
        return override if override.is_absolute() else root / override
    return root / name


def _case_path(base, parts):
    """Prefer exact names; tolerate only unambiguous case differences on Linux."""
    result = base
    for part in parts:
        candidate = result / part
        if os.name != "nt" and not candidate.exists() and result.is_dir():
            try:
                matches = [p for p in result.iterdir() if p.name.casefold() == part.casefold()]
                if len(matches) == 1:
                    candidate = matches[0]
            except OSError:
                pass
        result = candidate
    return result


def resolve(root, raw):
    if not raw:
        return None
    value = str(raw).strip().replace("\\", "/")
    if not value:
        return None
    direct = Path(value).expanduser()
    if direct.is_absolute() and direct.exists():
        return direct
    if root is None:
        return None
    parts = [p for p in value.split("/") if p and p != "."]
    if not parts or ".." in parts:
        return None
    first = next((name for name in _OVERRIDES if name.casefold() == parts[0].casefold()), None)
    if first:
        return _case_path(directory(root, first), parts[1:])
    return _case_path(Path(root).expanduser(), parts)
