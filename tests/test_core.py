import json
from app.core.paths import PortablePaths
from app.core.config import ConfigStore
from app.core.logging import redact_text


def test_portable_paths_relocatable(tmp_path):
    p = PortablePaths(tmp_path / "Any Drive" / "Sonu")
    p.ensure_structure()
    assert (p.root / "Models" / "GGUF").is_dir()
    assert p.is_within_root(p.projects / "x")
    assert not p.is_within_root(tmp_path / "elsewhere")


def test_models_dir_ships_empty(tmp_path):
    p = PortablePaths(tmp_path)
    p.ensure_structure()
    weights = [f for f in p.models.rglob("*") if f.is_file() and f.name != ".gitkeep"]
    assert weights == []


def test_config_roundtrip_and_corruption_recovery(tmp_path):
    p = PortablePaths(tmp_path)
    p.ensure_structure()
    store = ConfigStore(p)
    store.load()
    store.update(lambda c: setattr(c.inference, "context_size", 4096))
    again = ConfigStore(p).load()
    assert again.inference.context_size == 4096
    (p.config / "config.json").write_text("{not json", encoding="utf-8")
    recovered = ConfigStore(p).load()
    assert recovered.inference.context_size == 2048
    assert list(p.backups.glob("config.corrupt-*.json"))
    json.loads((p.config / "config.json").read_text())


def test_redaction():
    text = "token=abcd1234efgh password: hunter22 Bearer abcdefghijkl"
    out = redact_text(text)
    assert "hunter22" not in out and "abcd1234efgh" not in out and "abcdefghijkl" not in out


def test_redaction_json_and_plain_forms():
    samples = ['{"token": "abcd1234efgh"}', "api_key=SUPERSECRET123 ok", "password: hunter22", "PASSWORD='p4ssw0rd!'"]
    for text in samples:
        out = redact_text(text)
        assert "REDACTED" in out
        for secret in ["abcd1234efgh", "SUPERSECRET123", "hunter22", "p4ssw0rd"]:
            assert secret not in out
