@echo off
rem Menghentikan backend dan frontend yang dimulai oleh start.bat.
setlocal
if "%BACKEND_PORT%"=="" set BACKEND_PORT=5050
if "%FRONTEND_PORT%"=="" set FRONTEND_PORT=5173

rem 1) Tutup jendela beserta seluruh proses turunannya
taskkill /FI "WINDOWTITLE eq storyvid frontend*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq storyvid backend*" /T /F >nul 2>&1

rem 2) Matikan sisa proses yang masih memakai port (hanya port backend dan frontend)
call :bunuh %FRONTEND_PORT% frontend
call :bunuh %BACKEND_PORT% backend

echo Selesai.
exit /b 0

:bunuh
set "ketemu="
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:":%1 .*LISTENING"') do (
  taskkill /PID %%p /T /F >nul 2>&1
  set "ketemu=1"
)
if defined ketemu (
  echo %2 dihentikan ^(port %1^).
) else (
  echo %2: tidak ada proses di port %1.
)
exit /b 0
