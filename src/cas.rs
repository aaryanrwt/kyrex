use sha2::{Digest, Sha256};
use std::fs;
use std::io::{self, Read};
use std::path::{Path, PathBuf};

/// Calculate the SHA-256 hash of a file, returning its hex representation.
pub fn calculate_hash<P: AsRef<Path>>(file_path: P) -> io::Result<String> {
    let mut file = fs::File::open(file_path)?;
    let mut hasher = Sha256::new();
    let mut buffer = [0; 65536]; // 64KB chunks

    loop {
        let count = file.read(&mut buffer)?;
        if count == 0 {
            break;
        }
        hasher.update(&buffer[..count]);
    }

    let result = hasher.finalize();
    Ok(hex::encode(result))
}

/// Get the path to where a file with the given hash would be stored in the CAS.
pub fn get_cas_path<P: AsRef<Path>>(cas_dir: P, hash: &str) -> PathBuf {
    if hash.len() < 2 {
        cas_dir.as_ref().join(hash)
    } else {
        cas_dir.as_ref().join(&hash[..2]).join(hash)
    }
}

/// Copy a wheel file into the CAS, verifying its hash. Returns the computed hash.
pub fn add_to_cas<P: AsRef<Path>, Q: AsRef<Path>>(
    cas_dir: P,
    src_file: Q,
) -> io::Result<(String, PathBuf, u64)> {
    let hash = calculate_hash(&src_file)?;
    let dest_path = get_cas_path(&cas_dir, &hash);

    if let Some(parent) = dest_path.parent() {
        fs::create_dir_all(parent)?;
    }

    let metadata = fs::metadata(&src_file)?;
    let file_size = metadata.len();

    // Copy the file if it's not already in the CAS
    if !dest_path.exists() {
        fs::copy(&src_file, &dest_path)?;
    }

    Ok((hash, dest_path, file_size))
}

/// Check if a string is a valid 64-character hex SHA-256 hash.
pub fn is_valid_hash(hash: &str) -> bool {
    hash.len() == 64 && hash.chars().all(|c| c.is_ascii_hexdigit())
}

/// Verify that a file in the CAS matches its hash. Returns false if there's a mismatch or the file is missing.
pub fn verify_cas_file<P: AsRef<Path>>(cas_dir: P, hash: &str) -> bool {
    if !is_valid_hash(hash) {
        return false;
    }
    let file_path = get_cas_path(cas_dir, hash);
    if !file_path.exists() {
        return false;
    }
    match calculate_hash(&file_path) {
        Ok(computed_hash) => computed_hash == hash,
        Err(_) => false,
    }
}
