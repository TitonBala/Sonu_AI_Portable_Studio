"""Model discovery: scan Models/ and read real metadata.

Only the GGUF header, metadata and tensor table are read.  A file is marked
compatible only when a declared backend supports both its format and its
architecture.  Nothing is selected or loaded automatically.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from app.core.logging import get_logger
from app.core.paths import PortablePaths
from app.inference.backends import backend_for_format
from app.model_manager.gguf import GGUFError, parse_gguf

log = get_logger("models")

FORMAT_DIRS = {"GGUF": "GGUF", "Safetensors": "Safetensors", "ONNX": "ONNX", "Custom": "Custom"}
EXTENSIONS = {".gguf": "GGUF", ".safetensors": "Safetensors", ".onnx": "ONNX"}
WEIGHT_EXTENSIONS = set(EXTENSIONS)


@dataclass
class ModelEntry:
    key: str
    path: Path
    format: str
    size_bytes: int
    name: str = ""
    architecture: str = ""
    quantization: str = ""
    block_count: int = 0
    context_length: int = 0
    embedding_length: int = 0
    parameter_count: int = 0
    compatible: bool = False
    status: str = ""
    backend: str = ""
    errors: List[str] = field(default_factory=list)

    @property
    def size_gib(self) -> float:
        return self.size_bytes / (1024 ** 3)


def _file_key(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _inspect_gguf(path: Path, root: Path, size: int) -> ModelEntry:
    entry = ModelEntry(key=_file_key(path, root), path=path, format="GGUF", size_bytes=size)
    try:
        info = parse_gguf(path)
    except (GGUFError, OSError) as exc:
        entry.status = "invalid"
        entry.errors.append(str(exc))
        return entry
    entry.name = info.model_name
    entry.architecture = info.architecture
    entry.quantization = info.quantization
    entry.block_count = info.block_count
    entry.context_length = info.context_length() or 0
    entry.embedding_length = info.embedding_length
    entry.parameter_count = info.parameter_count
    if not info.architecture:
        entry.status = "unsupported"
        entry.errors.append("GGUF file does not declare general.architecture")
        return entry
    from app.inference.backends import LLAMA_CPP

    if info.architecture not in LLAMA_CPP.architectures:
        entry.status = "unsupported"
        entry.errors.append(
            f"architecture '{info.architecture}' is not in the llama.cpp architecture table"
        )
        return entry
    entry.compatible = True
    entry.backend = LLAMA_CPP.name
    entry.status = "compatible (not yet verified by loading)"
    return entry


def _inspect_other(path: Path, root: Path, size: int, fmt: str) -> ModelEntry:
    entry = ModelEntry(key=_file_key(path, root), path=path, format=fmt, size_bytes=size)
    backends = backend_for_format(fmt)
    entry.backend = backends[0].name if backends else ""
    entry.status = "unsupported: runtime not integrated in this build"
    entry.errors.append(f"No integrated {fmt} backend yet")
    return entry


def scan_models(paths: PortablePaths) -> List[ModelEntry]:
    """Scan Models/<format> and Models/Custom and return one entry per file."""
    results: List[ModelEntry] = []
    root = paths.models
    for folder in ("GGUF", "Safetensors", "ONNX", "Custom"):
        base = root / folder
        if not base.is_dir():
            continue
        for current, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for filename in sorted(filenames):
                path = Path(current) / filename
                ext = path.suffix.lower()
                if ext not in WEIGHT_EXTENSIONS:
                    continue
                try:
                    size = path.stat().st_size
                except OSError:
                    continue
                if size == 0:
                    results.append(ModelEntry(key=_file_key(path, root), path=path, format=EXTENSIONS[ext],
                                              size_bytes=0, status="invalid", errors=["file is empty"]))
                    continue
                fmt = EXTENSIONS[ext]
                if fmt == "GGUF":
                    results.append(_inspect_gguf(path, root, size))
                else:
                    results.append(_inspect_other(path, root, size, fmt))
    log.info("Model discovery: %d file(s) found", len(results))
    return results


def has_any_models(paths: PortablePaths) -> bool:
    return len(scan_models(paths)) > 0
