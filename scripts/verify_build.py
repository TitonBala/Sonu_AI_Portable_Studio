"""Verifies build artifacts. Exit 1 with a clear message if anything is missing.

Usage: python scripts/verify_build.py app      -> dist/SonuAI/SonuAI.exe exists, >1 MB, Models empty
       python scripts/verify_build.py installer -> dist/SonuAI-Installer.exe exists, >1 MB
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = {".gguf", ".safetensors", ".onnx", ".bin", ".pt", ".pth", ".ckpt", ".h5"}


def check(path: Path, min_mb: float = 1.0) -> list[str]:
    if not path.is_file():
        return [f"missing artifact: {path}"]
    if path.stat().st_size < min_mb * 1024 * 1024:
        return [f"artifact too small (not a real build): {path}"]
    return []


def main(kind: str) -> int:
    problems: list[str] = []
    if kind == "app":
        problems += check(ROOT / "dist" / "SonuAI" / "SonuAI.exe")
        weights = [p for p in (ROOT / "dist").rglob("*") if p.is_file() and p.suffix.lower() in WEIGHTS]
        if weights:
            problems.append(f"model weights inside dist: {weights[:3]}")
    elif kind == "installer":
        problems += check(ROOT / "dist" / "SonuAI-Installer.exe")
        problems += check(ROOT / "build" / "installer_payload" / "SonuAI-payload.zip", 10)
    else:
        problems.append(f"unknown kind: {kind}")
    if problems:
        print("VERIFY FAILED:\n  " + "\n  ".join(problems))
        return 1
    print(f"VERIFY OK: {kind}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
