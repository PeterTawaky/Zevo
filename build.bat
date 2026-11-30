@echo off
REM Build Zevo on Windows: creates dist\Zevo\Zevo.exe, dist\Zevo-Portable.exe
REM and (if Inno Setup 6 is installed) dist\Zevo-Setup-<version>.exe
setlocal
cd /d "%~dp0"

where py >nul 2>nul && (set PY=py -3) || (set PY=python)

if not exist .venv (
  %PY% -m venv .venv || goto :err
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller || goto :err

for /f %%v in ('python -c "import zevo; print(zevo.__version__)"') do set VER=%%v

set COMMON=--noconfirm --windowed --name Zevo --icon assets\icon.ico --add-data "assets;assets" --collect-all pillow_heif --exclude-module tkinter
pyinstaller %COMMON% main.py || goto :err
pyinstaller %COMMON% --onefile --name Zevo-Portable main.py || goto :err

dist\Zevo\Zevo.exe --selftest selftest.log
type selftest.log

set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist %ISCC% (
  %ISCC% /DAppVersion=%VER% installer\zevo.iss || goto :err
) else (
  echo Inno Setup 6 not found - skipping installer. Get it from https://jrsoftware.org/isdl.php
)
echo.
echo Done. Look in the dist folder.
exit /b 0

:err
echo Build failed.
exit /b 1
