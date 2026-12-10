@echo off
rem Menjalankan backend (Flask) dan frontend (Vite) sekaligus di dua jendela.
rem Hentikan dengan stop.bat. Port bisa diubah: set BACKEND_PORT=5050 / set FRONTEND_PORT=5173
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if "%BACKEND_PORT%"=="" set BACKEND_PORT=5050
if "%FRONTEND_PORT%"=="" set FRONTEND_PORT=5173

if exist "%~dp0.venv\Scripts\python.exe" (
  set "PY=%~dp0.venv\Scripts\python.exe"
) else (
  set "PY=python"
)

where npm >nul 2>&1
if errorlevel 1 (
  echo npm tidak ditemukan. Install Node.js dulu.
  pause
  exit /b 1
)

if not exist "node_modules\.bin\vite.cmd" (
  echo Memasang dependensi frontend ^(npm install^)...
  call npm install
  if errorlevel 1 (
    echo npm install gagal.
    pause
    exit /b 1
  )
)

netstat -ano | findstr /R /C:":%BACKEND_PORT% .*LISTENING" >nul
if not errorlevel 1 (
  echo Backend: port %BACKEND_PORT% sudah dipakai, dilewati. Jalankan stop.bat dulu bila perlu.
) else (
  start "storyvid backend" /d "%~dp0" cmd /k ""%PY%" app.py"
)

netstat -ano | findstr /R /C:":%FRONTEND_PORT% .*LISTENING" >nul
if not errorlevel 1 (
  echo Frontend: port %FRONTEND_PORT% sudah dipakai, dilewati. Jalankan stop.bat dulu bila perlu.
) else (
  start "storyvid frontend" /d "%~dp0frontend" cmd /k npm run dev -- --port %FRONTEND_PORT% --strictPort
)

echo.
echo Backend : http://127.0.0.1:%BACKEND_PORT%
echo Frontend: http://localhost:%FRONTEND_PORT%
echo Hentikan: stop.bat
echo Membuka browser dalam beberapa detik...
timeout /t 5 /nobreak >nul
start "" "http://localhost:%FRONTEND_PORT%"
exit /b 0
