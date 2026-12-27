"""Pure-Python GGUF reader (versions 1-3, little- and big-endian).

Implements the documented GGUF layout:

    magic u32 | version u32 | tensor_count u64 | metadata_kv_count u64
    metadata key/value pairs
    tensor infos
    aligned tensor data

Only the header, metadata and tensor-info sections are read; model weights are
never loaded into memory by this module.
"""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

GGUF_MAGIC = 0x46554747  # "GGUF"
GGUF_VERSION = 3
GGUF_DEFAULT_ALIGNMENT = 32
GGML_MAX_DIMS = 4

# ----------------------------------------------------------------------
# Exact enums mirrored from llama.cpp gguf-py/gguf/constants.py
# ----------------------------------------------------------------------
GGML_QUANT_TYPES: Dict[int, str] = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 6: "Q5_0", 7: "Q5_1",
    8: "Q8_0", 9: "Q8_1", 10: "Q2_K", 11: "Q3_K", 12: "Q4_K", 13: "Q5_K",
    14: "Q6_K", 15: "Q8_K", 16: "IQ2_XXS", 17: "IQ2_XS", 18: "IQ3_XXS",
    19: "IQ1_S", 20: "IQ4_NL", 21: "IQ3_S", 22: "IQ2_S", 23: "IQ4_XS",
    24: "I8", 25: "I16", 26: "I32", 27: "I64", 28: "F64", 29: "IQ1_M",
    30: "BF16", 34: "TQ1_0", 35: "TQ2_0", 39: "MXFP4", 40: "NVFP4",
    41: "Q1_0", 42: "Q2_0", 43: "F8_E4M3", 143: "PTQ1_0",
}

LLAMA_FILE_TYPES: Dict[int, str] = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 7: "Q8_0", 8: "Q5_0",
    9: "Q5_1", 10: "Q2_K", 11: "Q3_K_S", 12: "Q3_K_M", 13: "Q3_K_L",
    14: "Q4_K_S", 15: "Q4_K_M", 16: "Q5_K_S", 17: "Q5_K_M", 18: "Q6_K",
    19: "IQ2_XXS", 20: "IQ2_XS", 21: "Q2_K_S", 22: "IQ3_XS", 23: "IQ3_XXS",
    24: "IQ1_S", 25: "IQ4_NL", 26: "IQ3_S", 27: "IQ3_M", 28: "IQ2_S",
    29: "IQ2_M", 30: "IQ4_XS", 31: "IQ1_M", 32: "BF16", 36: "TQ1_0",
    37: "TQ2_0", 38: "MXFP4_MOE", 39: "NVFP4", 40: "Q1_0", 41: "Q2_0",
    42: "F8_E4M3", 143: "PTQ1_0",
}

