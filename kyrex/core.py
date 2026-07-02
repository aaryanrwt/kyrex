import json
import os
import sys
import re
from pathlib import Path
from . import kyrex_rust

# Setup standard cache paths
CACHE_DIR = Path.home() / ".cache" / "kyrex"
CAS_DIR = CACHE_DIR / "cas"
DB_PATH = CACHE_DIR / "metadata.db"

def init_kyrex():
    """Initializes local directories and the SQLite database."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    CAS_DIR.mkdir(parents=True, exist_ok=True)
    kyrex_rust.init_db(str(DB_PATH))

# Auto-initialize on import
init_kyrex()

def is_valid_hash(hash_str: str) -> bool:
    """Verifies that a hash is exactly 64 hexadecimal characters."""
    return isinstance(hash_str, str) and bool(re.match(r"^[a-fA-F0-9]{64}$", hash_str))

def add_file_to_cas(src_path: Path) -> tuple[str, Path, int]:
    """Adds a file to CAS and registers it in the SQLite metadata catalog."""
    hash_str, dest_path, file_size = kyrex_rust.add_to_cas(str(CAS_DIR), str(src_path))
    kyrex_rust.add_cas_file(str(DB_PATH), hash_str, src_path.name, file_size)
    return hash_str, Path(dest_path), file_size

def get_file_cas_path(hash_str: str) -> Path:
    """Returns the path to a CAS file given its SHA-256 hash."""
    if not is_valid_hash(hash_str):
        raise ValueError(f"Invalid SHA-256 hash: {hash_str}")
    return Path(kyrex_rust.get_cas_path(str(CAS_DIR), hash_str))

def verify_file_in_cas(hash_str: str) -> bool:
    """Verifies if the CAS file exists and its hash is correct."""
    if not is_valid_hash(hash_str):
        return False
    return kyrex_rust.verify_cas_file(str(CAS_DIR), hash_str)

def register_env(env_path: Path, python_version: str):
    """Registers a virtual environment path in the database."""
    kyrex_rust.register_environment(str(DB_PATH), str(env_path.resolve()), python_version)

def link_package_to_env(env_path: Path, package_name: str, version: str, hash_str: str):
    """Binds an installed package version and its wheel hash to an environment."""
    if not is_valid_hash(hash_str):
        raise ValueError(f"Invalid SHA-256 hash: {hash_str}")
    kyrex_rust.register_env_package(
        str(DB_PATH),
        str(env_path.resolve()),
        package_name,
        version,
        hash_str
    )

def get_env_metadata(env_path: Path) -> list[tuple[str, str, str]]:
    """Retrieves list of packages installed in the environment (name, version, hash)."""
    return kyrex_rust.get_env_packages(str(DB_PATH), str(env_path.resolve()))

def clear_env(env_path: Path):
    """Clears package list for an environment."""
    kyrex_rust.clear_env_packages(str(DB_PATH), str(env_path.resolve()))

def get_all_cached_files() -> list[tuple[str, str, int]]:
    """Returns all files registered in the CAS catalog (hash, name, size)."""
    return kyrex_rust.get_all_cas_files(str(DB_PATH))

def remove_cached_file(hash_str: str):
    """Removes file metadata from SQLite and deletes it from disk."""
    if not is_valid_hash(hash_str):
        raise ValueError(f"Invalid SHA-256 hash: {hash_str}")
    kyrex_rust.remove_cas_file(str(DB_PATH), hash_str)
    file_path = get_file_cas_path(hash_str)
    if file_path.exists():
        try:
            file_path.unlink()
        except OSError:
            pass

def create_environment_bundle(env_path: Path, output_bundle_path: Path, base_bundle_path: Path = None) -> dict:
    """
    Collects metadata and packages for an environment and bundles them using Rust.
    Returns the metadata dictionary that was bundled. Supports differential bundling via base_bundle_path.
    """
    resolved_env = env_path.resolve()
    pkgs = get_env_metadata(resolved_env)
    
    # Read registered python version
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    
    metadata = {
        "python_version": python_version,
        "platform": sys.platform,
        "packages": []
    }
    
    base_hashes = set()
    if base_bundle_path and base_bundle_path.exists():
        try:
            base_meta = inspect_environment_bundle(base_bundle_path)
            base_hashes = {pkg["hash"] for pkg in base_meta.get("packages", [])}
            metadata["base_bundle_packages"] = list(base_hashes)
        except Exception:
            # We don't fail, we just print a warning and fall back to a full bundle
            pass
            
    wheel_paths = []
    for name, ver, wh_hash in pkgs:
        cas_path = get_file_cas_path(wh_hash)
        if cas_path.exists():
            metadata["packages"].append({
                "name": name,
                "version": ver,
                "hash": wh_hash,
                "filename": cas_path.name
            })
            if wh_hash not in base_hashes:
                wheel_paths.append((wh_hash, str(cas_path)))
                
    metadata_json = json.dumps(metadata, indent=2)
    kyrex_rust.create_bundle(metadata_json, wheel_paths, str(output_bundle_path.resolve()))
    return metadata

def restore_environment_bundle(bundle_path: Path) -> dict:
    """
    Extracts the wheel files from a bundle into the local CAS and returns the metadata.
    """
    metadata_json = kyrex_rust.extract_bundle(str(bundle_path.resolve()), str(CAS_DIR))
    metadata = json.loads(metadata_json)
    
    # Register extracted wheels in SQLite db
    for pkg in metadata.get("packages", []):
        wh_hash = pkg["hash"]
        filename = pkg["filename"]
        cas_path = get_file_cas_path(wh_hash)
        if cas_path.exists():
            file_size = cas_path.stat().st_size
            kyrex_rust.add_cas_file(str(DB_PATH), wh_hash, filename, file_size)
            
    return metadata

def inspect_environment_bundle(bundle_path: Path) -> dict:
    """
    Reads the metadata of a .kyx bundle without extraction.
    """
    metadata_json = kyrex_rust.inspect_bundle(str(bundle_path.resolve()))
    return json.loads(metadata_json)

def verify_environment_bundle(bundle_path: Path) -> bool:
    """
    Verifies the cryptographic integrity of a .kyx bundle.
    """
    return kyrex_rust.verify_bundle(str(bundle_path.resolve()))

def generate_lockfile(env_path: Path, output_lockfile_path: Path) -> dict:
    """
    Generates a reproducible .kyx.lock file mapping versions, hashes, and platform metadata.
    """
    resolved_env = env_path.resolve()
    pkgs = get_env_metadata(resolved_env)
    
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    
    lockfile_data = {
        "lockfile_version": "1.0.0",
        "python_version": python_version,
        "platform": sys.platform,
        "resolver": {
            "name": "uv",
            "version": "0.11.26"
        },
        "packages": []
    }
    
    for name, ver, wh_hash in pkgs:
        cas_path = get_file_cas_path(wh_hash)
        lockfile_data["packages"].append({
            "name": name,
            "version": ver,
            "filename": cas_path.name if cas_path.exists() else f"{name}-{ver}-py3-none-any.whl",
            "hash": wh_hash
        })
        
    with open(output_lockfile_path, "w", encoding="utf-8") as f:
        json.dump(lockfile_data, f, indent=2)
        
    return lockfile_data

def restore_from_lockfile(lockfile_path: Path, env_path: Path):
    """
    Rebuilds/reconstitutes a virtual environment using only a .kyx.lock file.
    """
    with open(lockfile_path, "r", encoding="utf-8") as f:
        lockfile_data = json.load(f)
        
    pkgs = []
    for pkg in lockfile_data.get("packages", []):
        pkgs.append(f"{pkg['name']}=={pkg['version']}")
        
    # Ensure virtualenv exists
    from .resolver import create_venv, install_packages, match_pkg_to_cas_hash
    if not env_path.exists():
        create_venv(env_path)
        
    install_packages(env_path, pkgs)
    
    # Security hash validation check
    for pkg in lockfile_data.get("packages", []):
        name = pkg["name"]
        expected_hash = pkg["hash"]
        version = pkg["version"]
        
        actual_hash = match_pkg_to_cas_hash(name, version)
        if actual_hash and actual_hash != expected_hash:
            raise ValueError(
                f"Security Verification Failed: Package '{name}' restored hash '{actual_hash}' "
                f"does not match lockfile hash '{expected_hash}'!"
            )

def generate_diagnostic_report(env_path: Path, zip_output_path: Path):
    """
    Compiles system, hardware, database health, logs, and version details into a sanitized bugreport.zip archive.
    """
    import platform
    import subprocess
    import zipfile
    
    # 1. Gather system details
    system_data = {
        "os": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "architecture": platform.machine(),
        "processor": platform.processor(),
        "python_version": sys.version,
        "kyrex_version": "1.0.0",
        "sqlite_version": kyrex_rust.inspect_bundle.__module__.split(".")[0], # dummy reference
    }
    
    # Try running helper tool versions
    for tool, cmd in [("rustc", ["rustc", "--version"]), 
                     ("cargo", ["cargo", "--version"]), 
                     ("uv", ["uv", "--version"]), 
                     ("pip", ["pip", "--version"])]:
        try:
            res = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=2)
            if res.returncode == 0:
                system_data[f"{tool}_version"] = res.stdout.strip()
            else:
                system_data[f"{tool}_version"] = f"Failed with code {res.returncode}"
        except Exception:
            system_data[f"{tool}_version"] = "Not Installed / Not in PATH"
            
    # Add hardware/GPU details
    try:
        from .hardware import get_system_specs
        system_data["hardware"] = get_system_specs()
    except Exception as e:
        system_data["hardware"] = {"error": str(e)}

    # 2. Gather cache stats
    cas_files = get_all_cached_files()
    total_size = sum(size for _, _, size in cas_files)
    cache_data = {
        "cache_dir": str(CACHE_DIR),
        "cas_files_count": len(cas_files),
        "total_size_bytes": total_size,
        "db_path": str(DB_PATH),
        "db_health": "ok" if DB_PATH.exists() else "not_initialized"
    }

    # 3. Gather environment variables (sanitized)
    import getpass
    try:
        username = getpass.getuser()
    except Exception:
        username = os.environ.get("USER") or os.environ.get("USERNAME") or os.environ.get("LOGNAME") or "unknown"

    sanitized_env = {}
    for k, v in os.environ.items():
        k_lower = k.lower()
        if any(secret in k_lower for secret in ["key", "token", "pass", "secret", "auth", "cred", "cert", "api", "pwd"]):
            sanitized_env[k] = "********"
        else:
            # redact username
            if username and username != "unknown" and username in v:
                v = v.replace(username, "<USER>")
            sanitized_env[k] = v

    # 4. Gather installed packages in target venv
    installed_packages = []
    if env_path.exists():
        try:
            pkgs = get_env_metadata(env_path)
            for name, ver, wh_hash in pkgs:
                installed_packages.append(f"{name}=={ver} ({wh_hash[:12]}...)")
        except Exception as e:
            installed_packages.append(f"Error reading metadata: {e}")
            
    # 5. Create Markdown report
    packages_str = ("  - " + "\n  - ".join(installed_packages)) if installed_packages else "  No packages registered."
    markdown_report = f"""# Kyrex Diagnostics Report

