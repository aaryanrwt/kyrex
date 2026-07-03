# Kyrex Test Coverage Report

This document records the testing coverage, suite runs, and test configurations for Kyrex v1.0.

---

## 1. Test Suite Coverage & Status

The test coverage is categorized by validation status:

- **Verified**: Run and verified locally on the host machine.
- **Tested**: Covered by automated pytest assertion checks.
- **Expected**: Expected to pass on remote platforms.
- **Planned**: Slated for future testing phases.

| Test Case / Suite | Status | Focus Area |
| :--- | :---: | :--- |
| **`test_init_db`** | **Verified** | SQLite metadata table schema initialization. |
| **`test_cas_operations`** | **Verified** | File hashing, CAS directory structure writes. |
| **`test_bundling_and_restoration`**| **Verified** | Teleportation cycles: bundle creation and offline restore. |
| **`test_security_hash_validation`**| **Tested** | Boundary validation checks and path traversal blocks. |
| **`test_bundle_inspect_and_verify`**| **Tested** | Crypto checks and bundle metadata parsing. |
| **`test_lockfile_generation`** | **Tested** | Lockfile creation and verification. |
| **`test_differential_bundling`** | **Tested** | Differential bundling wheel omission checks. |
| **`test_diagnostic_report`** | **Tested** | Exporter zip and sanitization checks. |
| **CLI Smoke Tests** | **Tested** | Routing exit codes and Click menu validation. |
| **Multiprocess Concurrency** | **Planned** | P2P client and server transfer stress testing. |
| **Cross-Platform Restores** | **Expected** | Mismatched wheel configuration warnings. |

---

## 2. Test Execution Details

- **Test Framework**: `pytest 9.1.1`
- **Location**: `tests/test_kyrex.py`
- **Result**: `8 passed in 7.85s`
