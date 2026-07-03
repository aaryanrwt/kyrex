import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from packaging.utils import canonicalize_name
from rich.console import Console

from .core import (
    add_file_to_cas,
    get_file_cas_path,
    get_all_cached_files,
    register_env,
    link_package_to_env,
    clear_env
)
from .hardware import get_system_specs, get_cuda_wheel_url
from .p2p import discover_lan_peers, download_wheel_from_peer

console = Console()

def find_uv() -> list[str]:
    """Finds the uv executable or returns a list command to run it."""
    uv_path = shutil.which("uv")
    if uv_path:
        return [uv_path]
    
    import importlib.util
    if importlib.util.find_spec("uv") is not None:
        return [sys.executable, "-m", "uv"]
        
    return ["uv"]

def get_venv_python(env_path: Path) -> Path:
    """Returns the path to the python executable in a virtual environment."""
    if sys.platform == "win32":
        return env_path / "Scripts" / "python.exe"
    else:
        return env_path / "bin" / "python"

def create_venv(env_path: Path):
    """Creates a virtual environment at the target path using uv."""
    cmd = find_uv() + ["venv", str(env_path)]
    subprocess.run(cmd, shell=False, check=True, capture_output=True)
    
    # Register env in SQLite
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    register_env(env_path, py_ver)

def get_installed_packages(env_path: Path) -> list[tuple[str, str]]:
    """List packages in virtualenv using uv pip list."""
    python_exe = get_venv_python(env_path)
    cmd = find_uv() + ["pip", "list", "--format", "json", "--python", str(python_exe)]
    res = subprocess.run(cmd, shell=False, capture_output=True, text=True)
    if res.returncode != 0:
        return []
    try:
        pkgs = json.loads(res.stdout)
        return [(p["name"], p["version"]) for p in pkgs]
    except Exception:
        return []

def match_pkg_to_cas_hash(name: str, version: str) -> str:
    """Finds a matching wheel hash in our CAS database for a given name and version."""
    norm_name = canonicalize_name(name)
    for hash_str, filename, _ in get_all_cached_files():
        if "-" in filename:
            parts = filename.split("-")
            wheel_name = canonicalize_name(parts[0])
            wheel_ver = parts[1]
            if wheel_name == norm_name and wheel_ver == version:
                return hash_str
    return ""

def sync_env_packages(env_path: Path):
    """Scans the virtualenv and updates our DB mapping of installed packages to CAS hashes."""
    clear_env(env_path)
    installed = get_installed_packages(env_path)
    for name, version in installed:
        hash_str = match_pkg_to_cas_hash(name, version)
        if hash_str:
            link_package_to_env(env_path, name, version, hash_str)

def parse_compiled_requirements(reqs_txt_content: str) -> list[tuple[str, str]]:
    """Parses compiled requirements content and returns (name, version) list."""
    pkgs = []
    for line in reqs_txt_content.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        line = line.split("\\")[0].strip()
        line = line.split(";")[0].strip()
        match = re.match(r"^([a-zA-Z0-9_\-]+)==([a-zA-Z0-9\.\+\-]+)", line)
        if match:
            pkgs.append((match.group(1), match.group(2)))
    return pkgs

def fetch_peer_manifests(peers: list[tuple[str, int]]) -> dict[tuple[str, int], list[dict]]:
    """Fetches wheel catalogs from LAN peers."""
    manifests = {}
    for ip, port in peers:
        url = f"http://{ip}:{port}/manifest"
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=0.4) as resp:
                manifests[(ip, port)] = json.loads(resp.read().decode("utf-8"))
        except Exception:
            pass
    return manifests

def find_wheel_in_peer_manifests(
    name: str, 
    version: str, 
    peer_manifests: dict[tuple[str, int], list[dict]]
) -> tuple[str, int, str, str] | None:
    """Searches peer manifests for a package. Returns (ip, port, hash, filename) if found."""
    norm_name = canonicalize_name(name)
    for (ip, port), wheels in peer_manifests.items():
        for wh in wheels:
            filename = wh["filename"]
            if "-" in filename:
                parts = filename.split("-")
                w_name = canonicalize_name(parts[0])
                w_ver = parts[1]
                if w_name == norm_name and w_ver == version:
                    return ip, port, wh["hash"], filename
    return None

