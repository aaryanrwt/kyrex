import sys
import os
import re
from pathlib import Path
import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.status import Status
from rich import box

from .core import (
    DB_PATH,
    CAS_DIR,
    create_environment_bundle,
    restore_environment_bundle,
    get_env_metadata,
    get_all_cached_files,
    verify_file_in_cas,
    remove_cached_file,
    get_file_cas_path,
    inspect_environment_bundle,
    verify_environment_bundle,
)
from . import __version__
from .resolver import install_packages, create_venv, get_venv_python, sync_env_packages

console = Console()

def header():
    console.print(Panel.fit(
        f"[bold purple]K Y R E X[/bold purple] [bold white]v{__version__}[/bold white]\n"
        "[dim]The operating system for Python dependencies and environments.[/dim]",
        box=box.DOUBLE,
        border_style="purple",
        padding=(0, 4)
    ))

def get_default_venv():
    venv_env = os.environ.get("VIRTUAL_ENV")
    if venv_env:
        return venv_env
    if sys.prefix != sys.base_prefix:
        return sys.prefix
    return ".venv"

@click.group()
@click.version_option("1.0.0", "--version", "-v", message="%(version)s")
def app():
    """Kyrex: Dependency Infrastructure Layer for Python."""
    pass

@app.command()
@click.argument("packages", nargs=-1, required=True)
@click.option("--offline", is_flag=True, help="Perform installation entirely offline using cached CAS wheels.")
@click.option("--path", "-p", default=get_default_venv, help="Target virtual environment directory.")
def install(packages, offline, path):
    """Install packages into a virtual environment."""
    header()
    env_path = Path(path)
    
    with Status(f"[bold blue]Preparing environment at {env_path}...[/bold blue]", console=console, spinner="dots") as status:
        if not env_path.exists():
            status.update("[bold blue]Creating virtual environment...[/bold blue]")
            create_venv(env_path)
            console.print(f"[bold green]v[/bold green] Created virtual environment at [cyan]{env_path}[/cyan]")
        else:
            status.update("[bold blue]Registering existing environment...[/bold blue]")
            py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
            from .core import register_env
            register_env(env_path, py_ver)

    action_word = "resolving & downloading" if not offline else "indexing from cache"
    console.print(f"[bold yellow]->[/bold yellow] Installing [bold]{', '.join(packages)}[/bold] ({action_word})...")
    
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(bar_width=30, pulse_style="purple"),
            console=console
        ) as progress:
            task = progress.add_task("[purple]Running package setup...", total=None)
            installed = install_packages(env_path, list(packages), offline=offline)
            progress.update(task, completed=True)
            
        console.print(f"\n[bold green]v Success![/bold green] Installed {len(installed)} packages into [cyan]{env_path}[/cyan]")
        
        table = Table(title="Installed Package Manifest", box=box.SIMPLE, header_style="bold magenta")
        table.add_column("Package Name", style="cyan")
        table.add_column("Version", style="green")
        table.add_column("CAS Hash (SHA-256)", style="dim")
        
        pkgs = get_env_metadata(env_path)
        for name, ver, wh_hash in pkgs:
            table.add_row(name, ver, wh_hash[:12] + "...")
        console.print(table)
        
    except Exception as e:
        console.print(f"\n[bold red]x Error during installation:[/bold red] {e}", err=True)
        sys.exit(1)

@app.command()
@click.argument("packages", nargs=-1, required=True)
@click.option("--offline", is_flag=True, help="Perform installation entirely offline using cached CAS wheels.")
@click.option("--path", "-p", default=get_default_venv, help="Target virtual environment directory.")
def add(packages, offline, path):
    """Add packages to the current virtual environment (alias of install)."""
    install(packages, offline, path)

