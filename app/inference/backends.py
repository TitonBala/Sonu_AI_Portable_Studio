"""Inference backend declarations.

Each backend states which formats and architectures it can serve.  Discovery
uses these declarations to judge compatibility; nothing is assumed to be
supported just because a file has a matching extension.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import FrozenSet


@dataclass(frozen=True)
class BackendSpec:
    name: str
    formats: FrozenSet[str]
    description: str
    architectures: FrozenSet[str] = field(default_factory=frozenset)
    #: True when the backend's runtime is integrated in this build.
    integrated: bool = False


def _gguf_architectures() -> FrozenSet[str]:
    from app.model_manager.gguf import LLAMA_CPP_ARCHITECTURES

    return LLAMA_CPP_ARCHITECTURES


LLAMA_CPP = BackendSpec(
    name="llama.cpp",
    formats=frozenset({"GGUF"}),
    description="llama.cpp server/CLI with Vulkan (AMD) or CPU",
    architectures=_gguf_architectures(),
    integrated=False,
)

ONNXRUNTIME = BackendSpec(
    name="onnxruntime",
    formats=frozenset({"ONNX"}),
    description="ONNX Runtime (CPU, DirectML on Windows)",
    architectures=frozenset(),
    integrated=False,
)

TRANSFORMERS = BackendSpec(
    name="transformers",
    formats=frozenset({"Safetensors"}),
    description="Transformers-style runtime for Safetensors checkpoints",
    architectures=frozenset(),
    integrated=False,
)

BACKENDS = {b.name: b for b in (LLAMA_CPP, ONNXRUNTIME, TRANSFORMERS)}


def backend_for_format(fmt: str) -> list[BackendSpec]:
    return [b for b in BACKENDS.values() if fmt in b.formats]
