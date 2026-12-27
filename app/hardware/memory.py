"""Live memory sampling for model loading and runtime monitoring."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, List, Optional


@dataclass
class MemorySample:
    timestamp: str
    total_bytes: int
    available_bytes: int
    used_percent: float
    process_rss: int = 0

    @property
    def used_bytes(self) -> int:
        return self.total_bytes - self.available_bytes


def _psutil_memory() -> tuple[int, int]:
    import psutil

    virtual = psutil.virtual_memory()
    return int(virtual.total), int(virtual.available)


def _fallback_memory() -> tuple[int, int]:
    if os.name == "nt":
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return int(status.ullTotalPhys), int(status.ullAvailPhys)
        except Exception:
            pass
    try:
        page_size = os.sysconf("SC_PAGE_SIZE")
        pages = os.sysconf("SC_AVPHYS_PAGES")
        total_pages = os.sysconf("SC_PHYS_PAGES")
        return total_pages * page_size, pages * page_size
    except (ValueError, OSError, AttributeError):
        return 0, 0


def _process_rss() -> int:
    try:
        import psutil

        return int(psutil.Process(os.getpid()).memory_info().rss)
    except Exception:
        return 0


class MemoryMonitor:
    """Background sampler that keeps a bounded history of memory readings."""

    def __init__(self, interval: float = 1.0, history: int = 600) -> None:
        self.interval = interval
        self.history = history
        self.samples: List[MemorySample] = []
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._callbacks: List[Callable[[MemorySample], None]] = []

    def add_callback(self, callback: Callable[[MemorySample], None]) -> None:
        self._callbacks.append(callback)

    def remove_callback(self, callback: Callable[[MemorySample], None]) -> None:
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def sample(self) -> MemorySample:
        try:
            total, available = _psutil_memory()
        except Exception:
            total, available = _fallback_memory()
        used_percent = (total - available) / total * 100.0 if total else 0.0
        sample = MemorySample(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            total_bytes=total,
            available_bytes=available,
            used_percent=round(used_percent, 1),
            process_rss=_process_rss(),
        )
        self.samples.append(sample)
        if len(self.samples) > self.history:
            self.samples.pop(0)
        return sample

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="memory-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=2.0)
        self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            sample = self.sample()
            for callback in list(self._callbacks):
                try:
                    callback(sample)
                except Exception:
                    pass
            self._stop.wait(self.interval)

    def latest(self) -> Optional[MemorySample]:
        return self.samples[-1] if self.samples else None