@app.command()
@click.option("--output", "-o", default="project.kyx", help="Output bundle filename.")
@click.option("--path", "-p", default=get_default_venv, help="Target virtual environment directory to bundle.")
@click.option("--base", help="Optional base bundle path for differential bundling.")
def bundle(output, path, base):
    """Teleport: Bundle current virtual environment into a portable .kyx archive."""
    header()
    env_path = Path(path)
    out_path = Path(output)
    base_path = Path(base) if base else None
    
    if not env_path.exists():
        console.print(f"[bold red]x Error:[/bold red] Virtual environment [cyan]{env_path}[/cyan] does not exist.", err=True)
        sys.exit(1)
        
    if base_path and not base_path.exists():
        console.print(f"[bold red]x Error:[/bold red] Base bundle path [cyan]{base_path}[/cyan] does not exist.", err=True)
        sys.exit(1)
        
    console.print(f"[bold yellow]->[/bold yellow] Gathering metadata and caching local environment [cyan]{env_path}[/cyan]...")
    
    sync_env_packages(env_path)
    
    try:
        with Status(f"[bold purple]Creating compressed bundle '{out_path}'...[/bold purple]", console=console, spinner="aesthetic"):
            metadata = create_environment_bundle(env_path, out_path, base_path)
            
        total_packages = len(metadata['packages'])
        base_set = set(metadata.get('base_bundle_packages', []))
        packed_packages = len([p for p in metadata['packages'] if p['hash'] not in base_set])
        
        console.print(f"[bold green]v Teleport ready![/bold green] Packed [cyan]{out_path}[/cyan]")
        if base_path:
            console.print(f"  - Differential Bundle: Packed [green]{packed_packages}[/green] of [green]{total_packages}[/green] packages (omitted [cyan]{total_packages - packed_packages}[/cyan] base packages).")
        else:
            console.print(f"  - Full Bundle: Packed [green]{total_packages}[/green] packages.")
        
        if total_packages == 0:
            console.print("  - [bold yellow]Note:[/bold yellow] Packed 0 packages.")
            console.print("    [dim]Kyrex bundles dependencies that are cached in the Content-Addressable Storage (CAS).[/dim]")
            console.print("    [dim]If you installed packages via pip instead of Kyrex, use [cyan]kyrex install <pkg>[/cyan] to cache them.[/dim]")
            
        console.print(f"  - Target python version: [green]{metadata['python_version']}[/green]")
        console.print(f"  - Bundle size: [green]{out_path.stat().st_size / (1024*1024):.2f} MB[/green]")
        
    except Exception as e:
        console.print(f"\n[bold red]x Error during bundling:[/bold red] {e}", err=True)
        sys.exit(1)

@app.command()
@click.argument("bundle_file", type=click.Path(exists=True))
@click.option("--path", "-p", default=get_default_venv, help="Target path to recreate the virtual environment.")
def restore(bundle_file, path):
    """Teleport: Restore a virtual environment from a .kyx bundle or .lock file."""
    header()
    bundle_path = Path(bundle_file)
    env_path = Path(path)
    
    if bundle_path.suffix == ".lock" or bundle_path.name.endswith(".lock"):
        console.print(f"[bold yellow]->[/bold yellow] Restoring environment from lockfile [cyan]{bundle_path}[/cyan]...")
        try:
            with Status("[bold blue]Resolving and downloading lockfile dependencies...[/bold blue]", console=console, spinner="dots"):
                from .core import restore_from_lockfile
                restore_from_lockfile(bundle_path, env_path)
            console.print("[bold green]v[/bold green] Virtual environment restored from lockfile successfully.")
            return
        except Exception as e:
            console.print(f"\n[bold red]x Error during lockfile restore:[/bold red] {e}", err=True)
            sys.exit(1)
            
    console.print(f"[bold yellow]->[/bold yellow] Restoring environment from bundle [cyan]{bundle_path}[/cyan]...")
    
    try:
        with Status("[bold blue]Unpacking wheels and parsing metadata...[/bold blue]", console=console, spinner="dots"):
            metadata = restore_environment_bundle(bundle_path)
            
        console.print(f"[bold green]v[/bold green] Unpacked [cyan]{len(metadata['packages'])}[/cyan] package wheels into local CAS.")
        
        # Cross-platform compatibility check
        bundle_platform = metadata.get("platform")
        if bundle_platform and bundle_platform != sys.platform:
            console.print(
                f"[bold yellow]! Warning:[/bold yellow] Bundle platform ([cyan]{bundle_platform}[/cyan]) "
                f"differs from host platform ([cyan]{sys.platform}[/cyan]). "
                f"Binary wheels may fail to install."
            )
        
        with Status(f"[bold blue]Creating virtual environment using Python {metadata['python_version']}...[/bold blue]", console=console, spinner="dots"):
            create_venv(env_path)
            
        pkg_names = [p["name"] for p in metadata["packages"]]
        if pkg_names:
            console.print("[bold yellow]->[/bold yellow] Rebuilding environment packages offline...")
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(bar_width=30, pulse_style="purple"),
                console=console
            ) as progress:
                task = progress.add_task("[purple]Linking cached packages...", total=None)
                install_packages(env_path, pkg_names, offline=True)
                progress.update(task, completed=True)
                
        console.print(f"\n[bold green]v Reconstitution Complete![/bold green] Environment recreated at [cyan]{env_path}[/cyan].")
        
    except Exception as e:
        console.print(f"\n[bold red]x Error during restore:[/bold red] {e}", err=True)
        sys.exit(1)

