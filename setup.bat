@echo off
rem Setup storyvid untuk Windows CMD
setlocal
cd /d "%~dp0"

set RESTART=
set WG=winget install -e --accept-source-agreements --accept-package-agreements --id

py -3 --version >nul 2>nul && goto cek_node
python --version >nul 2>nul && goto cek_node
call :pasang Python.Python.3.12 || goto manual

:cek_node
node -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit((a===20&&b>=19)||(a===22&&b>=12)||a>22?0:1)" >nul 2>nul && goto cek_ffmpeg
call :pasang OpenJS.NodeJS.LTS || goto manual

:cek_ffmpeg
where ffmpeg >nul 2>nul && goto cek_selesai
call :pasang Gyan.FFmpeg || goto manual

:cek_selesai
if defined RESTART goto buka_ulang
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


:pasang
where winget >nul 2>nul || exit /b 1
echo Memasang %1 ...
%WG% %1 || exit /b 1
set RESTART=1
exit /b 0

:buka_ulang
echo.
echo Program baru terpasang. Tutup CMD ini, buka CMD baru, lalu jalankan setup.bat lagi.
exit /b 0
:manual
echo Gagal memasang otomatis. Pasang manual: Python 3, Node.js LTS, ffmpeg, lalu jalankan setup.bat lagi.
exit /b 1
:no_python
echo Gagal membuat .venv. Buka CMD baru lalu jalankan setup.bat lagi.
exit /b 1
:failed
echo Instalasi gagal, lihat pesan di atas.
exit /b 1
