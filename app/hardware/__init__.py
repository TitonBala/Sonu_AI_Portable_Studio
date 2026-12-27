"""Hardware detection: CPU, memory, GPU, Vulkan, inference backend availability."""

from app.hardware.detector import (
    BackendAvailability,
    CPUInfo,
    GPUInfo,
    HardwareInfo,
    detect_hardware,
)
from app.hardware.gpu import VulkanDevice, vulkan_summary
from app.hardware.memory import MemorySample, MemoryMonitor

__all__ = [
    "CPUInfo",
    "GPUInfo",
    "HardwareInfo",
    "BackendAvailability",
    "detect_hardware",
    "VulkanDevice",
    "vulkan_summary",
    "MemorySample",
    "MemoryMonitor",
]
