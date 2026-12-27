# PyInstaller onedir spec. Output: dist/SonuAI/SonuAI.exe (+ _internal/).
# The Models/, Runtime/ and data folders are created next to the EXE at first run
# by app/core/paths.py. No model weights are bundled.
# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "app", "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[
        (os.path.join(ROOT, "packaging", "mcp_servers.default.json"), "packaging"),
        (os.path.join(ROOT, "app", "skills", "library"), os.path.join("app", "skills", "library")),
    ],
    hiddenimports=collect_submodules("app"),
    excludes=["tkinter", "matplotlib", "torch", "transformers", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="SonuAI",
    console=False,
    disable_windowed_traceback=False,
    upx=False,
    icon=None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="SonuAI")
