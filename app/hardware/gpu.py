"""Vulkan enumeration through the Vulkan loader.

Implemented directly with ``ctypes`` so the application does not depend on the
Python ``vulkan`` package or on PySide.  Only the small, stable subset of the
API needed to identify physical devices and their memory heaps is used.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

VK_SUCCESS = 0
VK_PHYSICAL_DEVICE_TYPE_OTHER = 0
VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU = 1
VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU = 2
VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU = 3
VK_PHYSICAL_DEVICE_TYPE_CPU = 4
VK_MEMORY_HEAP_DEVICE_LOCAL_BIT = 1 << 0

_DEVICE_TYPES = {
    VK_PHYSICAL_DEVICE_TYPE_OTHER: "other",
    VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU: "integrated",
    VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU: "discrete",
    VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU: "virtual",
    VK_PHYSICAL_DEVICE_TYPE_CPU: "cpu",
}

_VENDOR_NAMES = {
    0x1002: "AMD",
    0x10DE: "NVIDIA",
    0x8086: "Intel",
    0x13B5: "ARM",
    0x5143: "Qualcomm",
    0x106B: "Apple",
}

_VK_MAX_DEVICE_NAME = 256
_PROPERTIES_BUFFER = 1024
_MEMORY_BUFFER = 1024


@dataclass
class VulkanDevice:
    name: str
    vendor_id: int
    device_id: int
    vendor_name: str
    device_type: str
    api_version: str
    driver_version_raw: int
    device_local_memory: int = 0
    heap_count: int = 0

    @property
    def is_discrete(self) -> bool:
        return self.device_type == "discrete"


@dataclass
class VulkanSummary:
    available: bool
    devices: List[VulkanDevice] = field(default_factory=list)
    message: str = ""
    loader_version: str = ""


class _VulkanLoader:
    """Minimal ctypes binding for the Vulkan 1.x loader."""

    def __init__(self) -> None:
        self.lib = None
        self.instance = None
        self._load()

    def _load(self) -> None:
        candidates: List[str] = []
        if sys.platform == "win32":
            candidates = ["vulkan-1.dll"]
        elif sys.platform == "darwin":
            candidates = ["libvulkan.1.dylib", "libvulkan.dylib"]
        else:
            candidates = ["libvulkan.so.1", "libvulkan.so"]
        for name in candidates:
            try:
                self.lib = ctypes.CDLL(name)
                return
            except OSError:
                continue
        raise OSError("Vulkan loader not found")

    # ------------------------------------------------------------------
    def _bind(self, name: str, restype, argtypes):
        function = getattr(self.lib, name)
        function.restype = restype
        function.argtypes = argtypes
        return function

    def create_instance(self) -> int:
        vk_create_instance = self._bind(
            "vkCreateInstance", ctypes.c_int,
            [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)],
        )
        app_name = b"SonuAI"
        engine_name = b"none"

        class VkApplicationInfo(ctypes.Structure):
            _fields_ = [
                ("sType", ctypes.c_int),
                ("pNext", ctypes.c_void_p),
                ("pApplicationName", ctypes.c_char_p),
                ("applicationVersion", ctypes.c_uint32),
                ("pEngineName", ctypes.c_char_p),
                ("engineVersion", ctypes.c_uint32),
                ("apiVersion", ctypes.c_uint32),
            ]

        class VkInstanceCreateInfo(ctypes.Structure):
            _fields_ = [
                ("sType", ctypes.c_int),
                ("pNext", ctypes.c_void_p),
                ("flags", ctypes.c_uint32),
                ("pApplicationInfo", ctypes.POINTER(VkApplicationInfo)),
                ("enabledLayerCount", ctypes.c_uint32),
                ("ppEnabledLayerNames", ctypes.c_void_p),
                ("enabledExtensionCount", ctypes.c_uint32),
                ("ppEnabledExtensionNames", ctypes.c_void_p),
            ]

        app_info = VkApplicationInfo()
        app_info.sType = 0  # VK_STRUCTURE_TYPE_APPLICATION_INFO
        app_info.pApplicationName = app_name
        app_info.applicationVersion = 1
        app_info.pEngineName = engine_name
        app_info.engineVersion = 1
        app_info.apiVersion = (1 << 22) | (1 << 12) | 0  # Vulkan 1.1.0
        create_info = VkInstanceCreateInfo()
        create_info.sType = 1  # VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO
        create_info.pApplicationInfo = ctypes.pointer(app_info)
        instance = ctypes.c_void_p()
        result = vk_create_instance(ctypes.byref(create_info), None, ctypes.byref(instance))
        if result != VK_SUCCESS:
            raise OSError(f"vkCreateInstance failed with code {result}")
        self.instance = instance
        return 1

    def enumerate_devices(self) -> List[int]:
        if not self.instance:
            return []
        vk_enumerate = self._bind(
            "vkEnumeratePhysicalDevices", ctypes.c_int,
            [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p],
        )
        count = ctypes.c_uint32(0)
        result = vk_enumerate(self.instance, ctypes.byref(count), None)
        if result != VK_SUCCESS or count.value == 0:
            return []
        array_type = ctypes.c_void_p * count.value
        devices = array_type()
        result = vk_enumerate(self.instance, ctypes.byref(count), devices)
        if result != VK_SUCCESS:
            return []
        return [devices[i] for i in range(count.value)]

    def device_properties(self, device: int) -> VulkanDevice:
        vk_get_properties = self._bind(
            "vkGetPhysicalDeviceProperties", None, [ctypes.c_void_p, ctypes.c_void_p]
        )
        buffer = ctypes.create_string_buffer(_PROPERTIES_BUFFER)
        vk_get_properties(device, buffer)
        raw = buffer.raw
        api_version, driver_version, vendor_id, device_id, device_type = (
            int.from_bytes(raw[0:4], "little"),
            int.from_bytes(raw[4:8], "little"),
            int.from_bytes(raw[8:12], "little"),
            int.from_bytes(raw[12:16], "little"),
            int.from_bytes(raw[16:20], "little", signed=True),
        )
        name_bytes = raw[20:20 + _VK_MAX_DEVICE_NAME].split(b"\x00", 1)[0]
        name = name_bytes.decode("utf-8", errors="replace") or "Unknown GPU"
        return VulkanDevice(
            name=name,
            vendor_id=vendor_id,
            device_id=device_id,
            vendor_name=_VENDOR_NAMES.get(vendor_id, f"0x{vendor_id:04X}"),
            device_type=_DEVICE_TYPES.get(device_type, f"type{device_type}"),
            api_version=self._format_version(api_version),
            driver_version_raw=driver_version,
        )

    def device_local_memory(self, device: int) -> Tuple[int, int]:
        vk_get_memory = self._bind(
            "vkGetPhysicalDeviceMemoryProperties", None, [ctypes.c_void_p, ctypes.c_void_p]
        )
        buffer = ctypes.create_string_buffer(_MEMORY_BUFFER)
        vk_get_memory(device, buffer)
        raw = buffer.raw
        memory_type_count = int.from_bytes(raw[0:4], "little")
        heap_count = int.from_bytes(raw[4 + 32 * 8:4 + 32 * 8 + 4], "little")
        total = 0
        for index in range(min(heap_count, 16)):
            offset = 4 + 32 * 8 + 4 + index * 16
            size = int.from_bytes(raw[offset:offset + 8], "little")
            flags = int.from_bytes(raw[offset + 8:offset + 12], "little")
            if flags & VK_MEMORY_HEAP_DEVICE_LOCAL_BIT:
                total += size
        return total, heap_count

    def destroy(self) -> None:
        if self.instance and self.lib is not None:
            try:
                vk_destroy = getattr(self.lib, "vkDestroyInstance")
                vk_destroy.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                vk_destroy.restype = None
                vk_destroy(self.instance, None)
            except Exception:
                pass
            self.instance = None

    @staticmethod
    def _format_version(version: int) -> str:
        major = (version >> 22) & 0x3FF
        minor = (version >> 12) & 0x3FF
        patch = version & 0xFFF
        return f"{major}.{minor}.{patch}"


def _enumerate_via_loader() -> VulkanSummary:
    loader = _VulkanLoader()
    try:
        loader.create_instance()
        devices: List[VulkanDevice] = []
        for handle in loader.enumerate_devices():
            info = loader.device_properties(handle)
            try:
                info.device_local_memory, info.heap_count = loader.device_local_memory(handle)
            except Exception:
                info.device_local_memory = 0
            devices.append(info)
        return VulkanSummary(available=True, devices=devices, message=f"{len(devices)} Vulkan device(s)")
    except OSError as exc:
        return VulkanSummary(available=False, message=str(exc))
    finally:
        loader.destroy()


def _enumerate_via_vulkaninfo() -> VulkanSummary:
    binary = shutil.which("vulkaninfo")
    if not binary:
        return VulkanSummary(available=False, message="vulkaninfo not found")
    try:
        completed = subprocess.run(
            [binary, "--summary"],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return VulkanSummary(available=False, message=f"vulkaninfo failed: {exc}")
    output = completed.stdout or ""
    devices: List[VulkanDevice] = []
    current: Optional[VulkanDevice] = None
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith("GPU") and ":" in stripped:
            if current is not None:
                devices.append(current)
            current = VulkanDevice(
                name=stripped.split(":", 1)[1].strip() or "Unknown GPU",
                vendor_id=0,
                device_id=0,
                vendor_name="",
                device_type="unknown",
                api_version="",
                driver_version_raw=0,
            )
        elif current is not None and "deviceName" in stripped:
            current.name = stripped.split("=", 1)[-1].strip()
        elif current is not None and "deviceType" in stripped:
            current.device_type = stripped.split("=", 1)[-1].strip().lower()
    if current is not None:
        devices.append(current)
    if devices:
        return VulkanSummary(available=True, devices=devices, message="detected via vulkaninfo")
    return VulkanSummary(available=False, message="vulkaninfo reported no devices")


def vulkan_summary() -> VulkanSummary:
    """Return Vulkan availability and device details (never raises)."""
    try:
        summary = _enumerate_via_loader()
    except Exception as exc:  # loader ABI mismatch, driver crash, etc.
        summary = VulkanSummary(available=False, message=f"Vulkan loader error: {exc}")
    if summary.available:
        return summary
    try:
        fallback = _enumerate_via_vulkaninfo()
    except Exception as exc:
        fallback = VulkanSummary(available=False, message=str(exc))
    if fallback.available:
        return fallback
    return summary
