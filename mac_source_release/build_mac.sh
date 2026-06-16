#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x ".venv_build/bin/python" ]; then
  echo "Creating isolated build environment: .venv_build"
  python3 -m venv .venv_build
fi

PY=".venv_build/bin/python"

echo "Using isolated environment:"
"$PY" --version

echo "Installing build dependencies into .venv_build only..."
"$PY" -m pip install --upgrade pip
"$PY" -m pip install -r requirements.txt

echo "Building macOS app..."
BUILD_WORK=".pyinstaller_work_$$"
"$PY" -m PyInstaller --noconfirm --onefile --windowed --name "RPD_Audio_Generator" --workpath "$BUILD_WORK" --specpath "$BUILD_WORK" --collect-all yt_dlp --collect-all imageio_ffmpeg app.py

echo "Done. Send the app/executable in dist to macOS users."
