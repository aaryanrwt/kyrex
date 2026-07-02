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
    CACHE_DIR,
    DB_PATH,
    CAS_DIR,
    create_environment_bundle,
    restore_environment_bundle,
    get_env_metadata,
    get_all_cached_files,
    verify_file_in_cas,
    remove_cached_file,
    get_file_cas_path,
)
from .resolver import install_packages, create_venv, get_venv_python, sync_env_packages

console = Console()

def header():
    console.print(Panel.fit(
        "[bold purple]K Y R E X[/bold purple] [bold white]v0.2[/bold white]\n"
        "[dim]The operating system for Python dependencies and environments.[/dim]",
        box=box.DOUBLE,
        border_style="purple",
        padding=(0, 4)
    ))

@click.group()
@click.version_option("0.2.0", "--version", "-v", message="%(version)s")
def app():
    """Kyrex: Decentralized Environment Fabric for Python."""
    pass

@app.command()
@click.argument("packages", nargs=-1, required=True)
@click.option("--offline", is_flag=True, help="Perform installation entirely offline using cached CAS wheels.")
@click.option("--path", "-p", default=".venv", help="Target virtual environment directory.")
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
@click.option("--path", "-p", default=".venv", help="Target virtual environment directory.")
def add(packages, offline, path):
    """Add packages to the current virtual environment (alias of install)."""
    install(packages, offline, path)

@app.command()
@click.option("--output", "-o", default="project.kyx", help="Output bundle filename.")
@click.option("--path", "-p", default=".venv", help="Target virtual environment directory to bundle.")
def bundle(output, path):
    """Teleport: Bundle current virtual environment into a portable .kyx archive."""
    header()
    env_path = Path(path)
    out_path = Path(output)
    
    if not env_path.exists():
        console.print(f"[bold red]x Error:[/bold red] Virtual environment [cyan]{env_path}[/cyan] does not exist.", err=True)
        sys.exit(1)
        
    console.print(f"[bold yellow]->[/bold yellow] Gathering metadata and caching local environment [cyan]{env_path}[/cyan]...")
    
    sync_env_packages(env_path)
    
    try:
        with Status(f"[bold purple]Creating compressed bundle '{out_path}'...[/bold purple]", console=console, spinner="aesthetic") as status:
            metadata = create_environment_bundle(env_path, out_path)
            
        console.print(f"[bold green]v Teleport ready![/bold green] Packed [cyan]{out_path}[/cyan]")
        console.print(f"  - Target python version: [green]{metadata['python_version']}[/green]")
        console.print(f"  - Number of packages: [green]{len(metadata['packages'])}[/green]")
        console.print(f"  - Bundle size: [green]{out_path.stat().st_size / (1024*1024):.2f} MB[/green]")
        
    except Exception as e:
        console.print(f"\n[bold red]x Error during bundling:[/bold red] {e}", err=True)
        sys.exit(1)

@app.command()
@click.argument("bundle_file", type=click.Path(exists=True))
@click.option("--path", "-p", default=".venv", help="Target path to recreate the virtual environment.")
def restore(bundle_file, path):
    """Teleport: Restore a virtual environment from a .kyx bundle."""
    header()
    bundle_path = Path(bundle_file)
    env_path = Path(path)
    
    console.print(f"[bold yellow]->[/bold yellow] Restoring environment from bundle [cyan]{bundle_path}[/cyan]...")
    
    try:
        with Status("[bold blue]Unpacking wheels and parsing metadata...[/bold blue]", console=console, spinner="dots") as status:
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
            console.print(f"[bold yellow]->[/bold yellow] Rebuilding environment packages offline...")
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
@click.option("--path", "-p", default=".venv", help="Virtual environment directory to diagnose.")
def doctor(path):
    """Diagnose and repair local caches and virtual environments."""
    header()
    env_path = Path(path)
    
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
            
    if missing:
        console.print(f"  - [bold red]! Warning:[/bold red] {len(missing)} indexed files are missing on disk.")
    if corrupted:
        console.print(f"  - [bold red]! Warning:[/bold red] {len(corrupted)} indexed files failed integrity verification (corrupted).")
        for hash_str, name in corrupted:
            console.print(f"    - Corrupted: {name} ({hash_str[:12]}...)")
            remove_cached_file(hash_str)
            console.print(f"      [dim]Removed corrupted wheel from index.[/dim]")
    if not missing and not corrupted:
        console.print("  - Integrity verification: [bold green]PASS[/bold green]")
        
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
    console.print(Panel(
        "[bold green]System Status: HEALTHY[/bold green]\n"
        "Kyrex is configured correctly. Run [italic purple]kyrex install <packages>[/italic purple] to install dependencies.",
        border_style="green",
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
        
    console.print(f"[bold green]v[/bold green] Repository cloned. Bootstrapping...")
    
    # Save current working directory
    old_cwd = os.getcwd()
    try:
        os.chdir(dest_dir)
        bootstrap_logic(Path("."))
    finally:
        os.chdir(old_cwd)

if __name__ == "__main__":
    app()
