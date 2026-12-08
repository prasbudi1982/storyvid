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
  node_ok() {   # Vite 8 butuh Node 20.19+ atau 22.12+
    command -v npm >/dev/null 2>&1 && node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit((a===20&&b>=19)||(a===22&&b>=12)||a>22?0:1)' 2>/dev/null
  }
  need=""
  command -v python3 >/dev/null 2>&1 || need="$need python3"
  python3 -c 'import venv, ensurepip' >/dev/null 2>&1 || need="$need python3-venv"
  python3 -m pip --version >/dev/null 2>&1 || need="$need python3-pip"
  command -v ffmpeg >/dev/null 2>&1 || need="$need ffmpeg"
  node_ok || { command -v node >/dev/null 2>&1 || need="$need nodejs npm"; }
  if [ -n "$need" ]; then
    command -v apt-get >/dev/null 2>&1 || { echo "Pasang dulu secara manual:$need"; exit 1; }
    SUDO=""; [ "$(id -u)" = 0 ] || SUDO=sudo
    echo "Memasang:$need"
    $SUDO apt-get update
    $SUDO apt-get install -y $need
  fi
  node_ok || { echo "Node.js tidak ada atau terlalu lama (butuh 20.19+ / 22.12+). Pasang versi LTS dari https://nodejs.org lalu jalankan lagi."; exit 1; }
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
