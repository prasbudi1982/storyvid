@echo off
rem Menjalankan backend dan frontend di dua jendela. Hentikan dengan menutup jendelanya.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe goto belum
set PYTHONUTF8=1
start "storyvid backend" cmd /k .venv\Scripts\python.exe app.py
start "storyvid frontend" cmd /k npm run dev -w frontend
echo Buka http://localhost:5173
exit /b 0
:belum
echo Jalankan setup.bat dulu.
exit /b 1
