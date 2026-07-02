# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [0.2.0] - 2026-07-02

### Added
- **Content-Addressable Storage (CAS)**: Организованный кэш колес (`~/.cache/kyrex/cas/`).
- **SQLite Catalog**: Database index for packages, hashes, and environment tracking (`~/.cache/kyrex/metadata.db`).
- **Zero-Setup CUDA & Hardware Detection**: Automatically detects CUDA version and maps packages (`torch`) to optimized GPU wheels.
- **P2P LAN Sharing (`kyrex share`)**: Spawns HTTP wheel registry and advertises via mDNS (`zeroconf`) for local package distribution over the network.
- **Environment Teleportation (`kyrex bundle` / `kyrex restore`)**: Compresses virtualenvs into portable `.kyx` archives.
- **Cloning & Bootstrapping (`kyrex clone` / `kyrex bootstrap`)**: One-command repository bootstrapping.
- **Diagnostics (`kyrex doctor`)**: Analyzes cache directories, database records, and virtualenv drift.

### Secured
- Enforced strict SHA-256 validation (`^[a-fA-F0-9]{64}$`) on all input hashes at both PyO3 Rust bindings and Python core APIs to prevent path/directory traversal attacks.
- Refactored all subprocess runs to list-based arguments with `shell=False` to block command injection vulnerabilities.

### Changed
- Replaced non-ASCII terminal graphics with standard CP1252 ASCII equivalents to resolve crashes on Windows console encodings.
