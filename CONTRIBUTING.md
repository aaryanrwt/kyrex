# Contributing to Kyrex

First of all, thank you for taking the time to contribute! We welcome contributions of all forms, including bug reports, feature requests, documentation improvements, and code changes.

---

## Development Setup

Kyrex is a hybrid Python/Rust package compiled using Maturin.

### Prerequisites
- Python 3.8+
- Rust toolchain (`rustup`)
- `uv` (recommended for faster package operations)

### Building Local Source
1. Clone the repository and navigate to the directory:
   ```bash
   git clone https://github.com/aaryanrwt/kyrex.git
   cd kyrex
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate # On Windows: .venv\Scripts\Activate.ps1
   ```
3. Install development requirements and compile the Rust extensions in editable mode:
   ```bash
   python -m pip install maturin pytest click rich packaging tomli
   maturin develop
   ```

---

## Code Guidelines

### Python
- Format code using `black` or `ruff`.
- Follow PEP 8 styles.
- Ensure all subprocess calls avoid `shell=True` and pass lists of arguments for security.
- Perform strict argument validation (e.g. SHA-256 validation).

### Rust
- Format code using `cargo fmt`.
- Address all compiler warnings (`#[warn(unused)]`, etc.).
- Validate input variables at the PyO3 boundary (`src/lib.rs`).

---

## Running Tests

Tests are located in the `tests/` directory and use `pytest`.

```bash
# Run the test suite
pytest -v
```

Before submitting a Pull Request, ensure that all test cases pass cleanly without errors.
