# Ethan (DanielEtterna 2.0)

Ethan (formerly DanielEtterna), is a real-time difficulty calculator for 4K Etterna . Supports .osu, .ssc and .sm files.
**Ratings below Alpha Dan are enabled, but can be inaccurate.**

**[Original Daniel](https://github.com/TheBagelOfMan/Daniel)** · **[Releases](https://github.com/JoseMGS3/Ethan/releases)**

# Keybinds 

- Always on top: F1
- Switch layout: Tab
- Open settings: Q
- Toggle LN (XDC1 only): N


## Linux build from source

1. Install the required build dependencies (Ubuntu/Debian):

```bash
sudo apt update
sudo apt install git python3 python3-venv python3-tk g++
```

2. Clone the repository:

```bash
git clone https://github.com/JoseMGS3/Ethan.git
cd Ethan
```

3. Build and launch Ethan:

```bash
bash build_linux.sh
./dist/Ethan-linux
```

For installations with separate data directories, the following optional environment variables are supported:

| Environment variable | Purpose |
|---|---|
| `ETHAN_ETTERNA_SAVE_DIR` | Save directory |
| `ETHAN_ETTERNA_THEMES_DIR` | Themes directory |
| `ETHAN_ETTERNA_SONGS_DIR` | Songs directory |
| `ETHAN_ETTERNA_ADDITIONAL_SONGS_DIR` | Additional songs directory |

Example:

```bash
export ETHAN_ETTERNA_SAVE_DIR="$HOME/.etterna/Save"
export ETHAN_ETTERNA_THEMES_DIR="/path/to/Themes"
export ETHAN_ETTERNA_SONGS_DIR="/path/to/Songs"

./Ethan-linux
```

Only set overrides that match your actual Etterna installation. The selected root directory must still exist.

Do not run Ethan as root to modify read-only themes.

### Desktop compatibility

| Feature | X11 | Wayland |
|---|---|---|
| Application interface | Supported | Through XWayland |
| Local hotkeys | Supported | Supported |
| Global hotkeys | X11 keyboard polling | XDG GlobalShortcuts portal |
| Always on top | Window manager dependent | Compositor dependent |

Global hotkeys are optional and do not require root or input-device permissions.

- **X11:** polls configured keys and modifiers without consuming keystrokes. Very short key presses may be missed.
- **Wayland:** requires a compatible XDG GlobalShortcuts portal and user authorization.
- If global shortcuts are unavailable, Ethan falls back to local hotkeys.

### Debugging

Enable **Debug mode** in Settings or launch Ethan with:

```bash
./Ethan-linux --debug
```


## License

[MIT](LICENSE)

## Theme compatibility

Ethan is currently developed and tested with Rebirth theme.
Other themes may be compatible, but their `ScreenSelectMusic` and `ScreenGameplay` implementations can differ. The three Lua bridge actors must be loaded by the equivalent screens of the selected theme, and theme-specific rate/preview functions may require adaptation.


# How to build (Windows)

### Requirements

- Python 3 with pip and Tkinter.
- Git.
- Visual Studio Build Tools 2022 or 2026.
- Desktop development with C++ workload.

### Build from source

1. Clone the repository:

```cmd
git clone https://github.com/JoseMGS3/Ethan.git
cd Ethan
```

2. Run the build script:

```cmd
build_windows.bat
```

The resulting executable will be located at:

```text
dist/Ethan.exe
```

### Debug build

To build Ethan with a dedicated console:

```cmd
build_debug_windows.bat
```

- The resulting executable will be located at:

```text
dist/Ethan-Debug.exe
```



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
it never installs or downloads automatically. 

APP_VERSION in src/update_checker.py must be bumped before publishing a new release.

Use the Debug mode checkbox to close the allocated console (closing a console
through Windows itself may terminate the attached application).
The manual bridge installation below remains available.

# Manual Instalation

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