@app.command()
@click.option("--path", "-p", default=get_default_venv, help="Virtual environment directory to diagnose.")
@click.option("--fix", is_flag=True, help="Automatically repair database, integrity, and cache issues.")
@click.option("--report", is_flag=True, help="Export a diagnostic ZIP report to bugreport.zip for troubleshooting.")
def doctor(path, fix, report):
    """Diagnose and repair local caches and virtual environments."""
    header()
    env_path = Path(path)
    
    if report:
        report_path = Path("bugreport.zip")
        console.print("[bold yellow]->[/bold yellow] Compiling system details and database logs...")
        try:
            with Status(f"[bold green]Writing diagnostic support bundle to {report_path.name}...[/bold green]"):
                from .core import generate_diagnostic_report
                generate_diagnostic_report(env_path, report_path)
            console.print(f"[bold green]v[/bold green] Diagnostics successfully exported to [cyan]{report_path}[/cyan].")
            console.print("[dim]You can now attach this ZIP bundle directly to your GitHub Issue.[/dim]")
            return
        except Exception as e:
            console.print(f"[bold red]x Error generating diagnostic report:[/bold red] {e}", err=True)
            sys.exit(1)
            
    console.print("[bold yellow]Running Kyrex Diagnostics...[/bold yellow]\n")
    
    cas_files = get_all_cached_files()
    total_size = sum(size for _, _, size in cas_files)
    
    console.print("[bold white]1. Content-Addressable Storage Cache[/bold white]")
    console.print(f"  - SQLite index location: [cyan]{DB_PATH}[/cyan]")
    console.print(f"  - CAS directory location: [cyan]{CAS_DIR}[/cyan]")
    console.print(f"  - Total files in index: [green]{len(cas_files)}[/green]")
    console.print(f"  - Total cache size: [green]{total_size / (1024*1024):.2f} MB[/green]")
    
    corrupted = []
    missing = []
    for hash_str, filename, _ in cas_files:
        cas_path = get_file_cas_path(hash_str)
        if not cas_path.exists():
            missing.append((hash_str, filename))
        elif not verify_file_in_cas(hash_str):
            corrupted.append((hash_str, filename))
            
    # Find orphans in CAS directory
    all_indexed_hashes = {h for h, _, _ in cas_files}
    orphans = []
    if CAS_DIR.exists():
        for entry in CAS_DIR.glob("**/*.whl"):
            if entry.is_file():
                hash_val = entry.stem
                if hash_val not in all_indexed_hashes:
                    orphans.append((hash_val, entry))
                    
    if missing:
        console.print(f"  - [bold red]! Warning:[/bold red] {len(missing)} indexed files are missing on disk.")
        if fix:
            for hash_str, name in missing:
                remove_cached_file(hash_str)
                console.print(f"    - [green]Fixed[/green]: Removed database index for missing file: {name}")
                
    if corrupted:
        console.print(f"  - [bold red]! Warning:[/bold red] {len(corrupted)} indexed files failed integrity verification (corrupted).")
        if fix:
            for hash_str, name in corrupted:
                remove_cached_file(hash_str)
                console.print(f"    - [green]Fixed[/green]: Removed corrupted wheel from index: {name}")
        else:
            for hash_str, name in corrupted:
                console.print(f"    - Corrupted: {name} ({hash_str[:12]}...)")
                
    if orphans:
        console.print(f"  - [bold red]! Warning:[/bold red] Found {len(orphans)} orphaned wheel files in CAS that are not indexed in SQLite.")
        if fix:
            for hash_val, path_obj in orphans:
                try:
                    size = path_obj.stat().st_size
                    import kyrex_rust
                    kyrex_rust.add_cas_file(str(DB_PATH), hash_val, path_obj.name, size)
                    console.print(f"    - [green]Fixed[/green]: Indexed orphan wheel: {path_obj.name}")
                except Exception as e:
                    console.print(f"    - Failed to index orphan {path_obj.name}: {e}")
                    
    if not missing and not corrupted and not orphans:
        console.print("  - Integrity verification: [bold green]PASS[/bold green]")
    elif not fix:
        console.print("  - [bold yellow]Run [italic]kyrex doctor --fix[/italic] to automatically repair detected issues.[/bold yellow]")
        
    console.print("\n[bold white]2. Virtual Environment[/bold white]")
    if not env_path.exists():
        console.print(f"  - Environment at [cyan]{env_path}[/cyan]: [bold yellow]NOT CREATED[/bold yellow]")
    else:
        console.print(f"  - Path: [cyan]{env_path}[/cyan]")
        py_exe = get_venv_python(env_path)
        console.print(f"  - Executable: [cyan]{py_exe}[/cyan]")
        
        sync_env_packages(env_path)
        pkgs = get_env_metadata(env_path)
        console.print(f"  - Registered package count: [green]{len(pkgs)}[/green]")
        
        drift = []
        for name, ver, wh_hash in pkgs:
            cas_path = get_file_cas_path(wh_hash)
            if not cas_path.exists():
                drift.append((name, ver))
                
        if drift:
            console.print(f"  - [bold red]! Environment Drift:[/bold red] {len(drift)} packages are missing cache files.")
            for name, ver in drift:
                console.print(f"    - Missing cached wheel for {name}=={ver}")
        else:
            console.print("  - Environment health: [bold green]EXCELLENT[/bold green]")
            
    console.print()
    status_msg = "[bold green]System Status: HEALTHY[/bold green]\nKyrex is configured correctly."
    if missing or corrupted or orphans:
        if fix:
            status_msg = "[bold green]System Status: REPAIRED[/bold green]\nAll detected cache and database index issues have been resolved."
        else:
            status_msg = "[bold yellow]System Status: WARNING[/bold yellow]\nIssues detected in CAS or SQLite index. Run [italic]kyrex doctor --fix[/italic] to resolve."
            
    console.print(Panel(
        status_msg,
        border_style="green" if (not missing and not corrupted and not orphans) or fix else "yellow",
        padding=(0, 2)
    ))

