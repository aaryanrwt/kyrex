<p align="center">
  <img src="images/logo.png" alt="Kyrex Logo" width="130">
</p>

<h1 align="center">Kyrex</h1>
<p align="center"><strong>Kyrex is the fastest way to share, cache, restore, and reproduce Python environments.</strong></p>

<p align="center">
  <a href="https://pypi.org/project/kyrex/"><img src="https://img.shields.io/pypi/v/kyrex.svg" alt="PyPI Version"></a>
  <a href="https://pypi.org/project/kyrex/"><img src="https://img.shields.io/pypi/pyversions/kyrex.svg" alt="Python Versions"></a>
  <a href="https://github.com/aaryanrwt/kyrex"><img src="https://img.shields.io/badge/Rust-stable-orange.svg" alt="Rust Version"></a>
  <a href="https://github.com/aaryanrwt/kyrex/actions"><img src="https://github.com/aaryanrwt/kyrex/actions/workflows/ci.yml/badge.svg" alt="CI Status"></a>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License"></a>
  <a href="https://github.com/aaryanrwt/kyrex"><img src="https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20macOS-blue.svg" alt="Platforms"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/badge/uv-compatible-green.svg" alt="uv Compatible"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
</p>

---

Kyrex is a decentralized environment fabric designed to streamline dependency packaging and transfer. By caching wheels in a Content-Addressable Storage (CAS) database, sharing packages across local networks (LAN), and bundling complete environments, Kyrex enables developers to replicate configurations instantly and offline.

