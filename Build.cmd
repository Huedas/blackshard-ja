@echo off
cd /d "%~dp0"
set /p "PAK=Full path to original PAK or .original.bak: "
set "PAK=%PAK:"=%"
where py >nul 2>nul
if %errorlevel% equ 0 (
  py -3 build.py "%PAK%"
) else (
  python build.py "%PAK%"
)
pause
