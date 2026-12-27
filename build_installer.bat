@echo off
REM Rebuilds only the installer (run build_windows.bat first).
setlocal
cd /d "%~dp0"
set PY=.venv-build\Scripts\python.exe
if not exist %PY% (echo Run build_windows.bat first. & exit /b 1)
%PY% scripts\make_payload.py || goto :fail
%PY% -m PyInstaller --noconfirm --clean packaging\Installer.spec || goto :fail
%PY% scripts\verify_build.py installer || goto :fail
echo INSTALLER OK: dist\SonuAI-Installer.exe
endlocal & exit /b 0
:fail
echo INSTALLER BUILD FAILED.
endlocal & exit /b 1
