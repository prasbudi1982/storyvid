@echo off
rem Menjalankan server MCP (mcp-server\http.js) di jendela ini. Hentikan dengan Ctrl+C atau tutup jendela.
setlocal
title storyvid mcp

rem ===== EDIT BAGIAN INI =====
set "MCP_SECRET=4d10fc7dddea1bd834b2f874f57ac418"
set "PORT=3000"
set "READ_ONLY=0"
rem ===== SELESAI =====

rem Folder kerja yang boleh diakses MCP (default: folder proyek ini)
set "WORKSPACE_ROOT=%~dp0"

if "%MCP_SECRET%"=="BELUM_DI_SET" (
  echo Edit start-mcp.bat dulu: isi MCP_SECRET dengan nilai acak.
  echo Contoh membuat secret:
  echo   node -e "console.log(require('crypto').randomBytes(16).toString('hex'))"
  pause
  exit /b 1
)

where node >nul 2>&1
if errorlevel 1 (
  echo Node.js tidak ditemukan. Install Node.js dulu.
  pause
  exit /b 1
)

netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
  echo Port %PORT% sudah dipakai proses lain. Ganti PORT di start-mcp.bat atau hentikan proses itu.
  pause
  exit /b 1
)

if not exist "%~dp0node_modules\express" (
  echo Memasang dependensi ^(npm install^)...
  pushd "%~dp0"
  call npm install
  popd
)

cd /d "%~dp0mcp-server"
echo.
echo MCP berjalan di port %PORT%
echo Workspace : %WORKSPACE_ROOT%
echo Read only : %READ_ONLY%
echo Endpoint  : http://localhost:%PORT%/^<SECRET^>/mcp
echo Cek       : http://localhost:%PORT%/^<SECRET^>/health
echo.
call npm start
echo.
echo Server berhenti.
pause
