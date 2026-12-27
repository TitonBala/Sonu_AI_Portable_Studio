# PyInstaller spec for SonuAI-Installer.exe (single file, asks for admin for format).
# The payload zip (app build) is embedded under payload/.
# -*- mode: python ; coding: utf-8 -*-
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
PAYLOAD = os.path.join(ROOT, "build", "installer_payload", "SonuAI-payload.zip")

a = Analysis(
    [os.path.join(ROOT, "installer", "__main__.py")],
    pathex=[ROOT],
    datas=[(PAYLOAD, "payload")],
    hiddenimports=["app", "app.core.paths", "app.security.archives", "app.security.validation"],
    excludes=["tkinter", "matplotlib", "torch", "transformers", "IPython"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="SonuAI-Installer",
    console=False,
    uac_admin=True,
    upx=False,
)
