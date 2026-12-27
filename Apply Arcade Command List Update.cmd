@echo off
setlocal DisableDelayedExpansion
title TTT-PS1 Practice + Pair Play v0.16 - Arcade Command Lists
set "BIN=%~1"
if not defined BIN if exist "%~dp0TTT-PS1-Practice-v0.15.bin" set "BIN=%~dp0TTT-PS1-Practice-v0.15.bin"
if not defined BIN if exist "%~dp0..\TTT-PS1-Practice-v0.15.bin" set "BIN=%~dp0..\TTT-PS1-Practice-v0.15.bin"
if not defined BIN if exist "%~dp0TTT-PS1-Practice-v0.14.bin" set "BIN=%~dp0TTT-PS1-Practice-v0.14.bin"
if not defined BIN if exist "%~dp0..\TTT-PS1-Practice-v0.14.bin" set "BIN=%~dp0..\TTT-PS1-Practice-v0.14.bin"
if not defined BIN if exist "%~dp0TTT-PS1-Practice-v0.13.bin" set "BIN=%~dp0TTT-PS1-Practice-v0.13.bin"
if not defined BIN if exist "%~dp0..\TTT-PS1-Practice-v0.13.bin" set "BIN=%~dp0..\TTT-PS1-Practice-v0.13.bin"
if not defined BIN (
  echo Drag your v0.15 or original TTT-PS1 BIN onto this CMD file. For an original BIN, save the full HTML guide beside this script first (see README.md).
  set /p "BIN=Input BIN: "
)
set "BIN=%BIN:"=%"
if not exist "%BIN%" (
  echo Input BIN not found.
  goto end
)
set "PYEXE="
if exist "%~dp0runtime\python\python.exe" set "PYEXE=%~dp0runtime\python\python.exe"
if not defined PYEXE if exist "%~dp0..\runtime\python\python.exe" set "PYEXE=%~dp0..\runtime\python\python.exe"
if not defined PYEXE if exist "%~dp0..\..\runtime\python\python.exe" set "PYEXE=%~dp0..\..\runtime\python\python.exe"
if defined PYEXE goto bundled
where py >nul 2>&1
if not errorlevel 1 (
  py -3 "%~dp0arcade_list_patch.py" "%BIN%"
  goto end
)
where python >nul 2>&1
if not errorlevel 1 (
  python "%~dp0arcade_list_patch.py" "%BIN%"
  goto end
)
echo Python was not found. Paste the full path to python.exe from the original port runtime folder.
set /p "PYEXE=Python path: "
set "PYEXE=%PYEXE:"=%"
if not exist "%PYEXE%" (
  echo Python not found.
  goto end
)
:bundled
"%PYEXE%" "%~dp0arcade_list_patch.py" "%BIN%"
:end
echo.
pause
