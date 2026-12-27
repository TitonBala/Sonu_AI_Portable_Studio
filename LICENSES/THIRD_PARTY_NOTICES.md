# Third-party notices

Runtime dependencies (see requirements/base.txt):
- PySide6 / Qt for Python — LGPLv3 / GPLv3 / commercial (Qt Company). Review Qt license obligations before distribution.
- psutil — BSD-3-Clause
- pypdf — BSD-3-Clause
- Pillow — MIT-CMU (HPND)
- PyInstaller (build tool only) — GPL-2.0 with bootloader exception

Not bundled in this release:
- llama.cpp (MIT). Place a Windows llama-server.exe build (with Vulkan) in Runtime/Inference.
- AI model weights of any kind. Users supply their own files.

## MCP servers (downloaded with npx at runtime, not bundled)
- @upstash/context7-mcp 4.9.20 — MIT
- @modelcontextprotocol/server-filesystem 2026.8.31 — license stated as "SEE LICENSE IN LICENSE"; confirm before redistribution
- @playwright/mcp 0.0.88 — Apache-2.0 (off by default)
- Node.js LTS — required on the PC, not bundled
