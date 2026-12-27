# Sonu AI Portable Studio

A portable, native-Windows AI coding studio. **Status: early development.**
Only the foundation layers are implemented and tested so far.

## Model policy
No model weights are included or downloaded. `Models/` ships empty.
You supply your own model (for example `Qwen3.5-9B-Q4_K_M.gguf`) and select it manually at startup.

## Implemented and tested
- Portable path resolution from the executable location (no drive letters).
- Atomic config writes with corruption recovery (bad file is backed up to `Backups/`).
- Logging with credential redaction.
- Workspace path containment, command risk classification, safe ZIP extraction.
- Pure-Python GGUF v3 metadata reader (exact llama.cpp type and quant tables).
- Model discovery that marks GGUF compatible only when the architecture is in the llama.cpp table.
- Hardware detection (CPU, RAM, Vulkan loader, Windows GPU list) and live memory monitoring.

Run tests: `python -m pytest -q tests`

## Installer
See `docs/INSTALLER.md`. `build_installer.bat` (or the GitHub Actions workflow) produces `SonuAI-Installer.exe`, which formats a removable drive after typed confirmation and installs the app onto it.

## Not yet implemented
- Native Qt UI, model selection screen, and Start Model flow.
- llama.cpp inference runtime integration and model load/verify.
- Coding agent, terminal session UI, project manager, testing and build runners.
- Windows EXE packaging and USB validation.

## Verified limitations
- The GGUF architecture table comes from the llama.cpp master source. The installed runtime's
  loader is the final authority. Qwen3.5 is `qwen35` (or `qwen35moe`), not `qwen3.5`.
- Qwen3.5 has not been tested with a real file. No inference has been run.
- The Vulkan path has not been verified on an RX 580.
