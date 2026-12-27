import pytest
from app.model_manager.gguf import GGUFError, parse_gguf, LLAMA_CPP_ARCHITECTURES
from tests.helpers_gguf import build, kv_str, kv_u32, kv_u64, kv_str_array, tensor


def test_reads_real_metadata(tmp_path):
    kvs = [
        kv_str("general.architecture", "qwen35"),
        kv_str("general.name", "Qwen3.5-9B-Test"),
        kv_u32("general.file_type", 15),
        kv_u32("qwen35.block_count", 32),
        kv_u32("qwen35.embedding_length", 4096),
        kv_u32("qwen35.context_length", 262144),
        kv_str_array("tokenizer.ggml.tokens", ["a", "b", "c"]),
    ]
    tensors = [tensor("blk.0.attn_q.weight", [4096, 4096], 12), tensor("output_norm.weight", [4096], 0)]
    path = build(tmp_path / "m.gguf", kvs, tensors)
    info = parse_gguf(path)
    assert info.architecture == "qwen35"
    assert info.model_name == "Qwen3.5-9B-Test"
    assert info.quantization == "Q4_K_M"
    assert info.block_count == 32
    assert info.context_length() == 262144
    assert info.vocab_size == 3
    assert info.architecture in LLAMA_CPP_ARCHITECTURES
    assert len(info.tensors) == 2
    assert info.tensors[0].quant_name == "Q4_K"
    assert info.parameter_count == 4096 * 4096 + 4096


def test_rejects_bad_magic(tmp_path):
    path = tmp_path / "bad.gguf"
    path.write_bytes(b"NOPE" + b"\x00" * 64)
    with pytest.raises(GGUFError, match="magic"):
        parse_gguf(path)


def test_rejects_truncated(tmp_path):
    path = tmp_path / "short.gguf"
    path.write_bytes(b"GGUF")
    with pytest.raises(GGUFError):
        parse_gguf(path)


def test_rejects_future_version(tmp_path):
    path = tmp_path / "v9.gguf"
    path.write_bytes(b"GGUF" + (9).to_bytes(4, "little") + b"\x00" * 16)
    with pytest.raises(GGUFError, match="version"):
        parse_gguf(path)


def test_unknown_architecture_is_not_accepted(tmp_path):
    path = build(tmp_path / "x.gguf", [kv_str("general.architecture", "qwen3.5")], [])
    assert parse_gguf(path).architecture not in LLAMA_CPP_ARCHITECTURES
