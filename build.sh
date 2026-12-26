#!/bin/sh
set -eu
export PYINSTALLER_CONFIG_DIR="$PWD/build/cache"
if [ "$(uname -s)" = Darwin ]; then set -- --icon assets/mbox.icns; else set --; fi
python -m PyInstaller "$@" --add-data "LICENSE:." --add-data "assets/mbox.png:assets" --clean --noconfirm --windowed --onedir --name "Mbox Reader" reader.py
