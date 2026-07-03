# Kyrex v1.0 Pre-Release Checklist

This checklist tracks the quality assurance gates that must be satisfied before marking Kyrex v1.0 as stable and publishing it to GitHub and PyPI.

---

## 1. Quality Gates

- [ ] **CI Pipeline Validation**
  - [ ] GitHub Actions CI workflows pass on Windows Latest, Ubuntu Latest, and macOS Latest.
  - [ ] Lint check (`cargo fmt` and `ruff check`) returns zero violations.
  - [ ] Static analysis check (`cargo clippy` and `ruff`) returns zero warnings.
  - [ ] All Rust unit tests (`cargo test`) pass.
  - [ ] All Python integration tests (`pytest`) pass.
  - [ ] Twine check (`twine check dist/*`) returns a `PASSED` status with no metadata errors.

- [ ] **Release Packaging Audit**
  - [ ] Source distribution (`.tar.gz`) builds successfully via `python -m build`.
  - [ ] Binary wheel (`.whl`) builds successfully via Maturin.
  - [ ] Version numbers are synchronized to `1.0.0` in:
    - [ ] `pyproject.toml`
    - [ ] `Cargo.toml`
    - [ ] `kyrex/__init__.py`
    - [ ] `kyrex/cli.py`
    - [ ] `kyrex/core.py`
    - [ ] All documentation pages and release reports.

- [ ] **Platform & Runtime Verification**
  - [ ] Fresh installation validation passes on Windows 11 without using cached assets.
  - [ ] Editable installation runs successfully (`pip install -e .`).
  - [ ] Local wheels installation runs successfully.
  - [ ] Python 3.10-3.13 targeted compatibility checked.

- [ ] **CLI & Functional Hardening**
  - [ ] `kyrex doctor --report` generates support zip bundles correctly.
  - [ ] `kyrex lock` generates reproducible `.kyx.lock` files.
  - [ ] `kyrex restore` successfully recreates environments from lockfiles.
  - [ ] `kyrex bundle --base` creates differential environment archives.
  - [ ] Parallel downloads query active LAN peers and fallback to PyPI.
  - [ ] No secrets, tokens, API keys, or private credential paths are committed or leaked in logs.

- [ ] **Documentation Review**
  - [ ] All repository documentation pages use relative links.
  - [ ] `ARCHITECTURE_REPORT.md` covers CAS, SQLite, `.kyx`, and mDNS execution models.
  - [ ] `BENCHMARK_REPORT.md` records 10-20 run statistics (min, max, median, standard deviation).
  - [ ] Threat model, non-goals, and known limitations are clearly documented.