@app.command()
@click.option("--port", "-p", default=8990, help="Local port to bind the P2P server to.")
def share(port):
    """Local Network: Share package cache with your team over LAN."""
    header()
    from .p2p import KyrexP2PServer
    server = KyrexP2PServer(port=port)
    try:
        actual_port = server.start()
        console.print(Panel(
            f"[bold green]* Peer-to-Peer cache sharing is active![/bold green]\n\n"
            f"  - IP Address: [cyan]{server._get_local_ip()}[/cyan]\n"
            f"  - Port: [cyan]{actual_port}[/cyan]\n"
            f"  - CAS Location: [dim]{CAS_DIR}[/dim]\n"
            f"  - Cached Packages: [green]{len(get_all_cached_files())}[/green]\n\n"
            f"[bold yellow]Ready for local connections. Press Ctrl+C to stop sharing.[/bold yellow]",
            border_style="purple",
            padding=(1, 2)
        ))
        import time
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        console.print("\n[bold yellow]Stopping peer sharing server...[/bold yellow]")
    finally:
        server.stop()
        console.print("[bold green]v Server stopped.[/bold green]")

def bootstrap_logic(project_path: Path):
    """Underlying project bootstrapping logic."""
    reqs_file = project_path / "requirements.txt"
    pyproject_file = project_path / "pyproject.toml"
    
    packages = []
    if reqs_file.exists():
        console.print("[bold yellow]->[/bold yellow] Detected [cyan]requirements.txt[/cyan]")
        with open(reqs_file, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    packages.append(line)
    elif pyproject_file.exists():
        console.print("[bold yellow]->[/bold yellow] Detected [cyan]pyproject.toml[/cyan]")
        try:
            import tomllib
        except ImportError:
            try:
                import tomli as tomllib
            except ImportError:
                tomllib = None
                
        if tomllib:
            try:
                with open(pyproject_file, "rb") as f:
                    data = tomllib.load(f)
                    project_data = data.get("project", {})
                    deps = project_data.get("dependencies", [])
                    packages.extend(deps)
            except Exception as e:
                console.print(f"[bold red]! Warning: Could not parse pyproject.toml:[/bold red] {e}")
        else:
            content = pyproject_file.read_text()
            match = re.search(r"dependencies\s*=\s*\[(.*?)\]", content, re.DOTALL)
            if match:
                deps_str = match.group(1)
                for d in re.findall(r"['\"]([^'\"]+)['\"]", deps_str):
                    packages.append(d)
                    
    env_path = project_path / ".venv"
    
    if not packages:
        console.print("[bold yellow]! No dependencies detected. Setting up empty virtual environment...[/bold yellow]")
        create_venv(env_path)
        console.print(f"[bold green]v Environment created at {env_path}. Ready![/bold green]")
        return
        
    console.print(f"[bold yellow]->[/bold yellow] Setting up environment for packages: [bold]{', '.join(packages)}[/bold]...")
    
    try:
        if not env_path.exists():
            create_venv(env_path)
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(bar_width=30, pulse_style="purple"),
            console=console
        ) as progress:
            task = progress.add_task("[purple]Bootstrapping packages...", total=None)
            installed = install_packages(env_path, packages, offline=False)
            progress.update(task, completed=True)
            
        console.print(Panel(
            f"[bold green]v Bootstrap complete![/bold green]\n\n"
            f"  - Environment: [cyan]{env_path}[/cyan]\n"
            f"  - Installed [green]{len(installed)}[/green] packages.\n\n"
            f"[bold white]Run [italic].venv/bin/activate[/italic] to get started![/bold white]",
            border_style="green",
            padding=(1, 2)
        ))
    except Exception as e:
        console.print(f"[bold red]x Bootstrap failed:[/bold red] {e}", err=True)
        sys.exit(1)

