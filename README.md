# Sonu AI Portable Studio

A portable, native-Windows AI coding studio. **Status: early development.**
Only the foundation layers are implemented and tested so far.

## Model policy
No model weights are included or downloaded. `Models/` ships empty.
You supply your own model (for example `Qwen3.5-9B-Q4_K_M.gguf`) and select it manually at startup.

## Implemented and tested (51 automated tests)
- Portable paths from the executable location; atomic config with corruption recovery.
- Logging with credential redaction; diagnostics export (ZIP, secrets redacted).
- Workspace safety: path containment, command risk classes, safe ZIP extraction.
- GGUF v3 reader; model discovery (GGUF compatible only when the architecture is listed).
- Hardware detection (CPU, RAM, Vulkan loader, GPU list) and live memory sampling.
- Model selection screen with the empty-folder message and manual selection only.
- Coding Studio (works without an AI model):
  - Projects: several projects, title, introduction, attachments, ZIP import into `imports/`,
    workspace folder choice, persistence across restarts, delete = record only.
  - File explorer: open, edit with syntax highlighting, diff preview before save, backups and rollback,
    create, delete (with confirmation), search across files.
  - Terminal: runs in the project workspace, live output, exit codes, cancel (whole process tree),
    history, approval for medium/high-risk commands, blocked commands never run.
  - Settings: portable folder locations. Info panel: project, model status, diagnostics.

Run tests: `QT_QPA_PLATFORM=offscreen python -m pytest -q tests`

## MCP servers and skills
- MCP client (stdio, JSON-RPC) tested with a test server and with the real Context7 and Filesystem servers.
- Default free servers: Context7 and Filesystem (on), Playwright (off). See `docs/MCP_AND_SKILLS.md`.
- Six skills in `app/skills/library/` (safe editing, debugging, testing, code review, build, web stack).
- Node.js LTS is required on the PC for npx-based servers (not bundled yet).

## Not yet implemented (honest status)
- AI chat and model loading (llama.cpp integration, Start Model does not load a model yet).
- AI coding agent (planning, tool calls, multi-role agents). The MCP client and skills exist; the agent loop does not.
- Test and build runners that the agent drives (the terminal can run any command manually).
- Windows GPU (RX 580 / Vulkan) verification.
- Qwen3.5 inference: no model file has been provided, so nothing has been run.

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
