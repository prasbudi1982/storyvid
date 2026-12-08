@echo off
rem Setup storyvid untuk Windows CMD
setlocal
cd /d "%~dp0"

where npm >nul 2>nul || goto no_node
where ffmpeg >nul 2>nul || goto no_ffmpeg
if exist .venv\Scripts\python.exe goto deps
py -3 -m venv .venv 2>nul || python -m venv .venv || goto no_python

:deps
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto failed
.venv\Scripts\python.exe -m pip install pycairo || echo Lewati paket opsional: pycairo
.venv\Scripts\python.exe -m pip install curl_cffi || echo Lewati paket opsional: curl_cffi
call npm install || goto failed

if not exist .env echo Buat file .env berisi API key: AISTUDIO_API_KEY, GEMINI_API_KEY, GROQ_API_KEY
echo.
echo Selesai. Jalankan: start.bat
exit /b 0

:no_python
echo Python 3 belum terpasang: winget install Python.Python.3.12
exit /b 1
:no_node
echo Node.js belum terpasang: winget install OpenJS.NodeJS.LTS
exit /b 1
:no_ffmpeg
echo ffmpeg belum terpasang: winget install Gyan.FFmpeg  lalu buka CMD baru
exit /b 1
:failed
echo Instalasi gagal, lihat pesan di atas.
exit /b 1
