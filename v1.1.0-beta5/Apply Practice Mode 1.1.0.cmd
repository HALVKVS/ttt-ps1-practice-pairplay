@echo off
setlocal
cd /d "%~dp0"
echo TTT-PS1 1.1.0 - Practice and Command Lists
echo.
set "BIN=%~1"
if not defined BIN set /p "BIN=Enter the path to the CLEAN v1.1.0 BIN (or drag it here): "
set "BIN=%BIN:"=%"
if not exist "%BIN%" (
  echo Input BIN not found.
  goto :end
)
for %%I in ("%BIN%") do set "OUT=%%~dpnI-Practice-1.1.0-beta5.bin"
set "MODE="
if not exist "move-list-guide.html" (
  echo The optional named-move guide is not included in the patch.
  echo See README.md for the guide link and setup instructions.
  choice /C YN /N /M "Continue with unnamed disc command hints? [Y/N] "
  if errorlevel 2 goto :end
  set "MODE=--disc-commands"
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 practice11.py "%BIN%" "%OUT%" %MODE%
  goto :check
)
where python >nul 2>nul
if errorlevel 1 (
  echo Python 3 is required. Install it from python.org and try again.
  goto :end
)
python practice11.py "%BIN%" "%OUT%" %MODE%
:check
if errorlevel 1 (
  echo.
  echo Patch failed. Your original BIN was not changed.
) else (
  echo.
  echo Patch complete. Load the new CUE in your emulator.
)
:end
echo.
pause
