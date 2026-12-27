@echo off
REM Reproducible Windows build for Sonu AI Portable Studio.
REM Requires: Python 3.11+ 64-bit on the BUILD machine only (not needed on the target PC).
setlocal
cd /d "%~dp0"

echo [1/5] Creating build virtual environment...
if not exist .venv-build (
  py -3 -m venv .venv-build || goto :fail
)
call .venv-build\Scripts\activate.bat || goto :fail

echo [2/5] Installing pinned dependencies...
python -m pip install --upgrade pip || goto :fail
python -m pip install -r requirements\build.txt || goto :fail

echo [3/5] Running automated tests...
python -m pytest -q tests || goto :fail

echo [4/5] Building SonuAI.exe with PyInstaller...
python -m PyInstaller --noconfirm --clean packaging\SonuAI.spec || goto :fail

echo [5/5] Verifying artifact...
if not exist dist\SonuAI\SonuAI.exe goto :fail
if exist dist\SonuAI\Models\*.gguf goto :fail
echo BUILD OK: dist\SonuAI\SonuAI.exe
endlocal
exit /b 0

:fail
echo BUILD FAILED. See messages above.
endlocal
exit /b 1
