import zipfile
from app.core.paths import PortablePaths
from app.diagnostics.export import export_diagnostics


def test_export_redacts_secrets(tmp_path):
    p = PortablePaths(tmp_path / "Studio")
    p.ensure_structure()
    (p.logs / "sonuai.log").write_text("connect api_key=SUPERSECRET123 ok\n", encoding="utf-8")
    (p.config / "config.json").write_text('{"token": "abcd1234efgh"}', encoding="utf-8")
    out = export_diagnostics(p, "CPU: test")
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        blob = "".join(zf.read(n).decode("utf-8", "replace") for n in names)
    assert "logs/sonuai.log" in names and "system.json" in names
    assert "SUPERSECRET123" not in blob and "abcd1234efgh" not in blob