# Architectures known to be loadable by llama.cpp.  A file whose architecture
# is absent from this list is reported as *unknown*, not silently accepted.
# Architecture identifiers from llama.cpp gguf-py/gguf/constants.py (MODEL_ARCH_NAMES,
# llama.cpp master snapshot). Qwen3.5 is "qwen35" / "qwen35moe". A runtime build may
# know fewer or more names; the real check is the loader of the installed binary.
# Architecture identifiers from llama.cpp gguf-py/gguf/constants.py (MODEL_ARCH_NAMES,
# llama.cpp master snapshot). Qwen3.5 is "qwen35" / "qwen35moe". A runtime build may
# know fewer or more names; the real check is the loader of the installed binary.
LLAMA_CPP_ARCHITECTURES: frozenset[str] = frozenset({
    "afmoe", "aion", "apertus", "arcee", "arctic", "arwkv7", "baichuan", "bailingmoe",
    "bailingmoe2", "bailingmoe3", "beam", "bert", "bienenelfe1", "bitnet", "bloom",
    "chameleon", "chatglm", "clef", "clef-omni", "clef2", "clip", "clover_moe",
    "codeshell", "cogvlm", "cohere2", "cohere2moe", "cohere_asr_v2", "command-r",
    "dbrx", "deci", "deepseek", "deepseek2", "deepseek2-ocr", "deepseek32", "deepseek4",
    "deepseek41", "dflash", "domynedge", "dots1", "dots3note", "dream", "eagle3",
    "ergo", "ernie4_5", "ernie4_5-moe", "eurobert", "exaone", "exaone-moe", "exaone4",
    "falcon", "falcon-h1", "flint", "gemma", "gemma-embedding", "gemma-embedding2",
    "gemma2", "gemma3", "gemma3n", "gemma4", "gemma4-assistant", "glm-dsa", "glm-loop",
    "glm4", "glm4moe", "glm5-next", "gpt-oss", "gpt2", "gptj", "gptneox", "granite",
    "granite_swa", "granitehybrid", "granitemoe", "graniteswitch", "grok", "grovemoe",
    "hrm_text", "hunyuan-dense", "hunyuan-moe", "hunyuan_vl", "hy_v3", "hy_v4",
    "hy_v4_flash", "inkling2", "inkling2_loop", "internlm2", "jais", "jais2", "jamba",
    "jina-bert-v2", "jina-bert-v3", "k2-horizon", "kimi-k3", "kimi-k31", "kimi-linear",
    "kokoro", "laguna", "lfm2", "lfm2moe", "lfm3", "limite", "llada", "llada-moe",
    "llama", "llama-embed", "llama4", "maincoder", "maion-coder", "mamba", "mamba2",
    "maple", "mellum", "metis16", "mimo2", "minicpm", "minicpm3", "minicpm5_moe",
    "minimax-01", "minimax-m2", "minimax-m3", "mistral-large4", "mistral3", "mistral4",
    "modern-bert", "moshi", "mpt", "muse-glimmer", "muse-spark", "nanbeige",
    "nemochonk", "nemotron", "nemotron_h", "nemotron_h_moe", "neo-bert", "nomic-bert",
    "nomic-bert-moe", "olmo", "olmo2", "olmoe", "openelm", "orion", "paddleocr",
    "pangu-embedded", "phi2", "phi3", "phimoe", "plamo", "plamo2", "plamo3", "plm",
    "pockettts", "quark", "qwen", "qwen2", "qwen2moe", "qwen2vl", "qwen3", "qwen35",
    "qwen35moe", "qwen3moe", "qwen3next", "qwen3tts", "qwen3vl", "qwen3vlmoe",
    "qwen4exp", "raon1", "refact", "ricursive", "rnd1", "rwkv6", "rwkv6qwen2", "rwkv7",
    "seed_oss", "sensenova_u1", "smallthinker", "smollm3", "spark2_5", "stablelm",
    "starcoder", "starcoder2", "step35", "t5", "t5encoder", "talkie", "tiny-voca",
    "vllm-decision2", "wavtokenizer-dec", "xing4_0", "xverse", "zaya1", "zonos3"
})

GGUF_VALUE_TYPES = {
    0: "UINT8", 1: "INT8", 2: "UINT16", 3: "INT16", 4: "UINT32",
    5: "INT32", 6: "FLOAT32", 7: "BOOL", 8: "STRING", 9: "ARRAY",
    10: "UINT64", 11: "INT64", 12: "FLOAT64",
}


class GGUFError(ValueError):
    pass


@dataclass
class TensorInfo:
    name: str
    dimensions: List[int]
    ggml_type: int
    offset: int

    @property
    def element_count(self) -> int:
        total = 1
        for dimension in self.dimensions:
            total *= int(dimension)
        return total

    @property
    def quant_name(self) -> str:
        return GGML_QUANT_TYPES.get(self.ggml_type, f"TYPE_{self.ggml_type}")


