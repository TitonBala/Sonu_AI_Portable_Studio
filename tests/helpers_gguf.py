"""Builds minimal, spec-conformant GGUF v3 files for tests (no real weights)."""
import struct

def _s(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw

def kv_str(key, value):
    return _s(key) + struct.pack("<I", 8) + _s(value)

def kv_u32(key, value):
    return _s(key) + struct.pack("<I", 4) + struct.pack("<I", value)

def kv_u64(key, value):
    return _s(key) + struct.pack("<I", 10) + struct.pack("<Q", value)

def kv_str_array(key, values):
    body = struct.pack("<I", 8) + struct.pack("<Q", len(values)) + b"".join(_s(v) for v in values)
    return _s(key) + struct.pack("<I", 9) + body

def tensor(name, dims, ggml_type, offset=0):
    body = _s(name) + struct.pack("<I", len(dims))
    body += b"".join(struct.pack("<Q", d) for d in dims)
    return body + struct.pack("<I", ggml_type) + struct.pack("<Q", offset)

def build(path, kvs, tensors):
    blob = b"GGUF" + struct.pack("<I", 3) + struct.pack("<Q", len(tensors)) + struct.pack("<Q", len(kvs))
    blob += b"".join(kvs) + b"".join(tensors)
    path.write_bytes(blob)
    return path
