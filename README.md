# Ethan

Ethan is the renamed DanielEtterna app, a real-time difficulty calculator for 4K Etterna with Legacy and XDC1 engines. Supports .osu, .ssc and .sm files. (Note: .sm/.ssc charts using WARPS are not currently supported.)

**Ratings below Alpha Dan are enabled, but can be inaccurate.**

**[Original Website](https://thebagelofman.github.io/Daniel/)** · **[Original Daniel](https://github.com/TheBagelOfMan/Daniel)** · **[Releases (DanielEtterna repository)](https://github.com/JoseMGS3/DanielEtterna/releases)**

# Keybinds 

- Always on top: F1
- Switch layout: Tab
- Open settings: Q



## Linux native build (2.0-dev)

Install the build dependencies (Ubuntu/Debian example):

```bash
sudo apt install python3 python3-venv python3-tk g++
bash build_linux.sh
./dist/Ethan-linux
```

The build uses a virtual environment, compiles native XDC1 and packages all
three Lua bridges and Dan artwork. No Wine or old MSD binary is required.
The GitHub Actions package workflow builds Linux x86_64 on Ubuntu 22.04 and
Windows x64 and runs a source and standalone GUI smoke test on Linux under
Xvfb. Download the workflow artifacts (not a stable release) for testing.
Compatibility with older glibc versions, ARM and individual Wayland
compositors is not guaranteed.

Select the Etterna installation in General and install bridges in Bridges.
Portable installs use the normal Save, Themes and Songs directories. For
split Linux installations, specify physical paths before launching Ethan:

```bash
export ETHAN_ETTERNA_SAVE_DIR="$HOME/.etterna/Save"
export ETHAN_ETTERNA_THEMES_DIR="/path/to/writable/Themes"
export ETHAN_ETTERNA_SONGS_DIR="/path/to/Songs"
./dist/Ethan-linux
```

Only set overrides that match your actual Etterna installation.
ETHAN_ETTERNA_ADDITIONAL_SONGS_DIR optionally maps the virtual AdditionalSongs
directory. Real absolute chart paths are also accepted. These overrides are
process environment settings, not saved GUI fields; the selected root still
must exist. Do not run the app as root to modify read-only themes.

Linux uses desktop fonts and native Tk scaling. Global shortcuts are opt-in:
X11 polls only the configured keys and modifier states, without consuming
keystrokes; Wayland uses the XDG GlobalShortcuts portal (requires a compatible
desktop portal backend and user permission). The compositor may assign
different keys; check its shortcut configuration. If unavailable, Ethan falls
back to local shortcuts. No root or input-device permissions are required.
X11 polling can miss very short presses. Always-on-top depends on the window
manager/compositor. Debug mode opens an available terminal (xterm, Konsole,
XFCE Terminal, Kitty, Alacritty or GNOME Terminal) following debug.log; if no
terminal is installed the log remains available. Closing a terminal manually
does not stop Ethan; disabling debug stops the log follower, even with terminal servers. A terminal profile configured to hold after command exit may retain its window. Real Etterna gameplay and real Wayland desktop
integration still need verification.

## Name and settings compatibility

The application/window and new Windows executable are named **Ethan**.
The GitHub repository, Python entry point (`src/daniel_etterna.py`) and
Etterna bridge filenames retain their original names for compatibility.
Existing settings and custom assets remain at
`%LOCALAPPDATA%\\DanielEtterna\\` on Windows (or
`~/.daniel_etterna/` on Linux); there is no reset or migration required.
Existing `DanielEtterna.exe` builds remain separate from the new `Ethan.exe`.

## License

[MIT](LICENSE)

## Theme compatibility

Ethan is currently developed and tested with Rebirth theme.
Other themes may be compatible, but their `ScreenSelectMusic` and `ScreenGameplay` implementations can differ. The three Lua bridge actors must be loaded by the equivalent screens of the selected theme, and theme-specific rate/preview functions may require adaptation.


# How to build

1. Install requirements with pip:

```cmd
pip install -r requirements.txt
```

2. On `main`/1.1.1, `build_windows.bat` produces the historical `dist/DanielEtterna.exe`. On `2.0-dev`, it compiles and packages XDC1 (Visual Studio Build Tools C++ required) and produces **`dist/Ethan.exe`**. Enable **Settings > General > Debug mode** below Engine to open the native Windows console and write the diagnostic log from the regular executable without restarting. A separate console build (`build_debug_windows.bat`, `dist/Ethan-Debug.exe`) remains optional.

   If you prefer to build manually, run the following in the root.
   On `2.0-dev`, first run `build_xdc1.bat` to compile the new C++ engine:

```cmd
build_xdc1.bat
py scripts/prepare_reform_png.py
pyinstaller --clean --noconfirm --onefile --windowed --name Ethan --icon "src/icon.ico" --add-data "src/icon.ico;." --add-data "bridges;bridges" --add-data "src/nomenclatures/images;nomenclatures/images" --add-data "src/xdc1.exe;." src/daniel_etterna.py
```

   To keep the debug console, remove `--windowed`.

   **Troubleshooting missing rank badges:** place the assets under
   `%LOCALAPPDATA%\\DanielEtterna\\nomenclatures\\images\\` or rebuild
   the EXE with `build_windows.bat`. A previously compiled EXE does not
   automatically receive images uploaded to GitHub. Restart Options
   to refresh the Images sample.


# Installation and updates

In Settings > General choose your Etterna root, then open Bridges to select a
theme and Install / Repair. Close Etterna first and restart it afterwards.
The installer checks the selection and gameplay screen structures, supports
direct Lua files, directories and inherited screens, and backs up changed
files as .ethan-backup files. It does not modify parent themes or other actors.
Unknown Lua structures are rejected. The checker lists missing actors, installed actors that differ from the bundled versions, and missing actor hooks separately. CRLF/LF-only changes are ignored. The updated bridges include compatibility changes for other themes, so older manually installed Lua files may legitimately need repair. Theme compatibility still needs in-game
verification; installation success is not proof of runtime compatibility.
The fallback approach was inspired by [ManiaMapAnalyser's installer](https://github.com/LeoBlackMT/osumania_map_analyser/blob/67ac6a8ee64a79e854274365e323be8cd9291874/bridges/install-bridge.ps1).

General > Updates checks the latest stable GitHub release by default at
startup, or manually. It opens the release's assets page only after approval;
it never installs or downloads automatically. APP_VERSION in
src/update_checker.py must be bumped before publishing a new release.
Use the Debug mode checkbox to close the allocated console (closing a console
through Windows itself may terminate the attached application).
The manual bridge installation below remains available.

# INSTALATION

## 1. Lua Bridges

Ethan needs three Lua scripts (briges) to receive information from Etterna; these can be found on the `/bridges` folder:

```
daniel_bridge.lua
daniel_menu_bridge.lua
daniel_gameplay_bridge.lua
```

These files must be copied into the theme you are using in Etterna.

## 1.11 daniel_bridge.lua

```
Etterna\
└── Themes\
    └── [YOUR THEME]\
        └── BGAnimations\
            └── ScreenSelectMusic decorations\
                └── daniel_bridge.lua
```

## 1.12 daniel_menu_bridge.lua

```
Etterna\
└── Themes\
    └── [YOUR THEME]\
        └── BGAnimations\
            └── ScreenSelectMusic decorations\
                └── daniel_menu_bridge.lua
```

## 1.13 ScreenSelectMusic decorations\default.lua

With a text editor (ej. notepad), `open default.lua` file, located on:

```
Etterna\
└── Themes\
    └── [YOUR THEME]\
        └── BGAnimations\
            └── ScreenSelectMusic decorations\
                └── default.lua
```

Near the end of `default.lua`, next to the others `LoadActor` but BEFORE `return t`, paste this text:

```
t[#t+1] = LoadActor("daniel_bridge.lua")
t[#t+1] = LoadActor("daniel_menu_bridge.lua")
```

## 1.21 daniel_gameplay_bridge.lua

```
Etterna\
└── Themes\
    └── [YOUR THEME]\
        └── BGAnimations\
            └── ScreenGameplay overlay\
                └── daniel_gameplay_bridge.lua
```


## 1.22 ScreenGameplay overlay\default.lua


Same as step 1.13, paste:

```
t[#t+1] = LoadActor("daniel_gameplay_bridge.lua")
```


## 1.3 Final structure

```
Etterna
└── Themes
    └── [YOUR THEME]
        └── BGAnimations
            │
            ├── ScreenSelectMusic decorations
            │   ├── default.lua
            │   ├── daniel_bridge.lua
            │   └── daniel_menu_bridge.lua
            │
            └── ScreenGameplay overlay
                ├── default.lua
                └── daniel_gameplay_bridge.lua
```

After completing the steps above, restart Etterna.




# EXPLANATION

Ethan needs three Lua scripts (briges) to receive information from Etterna; these can be found on the `/bridges` folder:

```
daniel_bridge.lua
daniel_gameplay_bridge.lua
daniel_menu_bridge.lua
```

These files must be copied into the theme you are using in Etterna.


## 1. daniel_bridge.lua

It is responsible for sending information about the selected file to Ethan:

```
Song
Chart
Difficulty
Meter
Rate
.sm/.ssc/.osu file
Etterna MSD
Skillsets
```


## 2. daniel_menu_bridge.lua

This file provides the current position of the music while you're on the selection screen.

Allows the strain graph to advance while the preview is playing.


## 3. daniel_gameplay_bridge.lua

Responsible for sending the song's position during gameplay:

```
playing
music_seconds
rate
```

Thanks to this, the graph synchronizes with the song while you play.