@app.command()
def bootstrap():
    """Bootstrap the environment for the current project."""
    header()
    bootstrap_logic(Path("."))

@app.command()
@click.argument("repo_url")
@click.argument("dest_dir", required=False)
def clone(repo_url, dest_dir):
    """Teleport: Clone a repository and automatically bootstrap its environment."""
    header()
    import subprocess
    
    if not dest_dir:
        dest_dir = repo_url.split("/")[-1]
        if dest_dir.endswith(".git"):
            dest_dir = dest_dir[:-4]
            
    console.print(f"[bold yellow]->[/bold yellow] Cloning repository [cyan]{repo_url}[/cyan] into [cyan]{dest_dir}[/cyan]...")
    cmd = ["git", "clone", repo_url, dest_dir]
    res = subprocess.run(cmd, shell=False)
    if res.returncode != 0:
        console.print("[bold red]x Git clone failed.[/bold red]", err=True)
        sys.exit(1)
        
    console.print("[bold green]v[/bold green] Repository cloned. Bootstrapping...")
    
    # Save current working directory
    old_cwd = os.getcwd()
    try:
        os.chdir(dest_dir)
        bootstrap_logic(Path("."))
    finally:
        os.chdir(old_cwd)

@app.group()
def cache():
    """Manage Content-Addressable Storage (CAS) package cache."""
    pass

