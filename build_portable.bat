@echo off
REM Assembles the USB-ready folder from dist\SonuAI after build_windows.bat succeeded.
setlocal
cd /d "%~dp0"
if not exist dist\SonuAI\SonuAI.exe (
  echo Run build_windows.bat first.
  exit /b 1
)
set OUT=dist\Sonu-AI-Portable-Studio
if exist "%OUT%" rmdir /s /q "%OUT%"
xcopy /e /i /q dist\SonuAI "%OUT%" >nul
for %%d in (Models\GGUF Models\Safetensors Models\ONNX Models\Custom Models\ModelRegistry Runtime\Inference Runtime\Vulkan Runtime\Python Runtime\Dependencies Projects Workspace Config Database Logs Cache Exports Backups) do (
  if not exist "%OUT%\%%d" mkdir "%OUT%\%%d"
)
echo Portable folder ready: %OUT%
echo Copy it to a USB drive and double-click SonuAI.exe. Add your own .gguf to Models\GGUF.
endlocal
