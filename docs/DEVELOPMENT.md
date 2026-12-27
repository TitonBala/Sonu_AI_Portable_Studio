# Development

- Run from source: `pip install -r requirements/base.txt` then `python -m app.main`.
- Tests: `python -m pytest -q tests` (set `QT_QPA_PLATFORM=offscreen` on headless machines).
- Windows build: `build_windows.bat`, then `build_portable.bat`.
- Weight check: `python scripts/check_no_weights.py`.

Architecture: see `app/` package. Phases 1-2 done (paths, config, logging, security, GGUF reader, discovery, hardware detection, selection screen). Phases 3-8 pending.
