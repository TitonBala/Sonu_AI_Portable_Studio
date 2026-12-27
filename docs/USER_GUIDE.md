# User guide

1. Keep `SonuAI.exe` and its `_internal` folder together. Use the installer (`SonuAI-Installer.exe`) to put them on a USB drive.
2. Copy your `.gguf` model into `Models\GGUF\`. No model is included.
3. Start `SonuAI.exe`. The model screen lists what it found. Pick a model yourself.
4. **Start Model** does not load models yet. Use **Open Coding Studio without AI** to work with projects, files and the terminal.

## Coding Studio
- **Projects:** create a project (title, introduction, optional workspace folder). Add attachments or import a ZIP.
- **File Explorer:** open files, edit, preview the diff, save (keeps a backup), roll back the last change, search.
- **Terminal:** run commands in the project workspace. Risky commands ask first. Cancel stops the whole command.
- **Diagnostics:** Export diagnostics writes a ZIP to `Exports\`. Secrets are redacted.

## Limitations
- No AI chat or agent yet. Model loading (llama.cpp) is not integrated.
- GPU (Vulkan / RX 580) acceleration is not verified.
- Qwen3.5 has not been run on any real file.
