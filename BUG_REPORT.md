# Kyrex Bug Report

This document log records the resolved bugs, active workarounds, and recovery pipelines for Kyrex v1.0.

---

## 1. Resolved Issues & Verification Status

Resolved bug fixes are categorized by validation status:

- **Verified**: Fixed and verified locally on the host machine.
- **Tested**: Verified via automated unit/integration tests.
- **Expected**: Automatic recovery logic handled by system code.
- **Planned**: Long-term bugs under development.

| Bug / Issue | Status | Resolution |
| :--- | :---: | :--- |
| **Circular imports in Python** | **Verified** | Refactored module imports in `cli.py` to import on-demand. |
| **Missing `zeroconf` dependency**| **Verified** | Registered `"zeroconf>=0.60.0"` in `pyproject.toml`. |
| **Missing `uv` tool runtime** | **Verified** | Registered `"uv>=0.1.0"` in `pyproject.toml` to guarantee availability. |
| **Maturin `.vs/` build locks** | **Tested** | Added `.vs/` to `.gitignore` to prevent file access locks during packaging. |
| **Unregistered version flag** | **Verified** | Added `@click.version_option` to root command. |
| **Rust compiler warnings** | **Verified** | Removed unused imports and variable mutability qualifiers in `src/bundle.rs`. |
| **P2P peer connection timeout**| **Tested** | Implemented fallback to PyPI/offline cache if local peers disconnect. |
| **Tar-Slip path traversal** | **Tested** | Enforced verification check checks to reject files escaping CAS root. |
| **Mismatched platform wheels** | **Planned** | Warn and check compatibility profiles before restoring bundles (v1.1+). |

---

## 2. Recovery Protocols

Kyrex implements automatic recovery protocols:
- **Index Rebuild (`kyrex doctor --fix`)**: If SQLite index records are missing, doctor rebuilds database links for local CAS wheels.
- **Corrupted Cache Handling**: If a wheel hash check fails integrity verification, Kyrex deletes the corrupted cached wheel and re-downloads it.
