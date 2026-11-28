"""Runtime Hardware and Environment Diagnostic Tool for Open-Source Inference."""

import ctypes
import os
import platform
import sys
from pathlib import Path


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
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def get_memory_info():
    ms = MEMORYSTATUSEX()
    ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
    return {
        "total_phys_gb": round(ms.ullTotalPhys / (1024**3), 2),
        "avail_phys_gb": round(ms.ullAvailPhys / (1024**3), 2),
        "memory_load_pct": ms.dwMemoryLoad,
        "total_pagefile_gb": round(ms.ullTotalPageFile / (1024**3), 2),
        "avail_pagefile_gb": round(ms.ullAvailPageFile / (1024**3), 2),
    }


def main():
    print("=== Operating System & Hardware Diagnostic ===")
    print(f"Platform: {platform.platform()}")
    print(f"Python:   {sys.version.split()[0]} ({platform.architecture()[0]})")
    print(f"CPU count (logical): {os.cpu_count()}")

    mem = get_memory_info()
    print(f"Total Physical RAM:   {mem['total_phys_gb']} GB")
    print(f"Available RAM:        {mem['avail_phys_gb']} GB")
    print(f"Memory Load:          {mem['memory_load_pct']}%")
    print(f"Total Commit/Page:    {mem['total_pagefile_gb']} GB")
    print(f"Available Commit:     {mem['avail_pagefile_gb']} GB")

    print("\n=== Installed Machine Learning Packages ===")
    import importlib.util
    pkgs = [
        "torch",
        "transformers",
        "huggingface_hub",
        "accelerate",
        "onnxruntime",
        "httpx",
        "requests",
        "PIL",
        "openai",
        "google.genai",
    ]
    for pkg in pkgs:
        spec = importlib.util.find_spec(pkg)
        print(f"  {pkg:18s}: {'INSTALLED' if spec else 'NOT INSTALLED'}")

    print("\n=== Open-Source Provider Settings ===")
    backend_dir = str(Path(__file__).resolve().parents[1])
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    from app.core.config import get_settings
    settings = get_settings()
    print(f"  HF_TOKEN configured:     {bool(settings.hf_api_token)}")
    print(f"  HF_EXECUTION_MODE:       {settings.HF_EXECUTION_MODE}")
    print(f"  HF_VISION_MODEL:         {settings.HF_VISION_MODEL}")
    print(f"  HF_TEXT_MODEL:           {settings.HF_TEXT_MODEL}")
    print(f"  HF_AUDIO_MODEL:          {settings.HF_AUDIO_MODEL}")
    print(f"  OPEN_SOURCE_BASE_URL:    {settings.OPEN_SOURCE_BASE_URL or '(not set)'}")
    print(f"  OPEN_SOURCE_DEVICE:      {settings.OPEN_SOURCE_DEVICE}")
    print(f"  OPEN_SOURCE_PRECISION:   {settings.OPEN_SOURCE_PRECISION}")


if __name__ == "__main__":
    main()
