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

def create_environment_bundle(env_path: Path, output_bundle_path: Path) -> dict:
    """
    Collects metadata and packages for an environment and bundles them using Rust.
    Returns the metadata dictionary that was bundled.
    """
    resolved_env = env_path.resolve()
    pkgs = get_env_metadata(resolved_env)
    
    # Read registered python version
    # (Fallback to current sys.version if not found in db)
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    
    # We construct metadata details
    metadata = {
        "python_version": python_version,
        "platform": sys.platform,
        "packages": []
    }
    
    wheel_paths = []
    for name, ver, wh_hash in pkgs:
        cas_path = get_file_cas_path(wh_hash)
        if cas_path.exists():
            wheel_paths.append((wh_hash, str(cas_path)))
            metadata["packages"].append({
                "name": name,
                "version": ver,
                "hash": wh_hash,
                "filename": cas_path.name
            })
            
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
