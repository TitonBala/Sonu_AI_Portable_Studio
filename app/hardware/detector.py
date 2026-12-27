"""Automatic hardware and inference-backend detection.

Everything here is best-effort and must never raise: a detection failure is
reported as an explicit "unknown" value plus a diagnostic message, because the
application still has to start on machines with unusual configurations.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from app.core.logging import get_logger
from app.core.paths import PortablePaths
from app.hardware.gpu import VulkanSummary, vulkan_summary

log = get_logger("hardware")

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class CPUInfo:
    name: str = "Unknown CPU"
    physical_cores: int = 0
    logical_cores: int = 0
    architecture: str = platform.machine()
    features: List[str] = field(default_factory=list)
    frequency_mhz: float = 0.0


@dataclass
class GPUInfo:
    name: str = "Unknown GPU"
    vendor: str = ""
    device_type: str = "unknown"
    vram_bytes: int = 0
    driver_version: str = ""
    vulkan_device: bool = False
    source: str = ""


@dataclass
class BackendAvailability:
    llama_server_path: str = ""
    llama_cli_path: str = ""
    llama_cpp_available: bool = False
    llama_cpp_vulkan: bool = False
    onnxruntime_available: bool = False
    transformers_available: bool = False
    torch_available: bool = False
    cuda_available: bool = False
    vulkan_available: bool = False
    recommended_backend: str = "none"
    notes: List[str] = field(default_factory=list)


@dataclass
class HardwareInfo:
    platform: str = sys.platform
    windows_version: str = ""
    cpu: CPUInfo = field(default_factory=CPUInfo)
    memory_total: int = 0
    memory_available: int = 0
    gpus: List[GPUInfo] = field(default_factory=list)
    vulkan: Optional[VulkanSummary] = None
    backends: BackendAvailability = field(default_factory=BackendAvailability)
    detected_at: str = ""

    # ------------------------------------------------------------------
    @property
    def primary_gpu(self) -> Optional[GPUInfo]:
        discrete = [gpu for gpu in self.gpus if gpu.device_type == "discrete"]
        return discrete[0] if discrete else (self.gpus[0] if self.gpus else None)

    @property
    def total_vram(self) -> int:
        return sum(gpu.vram_bytes for gpu in self.gpus if gpu.device_type == "discrete")


# ----------------------------------------------------------------------
def _run_powershell(command: str, timeout: float = 20.0) -> str:
    if sys.platform != "win32":
        return ""
    try:
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_CREATE_NO_WINDOW,
        )
        return completed.stdout.strip() if completed.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError) as exc:
        log.debug("PowerShell detection failed: %s", exc)
        return ""


def _cpu_info() -> CPUInfo:
    info = CPUInfo(logical_cores=os.cpu_count() or 0)
    features: List[str] = []

    if sys.platform == "win32":
        name = _run_powershell(
            "(Get-CimInstance Win32_Processor | Select-Object -First 1).Name"
        )
        if name:
            info.name = name.strip()
        cores = _run_powershell(
            "(Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfCores -Sum).Sum"
        )
        if cores.isdigit():
            info.physical_cores = int(cores)
        logical = _run_powershell(
            "(Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfLogicalProcessors -Sum).Sum"
        )
        if logical.isdigit():
            info.logical_cores = int(logical)
        try:
            import ctypes

            feature_codes = {
                6: "SSE",
                9: "SSE2",
                13: "SSE3",
                36: "SSSE3",
                39: "AVX",
                40: "AVX2",
                41: "AVX512F",
            }
            kernel32 = ctypes.windll.kernel32
            for code, label in feature_codes.items():
                try:
                    if kernel32.IsProcessorFeaturePresent(code):
                        features.append(label)
                except Exception:
                    pass
        except Exception:
            pass
        if not info.name or info.name == "Unknown CPU":
            info.name = os.environ.get("PROCESSOR_IDENTIFIER", platform.processor() or "Unknown CPU")
    else:
        info.name = platform.processor() or "Unknown CPU"
        try:
            with open("/proc/cpuinfo", encoding="utf-8", errors="ignore") as handle:
                for line in handle:
                    if line.lower().startswith("model name"):
                        info.name = line.split(":", 1)[1].strip()
                        break
            with open("/proc/cpuinfo", encoding="utf-8", errors="ignore") as handle:
                text = handle.read()
            physical = re.findall(r"^physical id\s*:\s*(\d+)", text, re.MULTILINE)
            cores_per_socket = re.findall(r"^cpu cores\s*:\s*(\d+)", text, re.MULTILINE)
            if physical and cores_per_socket:
                info.physical_cores = len(set(physical)) * int(cores_per_socket[0])
            flags_match = re.search(r"^flags\s*:\s*(.+)$", text, re.MULTILINE)
            if flags_match:
                flags_text = flags_match.group(1).split()
                for flag, label in (("avx512f", "AVX512F"), ("avx2", "AVX2"), ("avx", "AVX"), ("sse4_2", "SSE4.2"), ("sse3", "SSE3"), ("ssse3", "SSSE3"), ("sse2", "SSE2"), ("sse", "SSE")):
                    if flag in flags_text:
                        features.append(label)
        except OSError:
            pass
        try:
            import psutil

            freq = psutil.cpu_freq()
            if freq:
                info.frequency_mhz = round(freq.max or freq.current, 1)
            if not info.physical_cores:
                info.physical_cores = psutil.cpu_count(logical=False) or 0
        except Exception:
            pass

    info.features = sorted(set(features), key=lambda item: ["SSE", "SSE2", "SSE3", "SSSE3", "SSE4.2", "AVX", "AVX2", "AVX512F"].index(item) if item in ["SSE", "SSE2", "SSE3", "SSSE3", "SSE4.2", "AVX", "AVX2", "AVX512F"] else 99)
    if not info.logical_cores:
        info.logical_cores = info.physical_cores or (os.cpu_count() or 0)
    return info


def _memory_info() -> tuple[int, int]:
    try:
        import psutil

        virtual = psutil.virtual_memory()
        return int(virtual.total), int(virtual.available)
    except Exception:
        pass
    if sys.platform == "win32":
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
    return 0, 0


def _windows_gpu_info() -> List[GPUInfo]:
    gpus: List[GPUInfo] = []
    command = (
        "Get-CimInstance Win32_VideoController | ForEach-Object { "
        "$ram = 0; try { $ram = [uint64]$_.AdapterRAM } catch {}; "
        "$driver = ''; try { $driver = $_.DriverVersion } catch {}; "
        "$name = ''; try { $name = $_.Name } catch {}; "
        "$status = ''; try { $status = $_.Status } catch {}; "
        "Write-Output ($name + '|' + $driver + '|' + $ram + '|' + $status) }"
    )
    output = _run_powershell(command)
    for line in output.splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        name = parts[0].strip() if len(parts) > 0 else ""
        driver = parts[1].strip() if len(parts) > 1 else ""
        try:
            vram = int(parts[2]) if len(parts) > 2 and parts[2].strip() else 0
        except ValueError:
            vram = 0
        if not name:
            continue
        vendor = ""
        lowered = name.lower()
        if "amd" in lowered or "radeon" in lowered or "ati" in lowered:
            vendor = "AMD"
        elif "nvidia" in lowered or "geforce" in lowered or "quadro" in lowered:
            vendor = "NVIDIA"
        elif "intel" in lowered:
            vendor = "Intel"
        gpus.append(
            GPUInfo(
                name=name,
                vendor=vendor,
                vram_bytes=vram,
                driver_version=driver,
                source="Win32_VideoController",
            )
        )
    return gpus


def _backend_availability(paths: PortablePaths, vulkan: VulkanSummary) -> BackendAvailability:
    availability = BackendAvailability(vulkan_available=vulkan.available)
    notes: List[str] = []

    inference_dir = paths.runtime_inference
    server_names = ["llama-server.exe", "llama-server", "llama_server.exe"]
    cli_names = ["llama-cli.exe", "llama-cli", "llama_cli.exe"]
    for name in server_names:
        candidate = inference_dir / name
        if candidate.is_file():
            availability.llama_server_path = str(candidate)
            break
    for name in cli_names:
        candidate = inference_dir / name
        if candidate.is_file():
            availability.llama_cli_path = str(candidate)
            break

    if availability.llama_server_path:
        try:
            completed = subprocess.run(
                [availability.llama_server_path, "--version"],
                capture_output=True,
                text=True,
                timeout=15,
                creationflags=_CREATE_NO_WINDOW,
            )
            availability.notes.append((completed.stdout or completed.stderr).strip().splitlines()[0])
        except (OSError, subprocess.SubprocessError) as exc:
            notes.append(f"llama-server --version failed: {exc}")

    try:
        import llama_cpp  # type: ignore

        availability.llama_cpp_available = True
        try:
            availability.llama_cpp_vulkan = bool(llama_cpp.llama_supports_gpu_offload())
        except Exception:
            availability.llama_cpp_vulkan = False
    except Exception:
        availability.llama_cpp_available = False

    try:
        import onnxruntime  # type: ignore

        availability.onnxruntime_available = True
    except Exception:
        availability.onnxruntime_available = False

    try:
        import torch  # type: ignore

        availability.torch_available = True
        try:
            availability.cuda_available = bool(torch.cuda.is_available())
        except Exception:
            availability.cuda_available = False
    except Exception:
        availability.torch_available = False

    try:
        import transformers  # type: ignore

        availability.transformers_available = True
    except Exception:
        availability.transformers_available = False

    # Only backends that are actually integrated may be recommended.
    if availability.llama_server_path:
        availability.recommended_backend = "llama-server"
    elif availability.llama_cpp_available:
        availability.recommended_backend = "llama-cpp"
    else:
        availability.recommended_backend = "none"
        notes.append("No integrated GGUF runtime found. Place llama-server.exe in Runtime/Inference.")

    if not vulkan.available:
        notes.append("Vulkan is unavailable; GPU acceleration will be disabled and CPU inference will be used.")
    availability.notes.extend(notes)
    return availability


def detect_hardware(paths: PortablePaths) -> HardwareInfo:
    """Detect CPU, memory, GPUs, Vulkan, and available inference runtimes."""
    info = HardwareInfo(detected_at=datetime.now().isoformat(timespec="seconds"))
    if sys.platform == "win32":
        try:
            info.windows_version = platform.version()
        except Exception:
            info.windows_version = ""
    info.cpu = _cpu_info()
    info.memory_total, info.memory_available = _memory_info()
    info.vulkan = vulkan_summary()

    gpus: List[GPUInfo] = []
    vulkan_devices = {device.name.lower(): device for device in (info.vulkan.devices if info.vulkan else [])}
    if sys.platform == "win32":
        gpus.extend(_windows_gpu_info())
    for gpu in gpus:
        matched = vulkan_devices.get(gpu.name.lower())
        if matched:
            gpu.vulkan_device = True
            gpu.vendor = gpu.vendor or matched.vendor_name
            if matched.is_discrete and matched.device_local_memory:
                gpu.vram_bytes = matched.device_local_memory
            gpu.device_type = matched.device_type
    for name, device in vulkan_devices.items():
        if not any(gpu.name.lower() == name for gpu in gpus):
            gpus.append(
                GPUInfo(
                    name=device.name,
                    vendor=device.vendor_name,
                    device_type=device.device_type,
                    vram_bytes=device.device_local_memory if device.is_discrete else 0,
                    driver_version="",
                    vulkan_device=True,
                    source="Vulkan",
                )
            )
    if not gpus:
        gpus.append(GPUInfo(name="No GPU detected", source="detection"))
    info.gpus = gpus
    info.backends = _backend_availability(paths, info.vulkan)
    log.info(
        "Hardware: cpu=%s cores=%s ram=%sMB vulkan=%s gpus=%s backend=%s",
        info.cpu.name,
        info.cpu.logical_cores,
        info.memory_total // (1024 * 1024),
        info.vulkan.available if info.vulkan else False,
        [gpu.name for gpu in info.gpus],
        info.backends.recommended_backend,
    )
    return info
