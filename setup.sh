#!/data/data/com.termux/files/usr/bin/bash
# Setup lingkungan Termux untuk storyvid
set -e
pkg update -y
pkg install -y python ffmpeg python-pillow
# edge-tts butuh aiohttp: build pure-python supaya tidak perlu compile C
export AIOHTTP_NO_EXTENSIONS=1 MULTIDICT_NO_EXTENSIONS=1 YARL_NO_EXTENSIONS=1 FROZENLIST_NO_EXTENSIONS=1
pip install edge-tts
echo "Selesai. Tes: python main.py stories/contoh.json --dummy-tts"
