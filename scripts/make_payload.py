"""Packs dist/SonuAI (PyInstaller onedir output) into the installer payload zip.

Layout inside the zip:  Sonu-AI-Portable-Studio/SonuAI.exe, _internal/..., empty Models/ folders.
The zip contains no model weights; the script fails if any are found.
"""
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "dist" / "SonuAI"
OUT_DIR = ROOT / "build" / "installer_payload"
ZIP = OUT_DIR / "SonuAI-payload.zip"
WEIGHTS = {".gguf", ".safetensors", ".onnx", ".bin", ".pt", ".pth", ".ckpt", ".h5"}
ROOT_NAME = "Sonu-AI-Portable-Studio"


def main() -> int:
    if not (SRC / "SonuAI.exe").is_file():
        print(f"missing {SRC / 'SonuAI.exe'}; run build_windows.bat first")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if ZIP.exists():
        ZIP.unlink()
    count = 0
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(SRC.rglob("*")):
            if path.is_dir():
                continue
            if path.suffix.lower() in WEIGHTS:
                print("refusing to package model weight:", path)
                return 1
            zf.write(path, f"{ROOT_NAME}/{path.relative_to(SRC).as_posix()}")
            count += 1
        for keep in ("Models/GGUF", "Models/Safetensors", "Models/ONNX", "Models/Custom", "Models/ModelRegistry"):
            zf.writestr(f"{ROOT_NAME}/{keep}/.gitkeep", "")
    print(f"payload ok: {ZIP} ({count} files, {ZIP.stat().st_size // (1024*1024)} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
