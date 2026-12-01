#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

if [[ "$(uname -s)" != Linux ]]; then
  echo "This script requires Linux." >&2
  exit 1
fi

for cmd in python3 "${CXX:-g++}"; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Missing $cmd. Install python3, python3-venv, python3-tk and g++." >&2
    exit 1
  fi
done
python3 -c 'import tkinter' || {
  echo "Install the Tk package for your Python interpreter (e.g. python3-tk)." >&2
  exit 1
}

VENV_DIR=".venv-linux-build"
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  python3 -m venv "$VENV_DIR"
fi
PYTHON="$VENV_DIR/bin/python"

"$PYTHON" -m pip install -r requirements.txt
echo "Compiling native XDC1..."
"${CXX:-g++}" -O2 -std=c++17 -Wall -Wextra xdc1/xdc1.cpp -o src/xdc1

echo "Preparing Dan artwork..."
"$PYTHON" scripts/prepare_reform_png.py

echo "Packaging Ethan for Linux..."
"$PYTHON" -m PyInstaller --clean --noconfirm --onefile --name Ethan-linux \
  --hidden-import PIL._tkinter_finder \
  --collect-submodules Xlib \
  --add-data "src/icon.ico:." \
  --add-data "bridges:bridges" \
  --add-binary "src/xdc1:." \
  --add-data "src/nomenclatures/images:nomenclatures/images" \
  src/daniel_etterna.py

echo "Build complete: dist/Ethan-linux"
