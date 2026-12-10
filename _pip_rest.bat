@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe -m pip install --only-binary=:all: openai edge-tts gTTS "opencv-python-headless<4.11" "numpy==1.26.4" > pip_rest.log 2>&1
echo SELESAI exit=%errorlevel% >> pip_rest.log
