import json
import os
import shutil
import tempfile
from pathlib import Path
import pytest

# We can import kyrex core modules
# Since it imports kyrex_rust, we will ensure it compiles first in our command execution phase.
from kyrex.core import (
    init_kyrex,
    add_file_to_cas,
    get_file_cas_path,
    verify_file_in_cas,
    register_env,
    link_package_to_env,
    get_env_metadata,
    clear_env,
    get_all_cached_files,
    create_environment_bundle,
    restore_environment_bundle,
)

@pytest.fixture(autouse=True)
def setup_test_env(monkeypatch):
    """Overrides cache and database directories for a clean test environment."""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Override the paths in kyrex.core
        import kyrex.core
        monkeypatch.setattr(kyrex.core, "CACHE_DIR", temp_path)
        monkeypatch.setattr(kyrex.core, "CAS_DIR", temp_path / "cas")
        monkeypatch.setattr(kyrex.core, "DB_PATH", temp_path / "metadata.db")
        
        # Re-initialize the test db
        init_kyrex()
        yield temp_path

def test_db_registration(setup_test_env):
    """Tests environment and package registration in SQLite."""
    env_path = setup_test_env / "test_venv"
    register_env(env_path, "3.10.1")
    
    valid_hash = "a" * 64
    # Register the file in the database first to satisfy foreign key constraints
    from kyrex.core import DB_PATH
    import kyrex.kyrex_rust as kyrex_rust
    kyrex_rust.add_cas_file(str(DB_PATH), valid_hash, "six-1.16.0.whl", 100)
    
    # Check that environment packages can be linked and retrieved
    link_package_to_env(env_path, "six", "1.16.0", valid_hash)
    pkgs = get_env_metadata(env_path)
    
    assert len(pkgs) == 1
    assert pkgs[0] == ("six", "1.16.0", valid_hash)
    
    clear_env(env_path)
    assert len(get_env_metadata(env_path)) == 0

def test_cas_operations(setup_test_env):
    """Tests hashing, adding to CAS, and integrity verification."""
    # Create a dummy wheel file
    dummy_file = setup_test_env / "six-1.16.0-py2.py3-none-any.whl"
    dummy_file.write_text("dummy wheel content")
    
    # Add to CAS
    hash_str, cas_path, file_size = add_file_to_cas(dummy_file)
    assert len(hash_str) == 64 # SHA-256 is 64 chars hex
    assert cas_path.exists()
    assert file_size == len("dummy wheel content")
    
    # Check integrity
    assert verify_file_in_cas(hash_str)
    
    # Check listing cached files
    cached = get_all_cached_files()
    assert len(cached) == 1
    assert cached[0][0] == hash_str
    assert cached[0][1] == "six-1.16.0-py2.py3-none-any.whl"

def test_bundling_and_restoration(setup_test_env):
    """Tests environment teleportation by creating and restoring a .kyx bundle."""
    # Create two dummy wheel files and add them to CAS
    whl1 = setup_test_env / "pkg1-1.0.0-py3-none-any.whl"
    whl1.write_text("pkg1 contents")
    hash1, _, _ = add_file_to_cas(whl1)
    
    whl2 = setup_test_env / "pkg2-2.0.0-py3-none-any.whl"
    whl2.write_text("pkg2 contents")
    hash2, _, _ = add_file_to_cas(whl2)
    
    # Register an environment and associate packages
    env_path = setup_test_env / "src_venv"
    register_env(env_path, "3.10.1")
    link_package_to_env(env_path, "pkg1", "1.0.0", hash1)
    link_package_to_env(env_path, "pkg2", "2.0.0", hash2)
    
    # Bundle the environment
    bundle_path = setup_test_env / "env.kyx"
    metadata = create_environment_bundle(env_path, bundle_path)
    
    assert bundle_path.exists()
    assert len(metadata["packages"]) == 2
    
    # Now simulate restoring on a clean system
    # 1. Clear database entries and CAS files on disk
    shutil.rmtree(setup_test_env / "cas")
    os.remove(setup_test_env / "metadata.db")
    
    # Re-init db (fresh start)
    init_kyrex()
    
    # 2. Restore from bundle
    restored_meta = restore_environment_bundle(bundle_path)
    assert len(restored_meta["packages"]) == 2
    assert restored_meta["packages"][0]["name"] in ["pkg1", "pkg2"]
    
    # 3. Check that the wheel files were restored to CAS
    for pkg in restored_meta["packages"]:
        h = pkg["hash"]
        restored_cas_path = get_file_cas_path(h)
        assert restored_cas_path.exists()
        assert verify_file_in_cas(h)

def test_security_hash_validation(setup_test_env):
    """Tests that invalid hash inputs are blocked to prevent directory traversals."""
    env_path = setup_test_env / "sec_venv"
    register_env(env_path, "3.10.1")
    
    # Try invalid hashes
    for invalid_hash in ["abc", "a" * 63, "a" * 65, "../../../etc/passwd", "..\\..\\file.txt"]:
        with pytest.raises(ValueError):
            link_package_to_env(env_path, "six", "1.16.0", invalid_hash)
