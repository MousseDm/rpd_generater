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
NODE_PATH="$(command -v node || true)"
NODE_ARGS=()
if [ -n "$NODE_PATH" ]; then
  NODE_ARGS=(--add-binary "$NODE_PATH:.")
fi

"$PY" -m PyInstaller \
  --noconfirm \
  --onefile \
  --windowed \
  --name "RPD_Audio_Generator" \
  --osx-bundle-identifier "com.moussedm.rpdaudiogenerator" \
  --workpath "$BUILD_WORK" \
  --specpath "$BUILD_WORK" \
  --collect-all yt_dlp \
  --collect-all yt_dlp_ejs \
  --collect-all imageio_ffmpeg \
  --add-data "倒计时.mp3:." \
  "${NODE_ARGS[@]}" \
  app.py

codesign --force --deep --sign - "dist/RPD_Audio_Generator.app"

ditto -c -k --sequesterRsrc --keepParent \
  "dist/RPD_Audio_Generator.app" \
  "dist/RPD_Audio_Generator_macOS.zip"

echo "Done. Send dist/RPD_Audio_Generator_macOS.zip to macOS users."