@cache.command()
def stats():
    """Display statistics for the CAS cache."""
    header()
    cas_files = get_all_cached_files()
    total_size = sum(size for _, _, size in cas_files)
    console.print(f"Total Cached Files: [green]{len(cas_files)}[/green]")
    console.print(f"Total Cache Size: [green]{total_size / (1024*1024):.2f} MB[/green]")
    console.print(f"Database Location: [cyan]{DB_PATH}[/cyan]")
    console.print(f"CAS Directory: [cyan]{CAS_DIR}[/cyan]")

@cache.command()
@click.option("--all", "clean_all", is_flag=True, help="Wipe the entire global cache.")
def clean(clean_all):
    """Clean up cached packages and temporary files."""
    header()
    if clean_all:
        with Status("[bold red]Wiping entire global cache...[/bold red]"):
            import shutil
            if CAS_DIR.exists():
                shutil.rmtree(CAS_DIR)
            if DB_PATH.exists():
                DB_PATH.unlink()
            from .core import init_db
            init_db()
        console.print("[bold green]v Cache successfully wiped and re-initialized.[/bold green]")
    else:
        cas_files = get_all_cached_files()
        removed_count = 0
        for hash_str, filename, _ in cas_files:
            cas_path = get_file_cas_path(hash_str)
            if not cas_path.exists() or not verify_file_in_cas(hash_str):
                remove_cached_file(hash_str)
                removed_count += 1
        console.print(f"[bold green]v Cleaned {removed_count} missing or corrupted index entries.[/bold green]")

@cache.command(name="verify")
def cache_verify():
    """Verify the cryptographic integrity of all cached packages."""
    header()
    cas_files = get_all_cached_files()
    corrupted_count = 0
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=30, pulse_style="purple"),
        console=console
    ) as progress:
        task = progress.add_task("[purple]Verifying cache files...", total=len(cas_files))
        for hash_str, filename, _ in cas_files:
            progress.update(task, description=f"Checking {filename}...")
            if not verify_file_in_cas(hash_str):
                console.print(f"[bold red]x Integrity failure:[/bold red] {filename} ({hash_str[:12]}...)")
                remove_cached_file(hash_str)
                corrupted_count += 1
            progress.advance(task)
    if corrupted_count == 0:
        console.print("[bold green]v All cached files verified successfully. Integrity PASS![/bold green]")
    else:
        console.print(f"[bold yellow]! Finished. Removed {corrupted_count} corrupted cached wheels.[/bold yellow]")

@app.command()
@click.argument("bundle_file", type=click.Path(exists=True))
def inspect(bundle_file):
    """Inspect a .kyx bundle without extracting it."""
    header()
    bundle_path = Path(bundle_file)
    try:
        metadata = inspect_environment_bundle(bundle_path)
        console.print(f"[bold green]Bundle Details for {bundle_path.name}:[/bold green]\n")
        console.print(f"  - Target Python Version: [green]{metadata.get('python_version')}[/green]")
        console.print(f"  - Bundle Creator Platform: [green]{metadata.get('platform')}[/green]")
        console.print(f"  - File Size: [green]{bundle_path.stat().st_size / (1024*1024):.2f} MB[/green]")
        
        table = Table(title="Bundled Packages", box=box.SIMPLE, header_style="bold magenta")
        table.add_column("Package Name", style="cyan")
        table.add_column("Version", style="green")
        table.add_column("Wheel Filename", style="dim")
        for pkg in metadata.get("packages", []):
            table.add_row(pkg["name"], pkg["version"], pkg["filename"])
        console.print(table)
    except Exception as e:
        console.print(f"[bold red]x Error inspecting bundle:[/bold red] {e}", err=True)
        sys.exit(1)

