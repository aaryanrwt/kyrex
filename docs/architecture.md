# Kyrex: Architecture & Design Decisions

This document details the architectural decisions, storage formats, and networking protocols that define the Kyrex Dependency Infrastructure Layer.

---

## 1. Architectural Choices & Rationale

### Why Rust?
Rust was chosen for Kyrex's performance-critical subsystems (CAS filesystem operations, tar/zstd archiving, cryptographic hashing, and SQLite metadata indexing) due to its:
- **Memory Safety**: Guaranteed compile-time safety without garbage collection.
- **High-Performance IO**: Optimized filesystem manipulation and system calls.
- **Concurrency Support**: Thread-safe operations for peer-to-peer data transfers and cache verification.
- **PyO3 Bindings**: Clean, high-performance integration with CPython, compiling as a native binary module.

### Why SQLite?
All global metadata, registered environments, and package-to-hash mappings are stored in a local SQLite database at `~/.cache/kyrex/metadata.db`. Rationale:
- **Zero Configuration**: Serverless, self-contained, and requires no daemon.
- **ACID Compliance**: Prevents database corruption during concurrent installs or interrupted transfers.
- **Relational Integrity**: Enforces strict foreign keys mapping environments to cached wheels.

### Why Content-Addressable Storage (CAS)?
Rather than storing wheel files in folder structures matching packages, wheels are stored in a flat directory (`~/.cache/kyrex/cas/`) under their SHA-256 hash. Rationale:
- **Deduplication**: If multiple projects or virtual environments use the exact same package version, only one copy is kept in storage.
- **Hard-Link Restoration**: Wheels are linked directly from the CAS to the target virtualenv, avoiding duplicate file writes and disk allocations.
- **Integrity**: File corruption is immediately detectable by hashing the file and checking it against its filename.

### Why `.kyx`?
The `.kyx` format is a compressed archive containing:
1. `metadata.json`: Projects environment configuration, python version, and package names.
2. `wheels/`: Relocatable binary wheels mapped by their SHA-256 hash.
This self-contained environment bundle allows developers to teleport entire Python virtual environments offline.

### Why `.kyx.lock`?
The `.kyx.lock` format is a declarative JSON file that captures exact environment package configurations (hashes, versions, filenames) without shipping binary files. This allows lightweight, reproducible restorations from P2P or PyPI.

---

## 2. Core Execution Models

### How Restore Works Internally
```
[ .kyx Archive ]
       │
       ▼ (zstd decompression)
[ tar Stream ] ──► Extract metadata.json
       │
       ├─► Extract wheels/ to CAS (~/.cache/kyrex/cas/)
       │
       ▼
[ SQLite Index ] ──► Register restored wheels in database
       │
       ▼
[ Target Venv ] ──► Link wheel files from CAS to site-packages
```

1. **Unpacking**: The `.kyx` file is decompressed via a zstd stream, feeding into a tar archive parser.
2. **Metadata Reading**: The parser reads `metadata.json` first to extract Python version and package lists.
3. **CAS Extraction**: Package wheels are extracted and verified before writing to the Content-Addressable Storage directory.
4. **Registry DB Sync**: Restored package details are added to the local SQLite database.
5. **Venv Reconstituting**: Kyrex creates a clean Python virtualenv and hard-links the packages from the CAS.

### How Hashing Works
To ensure memory efficiency during hashing, files are read in 64KB chunks in Rust, feeding into a SHA-256 hasher state:
```rust
let mut file = fs::File::open(file_path)?;
let mut hasher = Sha256::new();
let mut buffer = [0; 65536]; // 64KB buffer
loop {
    let count = file.read(&mut buffer)?;
    if count == 0 { break; }
    hasher.update(&buffer[..count]);
}
let result = hasher.finalize();
Ok(hex::encode(result))
```
This blocks directory escape and prevents memory exhaustion when hashing large ML wheel files (e.g. PyTorch).

### How Peer Discovery Works
Kyrex broadcasts a local service named `_kyrex._tcp.local.` on port `8990` (or the user-configured sharing port). Peers running `kyrex share` listen for multicast queries. When a peer is discovered, the P2P client queries the peer's `/manifest` HTTP endpoint to fetch the list of cached packages. Wheels are requested directly via `/wheels/<hash>`.
