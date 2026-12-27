@echo off
REM Local Windows build. Each step stops the script on failure.
setlocal
cd /d "%~dp0"
if not exist .venv-build\Scripts\python.exe py -3 -m venv .venv-build || goto :fail
set PY=.venv-build\Scripts\python.exe
%PY% -m pip install --upgrade pip || goto :fail
%PY% -m pip install -r requirements\build.txt || goto :fail
set QT_QPA_PLATFORM=offscreen
%PY% -m pytest -q tests || goto :fail
%PY% -m PyInstaller --noconfirm --clean packaging\SonuAI.spec || goto :fail
%PY% scripts\verify_build.py app || goto :fail
%PY% scripts\make_payload.py || goto :fail
%PY% -m PyInstaller --noconfirm --clean packaging\Installer.spec || goto :fail
%PY% scripts\verify_build.py installer || goto :fail
echo BUILD OK: dist\SonuAI-Installer.exe
endlocal & exit /b 0
:fail
echo BUILD FAILED. Read the message above.
endlocal & exit /b 1
