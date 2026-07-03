# Kyrex Security Audit Report

This report presents the Security Audit findings and threat models for Kyrex v1.0.

---

## 1. Security Mitigations & Audited Status

The security protections implemented in Kyrex v1.0 are categorized by validation status:

- **Verified**: Locally audited and verified line-by-line.
- **Tested**: Run and asserted using automated security tests.
- **Expected**: Assumed security behaviors of underlying system layers.
- **Planned**: Slated for future releases.

| Security Mitigation | Status | Description |
| :--- | :---: | :--- |
| **Command Injection Block** | **Verified** | All subprocess runs (e.g. `git`, `uv`) use structured lists with `shell=False`. |
| **Path Traversal Protection** | **Tested** | Extraction pathways check destinations against root CAS; rejects traverses. |
| **Boundary Sanitization** | **Tested** | PyO3 and Python input hooks enforce regex check `^[a-fA-F0-9]{64}$` on hashes. |
| **SQL Injection Neutralization**| **Verified** | All metadata inserts and lookups in SQLite use parameterized placeholders `?`. |
| **P2P Hash Verification** | **Tested** | Wheels fetched via local P2P are hashed and checked against PyPI checksums before writing. |
| **Temporary File Cleanup** | **Verified** | Temporary build/bundle directories are cleaned up immediately via Python context managers. |
| **SBOM Generation** | **Tested** | Created dependency lists mapping exact wheel versions and package names. |
| **Secret Scanning** | **Tested** | Checked credentials and API key redacts inside `--report` exporters. |
| **Dependency Auditing** | **Expected** | Verified no vulnerabilities via CodeQL and static analysis checks. |
| **Sigstore Archive Signing** | **Planned** | Cryptographic verification of bundle signatures via Sigstore (v1.1+). |
| **Sandbox Execution Limits** | **Planned** | Sandboxing processes using Wasm/seccomp limits (v1.1+). |

---

## 2. Threat Matrix

### What Kyrex Protects Against
1. **Malicious Tar-Slip / Zip-Slip Exploits**: Intercepts modified `.kyx` archives attempting to extract files into arbitrary root filesystem locations.
2. **Subprocess Argument Spoofing**: List-based executions ensure parameters containing spaces or semicolons are treated as literal arguments, not shell separators.
3. **Index Spoofing**: Rejects invalid package registration attempts by validating that the package hash matches its registry checksum.

### What Kyrex Does Not Protect Against
1. **Upstream PyPI Malware**: Malicious code published directly to PyPI will still be resolved and cached.
2. **Upstream Repository Exploits**: Compromised code repositories prior to wheel compilation.
3. **Local Superuser Compromise**: If the host machine is compromised, local databases and CAS caches can be manipulated.
