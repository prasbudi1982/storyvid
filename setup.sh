#!/usr/bin/env bash
# Setup storyvid: Linux dan Termux. Windows: pakai setup.bat
set -e
cd "$(dirname "$0")"

if [ -n "${TERMUX_VERSION:-}" ]; then
  pkg update -y
  pkg install -y tur-repo x11-repo
  pkg install -y python python-numpy python-pillow opencv-python ffmpeg nodejs espeak util-linux libcairo pkg-config clang
  export AIOHTTP_NO_EXTENSIONS=1 MULTIDICT_NO_EXTENSIONS=1 YARL_NO_EXTENSIONS=1 FROZENLIST_NO_EXTENSIONS=1
  pip install flask flask-cors python-dotenv requests openai edge-tts gTTS \
    --extra-index-url https://termux-user-repository.github.io/pypi/
  PY=python
else
  for c in python3 ffmpeg npm; do
    command -v "$c" >/dev/null 2>&1 || { echo "$c belum terpasang (Debian/Ubuntu: sudo apt install python3 python3-venv ffmpeg nodejs npm)"; exit 1; }
  done
  PY=python3
  # distro yang melarang pip sistem (PEP 668) memakai .venv
  if [ -x .venv/bin/python ] || "$PY" -c 'import os,sys,sysconfig; sys.exit(0 if os.path.exists(os.path.join(sysconfig.get_path("stdlib"),"EXTERNALLY-MANAGED")) and sys.prefix==sys.base_prefix else 1)'; then
    [ -x .venv/bin/python ] || "$PY" -m venv .venv
    PY="$PWD/.venv/bin/python"
  fi
  "$PY" -m pip install -r requirements.txt
fi

for p in pycairo curl_cffi; do
  "$PY" -m pip install "$p" || echo "Lewati paket opsional: $p"
done
npm install
[ -f .env ] || echo "Buat file .env berisi API key (AISTUDIO_API_KEY, GEMINI_API_KEY, GROQ_API_KEY)."
echo "Selesai. Jalankan: ./start.sh"
