@echo off
rem Menghentikan server MCP (start-mcp.bat) dan tunnel (start-tunnel.bat).
setlocal
rem Harus sama dengan PORT di start-mcp.bat
set "PORT=3000"

rem 1) Tutup jendela beserta proses turunannya
taskkill /FI "WINDOWTITLE eq storyvid tunnel*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq storyvid mcp*" /T /F >nul 2>&1

rem 2) Matikan sisa proses yang masih memakai port MCP
set "ketemu="
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:":%PORT% .*LISTENING"') do (
  taskkill /PID %%p /T /F >nul 2>&1
  set "ketemu=1"
)
if defined ketemu (
  echo Server MCP dihentikan ^(port %PORT%^).
) else (
  echo Tidak ada server MCP di port %PORT%.
)
echo Tunnel: jendela "storyvid tunnel" ditutup bila ada.
echo Selesai.
exit /b 0
