"""Fails if any model weight file exists in the source tree or in dist/."""
import sys
from pathlib import Path

WEIGHTS = {".gguf", ".safetensors", ".onnx", ".bin", ".pt", ".pth", ".ckpt", ".h5"}
ROOT = Path(__file__).resolve().parents[1]
bad = []
for path in ROOT.rglob("*"):
    if path.is_file() and path.suffix.lower() in WEIGHTS and ".venv" not in path.parts:
        bad.append(path)
if bad:
    print("Model weights found:", *bad, sep="\n  ")
    sys.exit(1)
print("OK: no model weights in the tree")
