@echo off
rem Opens gecko on this folder: its working copy of Fallout 2, its other games, its own Python
rem and the map workflow. Close every gecko window first: gecko runs one copy at a time.
cd /d "%~dp0"
tasklist /FI "IMAGENAME eq gecko.exe" | find /I "gecko.exe" >nul && (
    echo gecko is already open. Close it, then run this again.
    pause
    exit /b 1
)
echo Getting gecko ready for this folder...
"%~dp0python\python.exe" "%~dp0workflow\tools\build_gecko_browsers.py" >"%~dp0workflow\build_launchers.log" 2>&1
"%~dp0python\python.exe" "%~dp0workflow\tools\build_gecko_browsers.py" --edit
if errorlevel 1 pause