@dataclass
class GGUFInfo:
    path: Path
    version: int
    endian: str
    alignment: int
    metadata: Dict[str, Any] = field(default_factory=dict)
    tensors: List[TensorInfo] = field(default_factory=list)
    tensor_count_header: int = 0
    metadata_count: int = 0

    # ------------------------------------------------------------------
    @property
    def architecture(self) -> str:
        value = self.metadata.get("general.architecture")
        return str(value) if value else ""

    @property
    def model_name(self) -> str:
        for key in ("general.name", "general.basename"):
            value = self.metadata.get(key)
            if value:
                return str(value)
        return self.path.stem

    @property
    def file_type(self) -> int:
        value = self.metadata.get("general.file_type")
        try:
            return int(value) if value is not None else -1
        except (TypeError, ValueError):
            return -1

    @property
    def quantization(self) -> str:
        if self.file_type >= 0:
            label = LLAMA_FILE_TYPES.get(self.file_type)
            if label:
                return label
        # Fall back to the most common quantised weight tensor type.
        counts: Dict[int, int] = {}
        for tensor in self.tensors:
            if len(tensor.dimensions) >= 2:  # ignore 1-D tensors (biases/norms)
                counts[tensor.ggml_type] = counts.get(tensor.ggml_type, 0) + 1
        if counts:
            dominant = max(counts.items(), key=lambda item: item[1])[0]
            return GGML_QUANT_TYPES.get(dominant, f"TYPE_{dominant}")
        return "UNKNOWN"

    def context_length(self) -> Optional[int]:
        arch = self.architecture
        for key in (f"{arch}.context_length", "general.context_length"):
            value = self.metadata.get(key)
            try:
                if value is not None and int(value) > 0:
                    return int(value)
            except (TypeError, ValueError):
                continue
        return None

    def int_key(self, suffix: str, default: int = 0) -> int:
        arch = self.architecture
        for key in (f"{arch}.{suffix}", f"general.{suffix}"):
            value = self.metadata.get(key)
            try:
                if value is not None:
                    return int(value)
            except (TypeError, ValueError):
                continue
        return default

    @property
    def block_count(self) -> int:
        return self.int_key("block_count")

    @property
    def embedding_length(self) -> int:
        return self.int_key("embedding_length")

    @property
    def parameter_count(self) -> int:
        return sum(tensor.element_count for tensor in self.tensors)

    @property
    def vocab_size(self) -> int:
        tokens = self.metadata.get("tokenizer.ggml.tokens")
        if isinstance(tokens, list):
            return len(tokens)
        return self.int_key("vocab_size")

    @property
    def chat_template(self) -> str:
        for key in ("tokenizer.chat_template", "general.chat_template"):
            value = self.metadata.get(key)
            if isinstance(value, str) and value.strip():
                return value
        return ""

    @property
    def bos_id(self) -> int:
        return self.int_key("bos_token_id", -1)

    @property
    def eos_id(self) -> int:
        return self.int_key("eos_token_id", -1)


