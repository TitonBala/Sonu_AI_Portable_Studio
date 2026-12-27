from app.core.paths import PortablePaths
from app.model_manager.discovery import scan_models, has_any_models
from tests.helpers_gguf import build, kv_str, kv_u32, tensor


def _paths(tmp_path):
    p = PortablePaths(tmp_path / "Studio")
    p.ensure_structure()
    return p


def test_empty_models_folder(tmp_path):
    p = _paths(tmp_path)
    assert scan_models(p) == []
    assert not has_any_models(p)


def test_invalid_and_valid_gguf(tmp_path):
    p = _paths(tmp_path)
    (p.model_dirs["GGUF"] / "broken.gguf").write_bytes(b"not a model at all, definitely")
    build(p.model_dirs["GGUF"] / "ok.gguf",
          [kv_str("general.architecture", "qwen35"), kv_str("general.name", "Q"),
           kv_u32("general.file_type", 15), kv_u32("qwen35.block_count", 32)],
          [tensor("blk.0.attn_q.weight", [8, 8], 12)])
    build(p.model_dirs["GGUF"] / "alien.gguf", [kv_str("general.architecture", "not-a-real-arch")], [])
    entries = {e.path.name: e for e in scan_models(p)}
    assert entries["broken.gguf"].status == "invalid"
    assert entries["ok.gguf"].compatible and entries["ok.gguf"].quantization == "Q4_K_M"
    assert entries["ok.gguf"].architecture == "qwen35"
    assert not entries["alien.gguf"].compatible
    assert entries["alien.gguf"].status == "unsupported"


def test_safetensors_and_onnx_are_not_marked_compatible(tmp_path):
    p = _paths(tmp_path)
    (p.model_dirs["Safetensors"] / "m.safetensors").write_bytes(b"x" * 16)
    (p.model_dirs["ONNX"] / "m.onnx").write_bytes(b"x" * 16)
    for entry in scan_models(p):
        assert not entry.compatible
        assert entry.status.startswith("unsupported")
