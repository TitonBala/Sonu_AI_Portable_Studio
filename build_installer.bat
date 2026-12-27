@echo off
REM Builds SonuAI-Installer.exe (the file you open to install onto a USB drive).
REM Run AFTER build_windows.bat has produced dist\SonuAI\SonuAI.exe.
setlocal
cd /d "%~dp0"
call .venv-build\Scripts\activate.bat || (echo Run build_windows.bat first & goto :fail)

echo [1/3] Packing application payload...
python scripts\make_payload.py || goto :fail

echo [2/3] Building installer with PyInstaller...
python -m PyInstaller --noconfirm --clean packaging\Installer.spec || goto :fail

echo [3/3] Verifying installer artifact...
if not exist dist\SonuAI-Installer.exe goto :fail
echo INSTALLER OK: dist\SonuAI-Installer.exe
endlocal
exit /b 0

:fail
echo INSTALLER BUILD FAILED.
endlocal
exit /b 1