@app.command(name="verify")
@click.argument("bundle_file", type=click.Path(exists=True))
def verify_bundle(bundle_file):
    """Verify the cryptographic integrity of a .kyx bundle."""
    header()
    bundle_path = Path(bundle_file)
    try:
        is_valid = verify_environment_bundle(bundle_path)
        if is_valid:
            console.print(f"[bold green]v Integrity check PASSED for {bundle_path.name}.[/bold green]")
        else:
            console.print(f"[bold red]x Integrity check FAILED for {bundle_path.name}. Bundle is corrupted or tampered.[/bold red]", err=True)
            sys.exit(1)
    except Exception as e:
        console.print(f"[bold red]x Error during verification:[/bold red] {e}", err=True)
        sys.exit(1)

@app.command()
def benchmark():
    """Run local installation and cache resolution benchmarks."""
    header()
    console.print("[bold yellow]Running local installation comparison benchmark...[/bold yellow]\n")
    import time
    import tempfile
    
    cas_files = get_all_cached_files()
    if not cas_files:
        console.print("[bold yellow]No packages in local CAS cache. Install a few packages first (e.g. `kyrex install requests`) to benchmark cache speeds.[/bold yellow]")
        return
        
    hash_str, filename, _ = cas_files[0]
    cas_path = get_file_cas_path(hash_str)
    
    console.print(f"Benchmarking CAS cache copy/link latency using [cyan]{filename}[/cyan]:")
    
    start_time = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmpdir:
        dest = Path(tmpdir) / filename
        import shutil
        shutil.copy(cas_path, dest)
    copy_duration = (time.perf_counter() - start_time) * 1000
    
    start_time = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmpdir:
        dest = Path(tmpdir) / filename
        try:
            os.link(cas_path, dest)
            link_duration = (time.perf_counter() - start_time) * 1000
            console.print(f"  - Standard OS File Copy: [yellow]{copy_duration:.2f} ms[/yellow]")
            console.print(f"  - Kyrex Hard-Link cached restore: [green]{link_duration:.2f} ms[/green] ([bold green]~{copy_duration/link_duration:.1f}x faster[/bold green])")
        except Exception:
            console.print(f"  - Standard OS File Copy: [yellow]{copy_duration:.2f} ms[/yellow]")
            console.print("  - Hard-linking not supported on this volume, fallback to copy.")

@app.command()
@click.option("--path", "-p", default=get_default_venv, help="Virtual environment path to lock.")
@click.option("--output", "-o", default="kyrex.lock", help="Output lockfile path.")
def lock(path, output):
    """Generate a reproducible .kyx.lock file for an environment."""
    header()
    env_path = Path(path)
    output_path = Path(output)
    
    if not env_path.exists():
        console.print(f"[bold red]x Error: Virtual environment at '{env_path}' does not exist.[/bold red]")
        sys.exit(1)
        
    try:
        with Status(f"[bold green]Generating lockfile at {output_path.name}...[/bold green]"):
            from .core import generate_lockfile
            generate_lockfile(env_path, output_path)
        console.print(f"[bold green]v[/bold green] Reproducible lockfile successfully written to [cyan]{output_path}[/cyan].")
    except Exception as e:
        console.print(f"[bold red]x Error generating lockfile:[/bold red] {e}", err=True)
        sys.exit(1)

if __name__ == "__main__":
    app()
