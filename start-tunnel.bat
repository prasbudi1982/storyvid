@echo off
rem Menjalankan tunnel Cloudflare ke server MCP lokal di jendela ini.
rem Hentikan dengan Ctrl+C, tutup jendela, atau stop-mcp.bat
setlocal
title storyvid tunnel

rem ===== EDIT BAGIAN INI =====
rem Token tunnel dari dashboard Cloudflare (Networks > Tunnels). Jangan dibagikan.
rem Kalau dibiarkan GANTI_..., dipakai tunnel cepat dengan URL acak (trycloudflare.com).
set "TUNNEL_TOKEN=eyJhIjoiMmRiZTAyOGRlMjBjNTk4OTFlZGY5OTk0ZTE4YjlhYWMiLCJ0IjoiNGI3MTA4NzAtZjUwOC00Y2FlLTljN2QtNTZmOWNjZjhmNmYzIiwicyI6IllURTBNRGcwTVdJdFpHSTRaaTAwWXpWaUxUZ3pZVGN0WlRreVpEVXlNR1F5TlRBMSJ9"
rem Port server MCP (harus sama dengan PORT di start-mcp.bat)
set "PORT=3000"
rem ===== SELESAI =====

where cloudflared >nul 2>&1
if errorlevel 1 (
  echo cloudflared tidak ditemukan. Tutup cmd lalu buka lagi, atau install:
  echo   winget install Cloudflare.cloudflared
  pause
  exit /b 1
)

netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if errorlevel 1 (
  echo Peringatan: belum ada server di port %PORT%. Jalankan start-mcp.bat dulu.
  echo.
)

if "%TUNNEL_TOKEN%"=="NOT_SET" (
  echo Token belum diisi: memakai tunnel cepat. Salin URL https://xxxx.trycloudflare.com dari output.
  echo URL konektor: https://xxxx.trycloudflare.com/SECRET/mcp
  echo.
  cloudflared tunnel --url http://localhost:%PORT%
) else (
  echo Menjalankan tunnel bertoken. Hostname diatur di dashboard Cloudflare ^(Public Hostname -^> http://localhost:%PORT%^).
  echo URL konektor: https://HOSTNAME_KAMU/SECRET/mcp
  echo.
  cloudflared tunnel run --token %TUNNEL_TOKEN%
)
echo.
echo Tunnel berhenti.
pause