## Table of Contents
- [Requirements](#requirements)
- [Installation](#installation)
- [Table of Contents](#table-of-contents)
- [Requirements](#requirements-1)
- [Installation](#installation-1)
- [Quick Start](#quick-start)
- [Why Kyrex Exists](#why-kyrex-exists)
- [Who is Kyrex For?](#who-is-kyrex-for)
- [Architecture](#architecture)
- [Core Features](#core-features)
- [CLI Reference](#cli-reference)
- [Security Model](#security-model)
- [Testing](#testing)
- [Validation Status](#validation-status)
- [Compatibility Matrix](#compatibility-matrix)
- [Performance Philosophy](#performance-philosophy)
- [FAQ](#faq)
- [Known Limitations](#known-limitations)
- [Development Principles](#development-principles)
- [Release Roadmap](#release-roadmap)
- [Long-Term Vision](#long-term-vision)
- [Release Validation](#release-validation)
- [Contributing](#contributing)
- [License](#license)

---

## Requirements

Building or installing Kyrex from source requires the following system dependencies:

### Supported Operating Systems
- **Windows**: Windows 10, Windows 11, or Windows Server (x86_64).
- **Linux**: Ubuntu, Debian, Red Hat, Fedora, Arch Linux, etc. (x86_64, aarch64).
- **macOS**: Apple Silicon (M1/M2/M3) and Intel-based architectures.

### System Dependencies
- **Python**: Version 3.8 or newer.
- **Git**: Installed and registered in your system PATH.
- **Rust Toolchain**: Stable compiler (`rustc`) and package manager (`cargo`).

### Installing Rust

#### Linux & macOS
Install using the official rustup script:
```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
```

#### Windows
Install via winget package manager:
```powershell
winget install Rustlang.Rustup
```
*Alternatively, download and run the installer directly from [rustup.rs](https://rustup.rs).*

Ensure the installation was successful and available in your terminal:
```bash
rustc --version
cargo --version
```

---

## Installation

### 1. Install from PyPI
To install the pre-built distribution of Kyrex directly:
```bash
pip install kyrex
```

### 2. Install from Source
To compile and install Kyrex locally:
```bash
git clone https://github.com/aaryanrwt/kyrex.git
cd kyrex
pip install maturin
maturin build --release
pip install target/wheels/kyrex-*.whl
```

### 3. Development Installation
To set up an editable local workspace for code changes:
```bash
git clone https://github.com/aaryanrwt/kyrex.git
cd kyrex
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\Activate.ps1
pip install maturin click rich packaging tomli pytest zeroconf uv
maturin develop
```

---

## Quick Start

```bash
# Resolve, download, and cache dependencies globally
kyrex install numpy pandas torch

# Share your local cache over the LAN
kyrex share --port 8990

# Compress the active virtual environment into a portable bundle
kyrex bundle --output dev_env.kyx

# Recreate the virtual environment on another machine from the bundle
kyrex restore dev_env.kyx --path .restored_venv
```

---

## Why Kyrex Exists

### Project Philosophy
Modern Python development involves repeated downloads of identical package binaries across different local virtual environments, developer machines, and CI/CD pipelines. This redundancy wastes internet bandwidth, slows down team onboarding, and creates fragility when deploying to staging or air-gapped systems. Kyrex treats Python virtual environments not as disposable, arbitrary directory trees, but as verifiable, relocatable, and shareable software layers.

### Design Goals
- **Zero Configuration**: Commands work out of the box with default directory structures and automatic system discoveries.
- **Offline-First**: Installed dependencies are permanently cached in a global Content-Addressable Storage database and linked instantly to environments, avoiding internet lookups.
- **Security by Default**: Every cache entry is validated cryptographically against its hash, and system boundaries are protected from path traversal and injection attacks.
- **Rust Performance**: Core IO, SQLite transactions, and `.kyx` (zstd + tar) packaging are handled by high-performance Rust sub-systems.
- **Python Developer Experience**: Clean, command-line interface panels built with Rich that provide helpful diagnostics and progress status.

---

## Who is Kyrex For?

- **Data Scientists & ML Engineers**: Working with large binary dependencies (like PyTorch or CUDA wheels) who want to avoid reinstall delays and automatic hardware mapping.
- **Research Labs & Universities**: Setting up compute clusters where gigabytes of packages need to be distributed across many machines without saturated gateways.
- **CI/CD Platforms**: Replicating staging environments rapidly using local offline bundles rather than rebuilding environments from scratch.
- **Offline & Air-gapped Developers**: Working without internet connectivity (defense, banking, healthcare) who need a portable, self-contained way to package dependencies.

### Who should NOT use Kyrex?
- Users who need a lightweight pip replacement for tiny projects with minimal, pure-Python dependencies (where standard `pip` or `uv` is already sufficient).
- Single-use, disposable scripts that do not require environment persistence or portability.

---

## Architecture

```mermaid
graph TD
    PyPI[PyPI Registry] -->|Download| Resolver[uv Resolver]
    Resolver -->|Cache Write| CAS[Local CAS Cache]
    Resolver -->|Query/Fetch| LAN[LAN Peers]
    CAS -->|Hard-Link| Venv[Virtual Environment]
    LAN -->|Download/Cache| CAS
    Venv -->|Bundle| Kyx[Bundle .kyx]
    Kyx -->|Restore| Destination[Restore Anywhere]
```

---

## Core Features

| Category | Capability | Description |
| :--- | :--- | :--- |
| **Cache** | Content-Addressable Storage | Caches wheel binaries globally using SHA-256 hashes to prevent duplicate storage. |
| **Networking** | mDNS P2P Sharing | Automatically advertises and discovers local peers on the network to pull cached wheels over the LAN. |
| **Environment** | Teleportation (.kyx) | Bundles environment manifests and wheels into a compressed archive for instant offline restoration. |
| **Performance** | Hard-Link Installation | Links wheels directly from the local CAS to virtual environments, avoiding duplicate copies and file writes. |
| **Security** | Subprocess Safety | Standardizes list-based subprocess calls and verifies hashes at system boundaries to prevent directory escapes. |
| **Diagnostics** | Environment Doctor | Audits cache databases, validates file integrity, and identifies virtual environment drift. |
| **Machine Learning** | CUDA Auto-Mapping | Detects GPU details on the host and automatically overrides installation indexes to fetch compatible CUDA wheels. |

---

## CLI Reference

### `kyrex install`
Resolves and installs packages into a target virtual environment.
```bash
kyrex install [PACKAGES]... [OPTIONS]
```
- `--offline`: Disables PyPI lookups, installing only from local CAS wheels.
- `--path, -p TEXT`: Path to the virtual environment (default: `.venv`).

### `kyrex bundle`
Archives the current virtual environment and all its cached wheels into a single `.kyx` bundle.
```bash
kyrex bundle --output TEXT [OPTIONS]
```
- `--path, -p TEXT`: Path to the virtual environment directory to bundle.

### `kyrex restore`
Restores a virtual environment from a `.kyx` bundle.
```bash
kyrex restore [BUNDLE_FILE] [OPTIONS]
```
- `--path, -p TEXT`: Path to recreate the virtual environment.

### `kyrex share`
Starts the P2P wheel distribution server on the local network.
```bash
kyrex share [OPTIONS]
```
- `--port, -p INTEGER`: Port to bind the HTTP sharing server.

### `kyrex clone`
Clones a git repository and automatically bootstraps its dependencies.
```bash
kyrex clone [REPO_URL] [DEST_DIR]
```

### `kyrex bootstrap`
Initializes a virtual environment and installs dependencies detected in the current path (`pyproject.toml` or `requirements.txt`).
```bash
kyrex bootstrap
```

### `kyrex doctor`
Diagnoses and repairs local cache DBs, verifying file hashes and identifying environment drift.
```bash
kyrex doctor
```

---

## Security Model

Kyrex is engineered with a multi-layered security model to protect system hosts and developer environments:

-   **SHA-256 CAS Verification**: All wheels are indexed, named, and verified by their cryptographic SHA-256 hash. This guarantees cache integrity and prevents package spoofing.
-   **Strict Input Sanitization**: Python and Rust API boundaries reject any hash parameters that do not strictly match the 64-character hexadecimal format (`^[a-fA-F0-9]{64}$`).
-   **Path Traversal Prevention**: Bundle extraction and file read/write routines validate destination paths to block directory escape and tar-slip vulnerability exploits.
-   **Subprocess Isolation**: External helper programs (such as `git` or `uv`) are executed as structured lists with `shell=False`. This eliminates shell injection vectors.
-   **Parameterized SQL Queries**: All metadata transactions in the SQLite catalog use parameterized queries, neutralizing SQL injection attempts.
-   **Threat Model Assumptions**: Kyrex assumes that local LAN peers discovered via mDNS may serve untrusted binaries. Every wheel fetched over the local network is checked cryptographically against its PyPI-published SHA-256 checksum before write authorization.

---

## Testing

Kyrex contains an extensive test suite verifying the correctness of core operations across Rust and Python layers:

-   **Unit Tests**: Checks SQLite metadata transactions, foreign keys, and Content-Addressable Storage directory routing.
-   **Integration Tests**: Verifies complete bundling and restoration cycles by creating a test environment, caching mock wheels, creating a `.kyx` bundle, wiping local databases, restoring from the bundle, and validating that the environment matches perfectly.
-   **Security Tests**: Asserts that malformed, non-hex, or traversing path parameters in SQLite, CAS, and CLI methods raise validation errors and are blocked.
-   **CLI Smoke Tests**: Validates helper menus, argument parsers, and command exit codes under clean environments.

Execute the test suite locally:
```bash
python -m pytest -v
```

---

## Validation Status

Latest release v0.2.0 has been successfully verified under the following conditions:

-   [x] Fresh Windows installation validation.
-   [x] Python 3.13.7 virtual environment bootstrapping.
-   [x] Maturin compilation and PyPI-compatible wheel creation.
-   [x] CLI subcommands registration (`install`, `bundle`, `restore`, `share`, `doctor`, `clone`, `bootstrap`).
-   [x] Cryptographic verification on CAS writes and SQLite indexing.
-   [x] Portable `.kyx` bundle creation and restoration.
-   [x] Command-line version check and diagnostic checks.

---

## Compatibility Matrix

| Dependency / Environment | Supported Configurations |
| :--- | :--- |
| **Operating Systems** | Windows 10/11 (x86_64), Linux (x86_64, aarch64), macOS (Intel, Apple Silicon) |
| **Python Versions** | 3.8, 3.9, 3.10, 3.11, 3.12, 3.13 |
| **Rust Toolchain** | stable-x86_64 (rustc 1.96+) |
| **uv version** | 0.11.0 or newer |

---

## Performance Philosophy

Kyrex is designed around three goals:
- Minimize repeated package downloads over the internet.
- Maximize local cache reuse across workspaces.
- Reduce setup time for Python virtual environments.

Performance benchmarks will be published after standardized testing on identical hardware and network configurations. We do not publish synthetic benchmarks.

---

## FAQ

#### Why Rust?
Rust provides the memory safety, concurrent execution models, and compiler optimizations needed to compute cryptographic hashes and write Content-Addressable Storage (CAS) files concurrently, alongside high-performance tar/zstd archiving capabilities for portable `.kyx` bundles.

#### Does Kyrex replace pip or uv?
No. Kyrex leverages `uv` under the hood as its primary resolution engine. It sits on top of these tools to manage caching layers, P2P network sharing, bundle packaging, and hardware auto-mapping.

#### Does it work offline?
Yes. Once packages are cached in the global CAS, `kyrex install --offline` installs dependencies and recreates environments completely without internet connectivity.

#### Does it support Windows?
Yes. Kyrex is fully compatible with Windows 10/11 and Windows Server platforms, utilizing standard registry and system calls to identify GPU configurations.

#### Is the bundle portable?
The `.kyx` bundle is portable across machines running the same host operating system and architecture. It bundles the package wheels and environment metadata. Bundles created on Linux should not be restored directly on Windows.

#### Can I use it in CI?
Yes. Teleporting environments via `.kyx` bundles allows pipelines to unpack and restore dependency environments in seconds, bypassing resolution and download phases.

#### Where are packages stored globally?
Packages are stored in a central global cache directory at `~/.cache/kyrex/cas/` grouped by the first two characters of their SHA-256 hash.

#### How does P2P discovery work?
Kyrex uses mDNS (via the `zeroconf` protocol) to broadcast a local service named `_kyrex._tcp.local.`. Discovered peers are queried over HTTP for their package manifests.

#### Does P2P download verify wheel integrity?
Yes. When Kyrex downloads a wheel from a LAN peer, it calculates its SHA-256 hash and compares it against the index-resolved hash to prevent tampering.

#### Can I use Kyrex with requirements.txt?
Yes. Kyrex's `bootstrap` command parses `requirements.txt` or `pyproject.toml` configurations to resolve and install dependencies.

#### What happens if the peer disconnects during P2P download?
Kyrex automatically falls back to fetching the wheel from PyPI if a peer download fails or times out.

#### Does Kyrex compile source packages?
No. Kyrex works with pre-built wheel distributions (`.whl`). If a package only has source distributions (`.tar.gz`), it is compiled and resolved into a wheel by the underlying `uv` engine before caching.

#### How does CUDA auto-mapping work?
Kyrex checks system drivers, paths, and registry keys to identify the system's CUDA version. If installing `torch`, it overrides the target index url to the PyTorch wheels index matching the CUDA version.

#### Can I clean the cache?
Yes. You can use the `kyrex doctor` command to verify cache integrity and remove corrupted packages.

#### How is metadata managed?
All global metadata, registered environments, and package-to-hash mappings are stored in a SQLite database file located at `~/.cache/kyrex/metadata.db`.

---

## Known Limitations

-   **Windows wheel only (v0.2.0)**: Pre-compiled binary wheels are compiled for Windows platforms. macOS and Linux source installations require compilation via Maturin.
-   **Cross-platform bundle limitations**: Recreating a `.kyx` bundle is limited to the host platform because compiled C-extension wheels (such as `numpy` or `cryptography`) are platform-dependent.
-   **Network dependency on P2P**: P2P LAN sharing requires multicast network support. Some corporate VPNs and firewalls may block mDNS discovery.
-   **Benchmarks in progress**: Official benchmark statistics are currently in progress.

---

## Development Principles

Every feature added to Kyrex must satisfy:
- **Performance**: High speed through Rust-compiled IO and SQLite indexing.
- **Reliability**: Deterministic environment recreation from portable archives.
- **Reproducibility**: Verifiable builds with lock-free file sharing.
- **Security**: Cryptographic verification and secure subprocess execution.
- **Minimal Configuration**: Out-of-the-box setups without manual configurations.

---

## Release Roadmap

### v0.3
- Incremental bundle updates (differential packaging).
- Package deduplication inside `.kyx` archives.
- Offline metadata indexing.
- Advanced wheel compression.
- CI/CD runner optimizations.

---

### v0.4
- Cross-platform bundle validation.
- Custom plugin system.
- CLI UX enhancements and autocompletion templates.

---

### v0.5
- Distributed cache mirroring.
- Remote vaults.
- Authenticated peer sharing.

---

### v1.0
- Stable API.
- Production-ready core.
- Enterprise-grade support.

---

## Long-Term Vision

Kyrex's long-term vision is to become the operating system for Python dependencies and environments. Rather than being another package installer, Kyrex aims to provide a unified layer for caching, environment portability, offline development, LAN package distribution, reproducible builds, and hardware-aware dependency management. The goal is to make Python environments fast, reliable, and reproducible across laptops, workstations, CI pipelines, and enterprise infrastructure.

---

## Release Validation

Kyrex undergoes validation before every public release. 

See the [RELEASE_VALIDATION_REPORT.md](RELEASE_VALIDATION_REPORT.md) file for test logs, compatibility matrices, and validation summaries.

---

## Contributing

Contributions of all sizes are welcome.

Whether you're fixing bugs, improving documentation, proposing new features, or optimizing performance, we'd love your help.

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup instructions, coding guidelines, testing requirements, and the pull request workflow.

---

## Acknowledgements

Kyrex builds upon the excellent work of the Python and Rust ecosystems. Special thanks to the communities behind:

- Python
- Rust
- PyO3
- Maturin
- uv
- SQLite
- PyPI

Without these projects, Kyrex would not be possible.

---

## License

Kyrex is licensed under the MIT License. See the [LICENSE](LICENSE) file for complete details.

---

<p align="center">
  <strong>Build once. Cache forever. Restore anywhere.</strong>
</p>