def install_packages(env_path: Path, packages: list[str], offline: bool = False) -> list[str]:
    """
    Installs packages using a unified resolution pipeline:
    1. System CUDA specs mapping (Zero-Setup)
    2. uv pip compile dependency resolution
    3. CAS check, LAN P2P download, or PyPI fetch
    4. Offline installation from CAS linking
    """
    python_exe = get_venv_python(env_path)
    
    if not env_path.exists():
        create_venv(env_path)

    # 1. Zero Setup: Detect CUDA and map Torch wheels
    specs = get_system_specs()
    cuda_ver = specs.get("cuda_version")
    cuda_url = None
    for pkg in packages:
        if pkg.lower().startswith("torch"):
            cuda_url = get_cuda_wheel_url(pkg, cuda_ver)
            if cuda_url:
                console.print(f"[bold purple]⚡ CUDA {cuda_ver} detected.[/bold purple] Using optimized wheel index: [link={cuda_url}]{cuda_url}[/link]")
                break

    # 2. Dependency Resolution (uv pip compile)
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        reqs_in = temp_path / "requirements.in"
        reqs_in.write_text("\n".join(packages))
        reqs_txt = temp_path / "requirements.txt"

        compile_cmd = find_uv() + ["pip", "compile", str(reqs_in), "-o", str(reqs_txt)]
        if cuda_url:
            compile_cmd.extend(["--find-links", cuda_url])

        if offline:
            temp_links = temp_path / "links"
            temp_links.mkdir()
            cached_files = get_all_cached_files()
            for hash_str, filename, _ in cached_files:
                cas_file = get_file_cas_path(hash_str)
                if cas_file.exists():
                    try:
                        os.link(str(cas_file), str(temp_links / filename))
                    except OSError:
                        shutil.copy2(str(cas_file), str(temp_links / filename))
            compile_cmd.extend(["--no-index", "--find-links", str(temp_links)])

        res = subprocess.run(compile_cmd, shell=False, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Package resolution failed:\n{res.stderr}")

        compiled_pkgs = parse_compiled_requirements(reqs_txt.read_text())

        # 3. Resolve each package wheel
        peers = []
        peer_manifests = {}
        if not offline:
            peers = discover_lan_peers(timeout_ms=500)
            if peers:
                peer_manifests = fetch_peer_manifests(peers)

        wheels_to_install = []
        missing_pkgs = []
        for name, version in compiled_pkgs:
            # Try Local CAS Cache
            local_hash = match_pkg_to_cas_hash(name, version)
            if local_hash and get_file_cas_path(local_hash).exists():
                wheels_to_install.append((name, version, local_hash))
                continue
            missing_pkgs.append((name, version))

        def fetch_package(n, v):
            # Try LAN P2P Peers
            peer_match = find_wheel_in_peer_manifests(n, v, peer_manifests)
            if peer_match:
                ip, port, peer_hash, peer_filename = peer_match
                console.print(f"[bold green]* LAN Peer hit![/bold green] Found [cyan]{n}=={v}[/cyan] on peer [cyan]{ip}:{port}[/cyan]. Downloading over LAN...")
                dest_path = download_wheel_from_peer(ip, port, peer_hash, peer_filename)
                if dest_path and dest_path.exists():
                    return n, v, peer_hash

            if offline:
                raise RuntimeError(f"Package {n}=={v} not found in local cache (offline mode).")

            # Fallback to PyPI Download
            console.print(f"[dim]Downloading {n}=={v} from PyPI...[/dim]")
            pkg_dl_dir = temp_path / f"dl_{n}"
            pkg_dl_dir.mkdir()
            dl_cmd = find_uv() + ["pip", "download", f"{n}=={v}", "--dest", str(pkg_dl_dir)]
            if cuda_url:
                dl_cmd.extend(["--find-links", cuda_url])
            
            dl_res = subprocess.run(dl_cmd, shell=False, capture_output=True, text=True)
            if dl_res.returncode != 0:
                raise RuntimeError(f"Downloading {n}=={v} failed:\n{dl_res.stderr}")
                
            downloaded = list(pkg_dl_dir.glob("*.whl"))
            if not downloaded:
                raise RuntimeError(f"No wheels downloaded for {n}=={v}")
            
            # Register in CAS
            reg_hash = None
            for whl in downloaded:
                h, _, _ = add_file_to_cas(whl)
                if canonicalize_name(n) in canonicalize_name(whl.name):
                    reg_hash = h
            return n, v, reg_hash

        if missing_pkgs:
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
                futures = [executor.submit(fetch_package, name, ver) for name, ver in missing_pkgs]
                for future in concurrent.futures.as_completed(futures):
                    n_res, v_res, hash_res = future.result()
                    if hash_res:
                        wheels_to_install.append((n_res, v_res, hash_res))


        # 4. Perform offline installation from CAS linking
        install_links_dir = temp_path / "install_links"
        install_links_dir.mkdir()
        for name, version, hash_str in wheels_to_install:
            cas_file = get_file_cas_path(hash_str)
            filename = f"{name}-{version}-py3-none-any.whl"
            for h, fn, _ in get_all_cached_files():
                if h == hash_str:
                    filename = fn
                    break
            
            link_file = install_links_dir / filename
            if sys.platform == "win32":
                try:
                    os.link(str(cas_file), str(link_file))
                except OSError:
                    shutil.copy2(str(cas_file), str(link_file))
            else:
                os.symlink(str(cas_file), str(link_file))

        # Perform pip install from our local CAS link folder
        inst_args = find_uv() + ["pip", "install"]
        for name, version, _ in wheels_to_install:
            inst_args.append(f"{name}=={version}")
        inst_args.extend(["--no-index", "--find-links", str(install_links_dir), "--python", str(python_exe)])
        
        inst_res = subprocess.run(inst_args, shell=False, capture_output=True, text=True)
        if inst_res.returncode != 0:
            raise RuntimeError(f"Installation linking failed:\n{inst_res.stderr}")

    # 5. Synchronize SQLite catalog
    sync_env_packages(env_path)
    
    return [name for name, _ in get_installed_packages(env_path)]