class GGUFReader:
    def __init__(self, path: os.PathLike[str] | str) -> None:
        self.path = Path(path)
        self.endian = "<"
        self.version = 0
        self.alignment = GGUF_DEFAULT_ALIGNMENT

    # ------------------------------------------------------------------
    def _read(self, handle, size: int) -> bytes:
        data = handle.read(size)
        if len(data) != size:
            raise GGUFError(f"unexpected end of file (needed {size} bytes, got {len(data)})")
        return data

    def _unpack(self, handle, fmt: str) -> tuple:
        size = struct.calcsize(fmt)
        return struct.unpack(self.endian + fmt, self._read(handle, size))

    def _value(self, handle) -> Any:
        (type_code,) = self._unpack(handle, "I")
        if type_code not in GGUF_VALUE_TYPES:
            raise GGUFError(f"unknown metadata value type {type_code}")
        if type_code == 0:
            return self._unpack(handle, "B")[0]
        if type_code == 1:
            return self._unpack(handle, "b")[0]
        if type_code == 2:
            return self._unpack(handle, "H")[0]
        if type_code == 3:
            return self._unpack(handle, "h")[0]
        if type_code == 4:
            return self._unpack(handle, "I")[0]
        if type_code == 5:
            return self._unpack(handle, "i")[0]
        if type_code == 6:
            return self._unpack(handle, "f")[0]
        if type_code == 7:
            return bool(self._unpack(handle, "B")[0])
        if type_code == 8:
            (length,) = self._unpack(handle, "Q")
            raw = self._read(handle, length)
            return raw.decode("utf-8", errors="replace")
        if type_code == 9:
            (element_type,) = self._unpack(handle, "I")
            (count,) = self._unpack(handle, "Q")
            if element_type not in GGUF_VALUE_TYPES or element_type == 9:
                raise GGUFError(f"invalid array element type {element_type}")
            return [self._read_value_of_type(handle, element_type) for _ in range(count)]
        if type_code == 10:
            return self._unpack(handle, "Q")[0]
        if type_code == 11:
            return self._unpack(handle, "q")[0]
        if type_code == 12:
            return self._unpack(handle, "d")[0]
        raise GGUFError(f"unhandled metadata value type {type_code}")

    def _read_value_of_type(self, handle, type_code: int) -> Any:
        if type_code == 8:
            (length,) = self._unpack(handle, "Q")
            return self._read(handle, length).decode("utf-8", errors="replace")
        mapping = {
            0: ("B",), 1: ("b",), 2: ("H",), 3: ("h",), 4: ("I",), 5: ("i",),
            6: ("f",), 7: ("B",), 10: ("Q",), 11: ("q",), 12: ("d",),
        }
        if type_code not in mapping:
            raise GGUFError(f"invalid array element type {type_code}")
        value = self._unpack(handle, mapping[type_code][0])[0]
        return bool(value) if type_code == 7 else value

    # ------------------------------------------------------------------
    def read(self) -> GGUFInfo:
        file_size = self.path.stat().st_size
        if file_size < 24:
            raise GGUFError("file too small to be a valid GGUF")
        with open(self.path, "rb") as handle:
            magic_bytes = self._read(handle, 4)
            if struct.unpack("<I", magic_bytes)[0] != GGUF_MAGIC:
                raise GGUFError("bad magic number (not a GGUF file)")
            version_le = struct.unpack("<I", self._read(handle, 4))[0]
            if version_le in (1, 2, 3):
                self.endian = "<"
                self.version = version_le
            else:
                version_be = struct.unpack(">I", struct.pack("<I", version_le))[0]
                if version_be in (1, 2, 3):
                    self.endian = ">"
                    self.version = version_be
                    handle.seek(4)
                    self._read(handle, 4)
                else:
                    raise GGUFError(f"unsupported GGUF version {version_le}")
            if self.version > GGUF_VERSION:
                raise GGUFError(
                    f"GGUF version {self.version} is newer than supported version {GGUF_VERSION}"
                )
            tensor_count = self._unpack(handle, "Q")[0]
            metadata_count = self._unpack(handle, "Q")[0]
            if tensor_count > 5_000_000 or metadata_count > 2_000_000:
                raise GGUFError("implausible header counts")

            metadata: Dict[str, Any] = {}
            for _ in range(metadata_count):
                (key_length,) = self._unpack(handle, "Q")
                key = self._read(handle, key_length).decode("utf-8", errors="replace")
                metadata[key] = self._value(handle)

            alignment_value = metadata.get("general.alignment")
            if isinstance(alignment_value, int) and alignment_value in (16, 32, 64):
                self.alignment = alignment_value

            tensors: List[TensorInfo] = []
            for _ in range(tensor_count):
                (name_length,) = self._unpack(handle, "Q")
                name = self._read(handle, name_length).decode("utf-8", errors="replace")
                (n_dims,) = self._unpack(handle, "I")
                if n_dims > GGML_MAX_DIMS:
                    raise GGUFError(f"tensor {name!r} has {n_dims} dimensions")
                dimensions = [self._unpack(handle, "Q")[0] for _ in range(n_dims)]
                (ggml_type,) = self._unpack(handle, "I")
                (offset,) = self._unpack(handle, "Q")
                tensors.append(TensorInfo(name=name, dimensions=dimensions, ggml_type=ggml_type, offset=offset))

        return GGUFInfo(
            path=self.path,
            version=self.version,
            endian=self.endian,
            alignment=self.alignment,
            metadata=metadata,
            tensors=tensors,
            tensor_count_header=tensor_count,
            metadata_count=metadata_count,
        )


def parse_gguf(path: os.PathLike[str] | str) -> GGUFInfo:
    return GGUFReader(path).read()
