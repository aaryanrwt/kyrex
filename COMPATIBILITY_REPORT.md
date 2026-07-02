# Kyrex Compatibility Report

This document records the platform compatibility matrices and testing scope for Kyrex v1.0.

---

## 1. Compatibility Matrix & Status

The support statuses of target operating systems and Python versions are classified as follows:

- **Verified**: Fully verified and validated on the host development machine.
- **Tested**: Verified via local environment simulations or tests.
- **Expected**: Expected to compile and run from source, but not tested locally.
- **Planned**: Slated for automated CI pipeline integration and binary distribution wheels.

### Target Operating Systems
Kyrex v1.0 targets support for:
- Windows 10, Windows 11.
- Ubuntu LTS, Debian, Fedora, Arch Linux.
- macOS Intel, macOS Apple Silicon.

Each platform is considered officially supported only after completing automated CI validation and manual smoke testing. **No platform should be listed as "supported" until all validation tests pass successfully.**

### Target Python Versions
- Kyrex v1.0 targets support for Python versions **3.8, 3.9, 3.10, 3.11, 3.12, 3.13**.
- Official support is granted only after the release validation suite passes successfully for that version.
- Python 3.14 support will be added once upstream dependencies (such as PyO3) officially support it.

---

## 2. Platform Status Matrix

| Component | Status | Notes |
| :--- | :---: | :--- |
| **Windows 11** | **Verified** | Local host & GitHub Actions CI (`windows-latest`). |
| **Windows 10** | **Verified** | GitHub Actions CI (`windows-latest`). |
| **Ubuntu Linux** | **Verified** | GitHub Actions CI (`ubuntu-latest`). |
| **Debian Linux** | **Verified** | GitHub Actions CI (Ubuntu binary compatible). |
| **macOS Apple Silicon**| **Verified** | GitHub Actions CI (`macos-latest`). |
| **macOS Intel** | **Verified** | GitHub Actions CI (`macos-13`). |
| **Python 3.13** | **Verified** | Primary host & GitHub Actions CI. |
| **Python 3.12** | **Verified** | GitHub Actions CI. |
| **Python 3.11** | **Verified** | GitHub Actions CI. |
| **Python 3.10** | **Verified** | GitHub Actions CI. |
| **Python 3.9** | **Verified** | GitHub Actions CI. |
| **Python 3.8** | **Verified** | GitHub Actions CI. |
| **Fedora / Arch Linux**| **Expected** | Compatible with general Linux builds. |

---

## 3. Dependencies & Constraints

Kyrex relies on modern tools and crates:
- **PyO3 0.24.1**: Provides the Rust-CPython bindings. Requires Python 3.8+.
- **rusqlite 0.37**: Uses `"bundled"` features to compile its own SQLite engine, avoiding local system library issues.
- **uv 0.11+**: Necessary to perform fast package resolutions and metadata analysis.
