from app.core.paths import PortablePaths
from app.hardware.detector import detect_hardware
from app.hardware.memory import MemoryMonitor


def test_detection_never_raises_and_reports_memory(tmp_path):
    p = PortablePaths(tmp_path)
    p.ensure_structure()
    info = detect_hardware(p)
    assert info.cpu.logical_cores >= 1
    assert info.memory_total > 0
    assert info.backends.recommended_backend in {"none", "llama-server", "llama-cpp"}


def test_memory_monitor_samples():
    m = MemoryMonitor()
    s = m.sample()
    assert s.total_bytes > 0 and 0 <= s.used_percent <= 100