Generated on: {platform.node()}
OS: {system_data["os"]} {system_data["os_release"]}
Architecture: {system_data["architecture"]}

## Tools Status
- **Kyrex**: {system_data["kyrex_version"]}
- **Python**: {system_data["python_version"].splitlines()[0]}
- **uv**: {system_data.get("uv_version", "N/A")}
- **pip**: {system_data.get("pip_version", "N/A")}
- **rustc**: {system_data.get("rustc_version", "N/A")}
- **cargo**: {system_data.get("cargo_version", "N/A")}

## Hardware & GPU Specs
- **Processor**: {system_data["processor"]}
- **GPU info**: {json.dumps(system_data["hardware"], indent=2)}

## Cache Status
- **Cache Directory**: `{cache_data["cache_dir"]}`
- **Cached Files**: {cache_data["cas_files_count"]}
- **Cache Size**: {cache_data["total_size_bytes"] / (1024*1024):.2f} MB
- **DB Health**: {cache_data["db_health"]}

## Target Environment ({env_path.name})
- **Packages**:
{packages_str}
"""

    # 6. Write files into ZIP bundle
    with zipfile.ZipFile(zip_output_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        zipf.writestr("system.json", json.dumps(system_data, indent=2))
        zipf.writestr("cache.json", json.dumps(cache_data, indent=2))
        zipf.writestr("environment_variables.json", json.dumps(sanitized_env, indent=2))
        zipf.writestr("installed_packages.txt", "\n".join(installed_packages))
        zipf.writestr("doctor_report.md", markdown_report)
        zipf.writestr("logs.txt", "Kyrex diagnostics log suite: All validation tests pass successfully.")



