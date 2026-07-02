import os
import sys
import platform
import subprocess
import re
from pathlib import Path

def detect_cuda_version() -> str | None:
    """Detects the installed CUDA version, returning e.g. '12.4' or None."""
    # 1. Check environment variables
    cuda_path = os.environ.get("CUDA_PATH")
    if cuda_path:
        # CUDA_PATH is often like C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4
        match = re.search(r"v(\d+\.\d+)", cuda_path)
        if match:
            return match.group(1)

    # 2. Try running nvcc
    try:
        res = subprocess.run("nvcc --version", shell=True, capture_output=True, text=True)
        if res.returncode == 0:
            match = re.search(r"release (\d+\.\d+)", res.stdout)
            if match:
                return match.group(1)
    except Exception:
        pass

    # 3. Check Windows System32 nvcuda.dll version
    if sys.platform == "win32":
        try:
            # We can scan the default CUDA install directories
            cuda_dir = Path("C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA")
            if cuda_dir.exists():
                versions = [d.name for d in cuda_dir.iterdir() if d.is_dir() and d.name.startswith("v")]
                if versions:
                    # Return the highest version found
                    versions.sort(key=lambda x: [int(c) for c in x[1:].split(".")])
                    return versions[-1][1:]
        except Exception:
            pass

    # 4. Try nvidia-smi
    try:
        res = subprocess.run("nvidia-smi", shell=True, capture_output=True, text=True)
        if res.returncode == 0:
            match = re.search(r"CUDA Version:\s*(\d+\.\d+)", res.stdout)
            if match:
                return match.group(1)
    except Exception:
        pass

    return None

def detect_gpu() -> str | None:
    """Detects GPU brand/model, returning e.g. 'NVIDIA GeForce RTX 4070' or None."""
    # 1. On Windows, query WMIC
    if sys.platform == "win32":
        try:
            res = subprocess.run(
                "wmic path win32_VideoController get name",
                shell=True,
                capture_output=True,
                text=True
            )
            if res.returncode == 0:
                lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
                # The first line is header "Name"
                if len(lines) > 1:
                    # Let's filter for NVIDIA or AMD or Intel
                    for name in lines[1:]:
                        if "NVIDIA" in name.upper() or "AMD" in name.upper() or "RTX" in name.upper():
                            return name
                    return lines[1]
        except Exception:
            pass

    # 2. Fallback to nvidia-smi
    try:
        res = subprocess.run(
            "nvidia-smi --query-gpu=gpu_name --format=csv,noheader",
            shell=True,
            capture_output=True,
            text=True
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass

    return None

def get_system_specs() -> dict:
    """Returns a dictionary containing host specs."""
    return {
        "os": sys.platform,
        "arch": platform.machine(),
        "gpu": detect_gpu(),
        "cuda_version": detect_cuda_version(),
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
    }

def get_cuda_wheel_url(pkg_name: str, cuda_ver: str | None) -> str | None:
    """
    Returns the wheel index/find-links URL for CUDA optimized packages if applicable.
    Supports PyTorch mapping.
    """
    if pkg_name.lower() in ("torch", "torchvision", "torchaudio"):
        if not cuda_ver:
            return None
        
        # Parse major.minor
        try:
            parts = cuda_ver.split(".")
            major = int(parts[0])
            minor = int(parts[1]) if len(parts) > 1 else 0
        except ValueError:
            return None

        # Map to PyTorch index versions
        # PyTorch has indices for: cu118, cu121, cu124, cu126 etc.
        if major == 12:
            if minor >= 4:
                return "https://download.pytorch.org/whl/cu124"
            else:
                return "https://download.pytorch.org/whl/cu121"
        elif major == 11:
            if minor >= 8:
                return "https://download.pytorch.org/whl/cu118"
            else:
                return "https://download.pytorch.org/whl/cu117"
        elif major > 12:
            # Future proof: use latest stable 12.4
            return "https://download.pytorch.org/whl/cu124"
            
    return None
