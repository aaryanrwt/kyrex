use sha2::Digest;
use std::fs::File;
use std::io::{self, Read};
use std::path::Path;
use tar::{Archive, Builder, Header};
use zstd::{Decoder, Encoder};

/// Packs metadata and wheel files into a compressed .kyx archive.
pub fn create_bundle(
    metadata_json: &str,
    wheel_paths: Vec<(String, String)>, // (hash, local CAS path)
    output_path: &str,
) -> io::Result<()> {
    let out_file = File::create(output_path)?;
    // Use zstd compression level 3 (default, good balance of speed and size)
    let encoder = Encoder::new(out_file, 3)?;
    let mut builder = Builder::new(encoder);

    // 1. Write metadata.json to the archive
    let metadata_bytes = metadata_json.as_bytes();
    let mut header = Header::new_gnu();
    header.set_size(metadata_bytes.len() as u64);
    header.set_mode(0o644);
    header.set_path("metadata.json")?;
    header.set_cksum();
    builder.append(&header, metadata_bytes)?;

    // 2. Add each wheel file
    for (hash, cas_path) in wheel_paths {
        let mut file = File::open(&cas_path)?;
        let metadata = file.metadata()?;
        let mut header = Header::new_gnu();
        header.set_size(metadata.len());
        header.set_mode(0o644);
        header.set_path(format!("wheels/{}.whl", hash))?;
        header.set_cksum();
        builder.append(&header, &mut file)?;
    }

    // Finish building tar and flush zstd encoder
    let encoder = builder.into_inner()?;
    encoder.finish()?;
    Ok(())
}

/// Extracts wheels from a .kyx archive into the CAS, and returns the metadata JSON string.
pub fn extract_bundle(bundle_path: &str, cas_dir: &str) -> io::Result<String> {
    let file = File::open(bundle_path)?;
    let decoder = Decoder::new(file)?;
    let mut archive = Archive::new(decoder);

    let mut metadata_json = String::new();
    let cas_dir_path = Path::new(cas_dir);

    for entry_result in archive.entries()? {
        let mut entry = entry_result?;
        let path = entry.path()?.to_path_buf();
        let path_str = path.to_string_lossy();

        if path_str == "metadata.json" {
            entry.read_to_string(&mut metadata_json)?;
        } else if path_str.starts_with("wheels/") && path_str.ends_with(".whl") {
            // Extract the hash from filename "wheels/<hash>.whl"
            if let Some(filename) = path.file_name() {
                let filename_str = filename.to_string_lossy();
                if let Some(hash) = filename_str.strip_suffix(".whl") {
                    if !crate::cas::is_valid_hash(hash) {
                        return Err(io::Error::new(
                            io::ErrorKind::InvalidData,
                            format!("Invalid wheel hash in bundle: {}", hash),
                        ));
                    }
                    // Get destination path in CAS
                    let dest_path = crate::cas::get_cas_path(cas_dir_path, hash);
                    if let Some(parent) = dest_path.parent() {
                        std::fs::create_dir_all(parent)?;
                    }
                    let mut dest_file = File::create(&dest_path)?;
                    io::copy(&mut entry, &mut dest_file)?;
                }
            }
        }
    }

    if metadata_json.is_empty() {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "Missing metadata.json in Kyrex bundle",
        ));
    }

    Ok(metadata_json)
}

/// Reads metadata.json from a .kyx bundle without extracting any wheels.
pub fn inspect_bundle(bundle_path: &str) -> io::Result<String> {
    let file = File::open(bundle_path)?;
    let decoder = Decoder::new(file)?;
    let mut archive = Archive::new(decoder);

    for entry_result in archive.entries()? {
        let mut entry = entry_result?;
        let path = entry.path()?.to_path_buf();
        let path_str = path.to_string_lossy();

        if path_str == "metadata.json" {
            let mut metadata_json = String::new();
            entry.read_to_string(&mut metadata_json)?;
            return Ok(metadata_json);
        }
    }

    Err(io::Error::new(
        io::ErrorKind::InvalidData,
        "Missing metadata.json in Kyrex bundle",
    ))
}

/// Verifies the cryptographic integrity of a .kyx bundle (its wheels and metadata).
pub fn verify_bundle(bundle_path: &str) -> io::Result<bool> {
    let file = File::open(bundle_path)?;
    let decoder = Decoder::new(file)?;
    let mut archive = Archive::new(decoder);

    let mut has_metadata = false;

    for entry_result in archive.entries()? {
        let mut entry = entry_result?;
        let path = entry.path()?.to_path_buf();
        let path_str = path.to_string_lossy();

        if path_str == "metadata.json" {
            has_metadata = true;
        } else if path_str.starts_with("wheels/") && path_str.ends_with(".whl") {
            if let Some(filename) = path.file_name() {
                let filename_str = filename.to_string_lossy();
                if let Some(hash) = filename_str.strip_suffix(".whl") {
                    if !crate::cas::is_valid_hash(hash) {
                        return Ok(false);
                    }

                    let mut hasher = sha2::Sha256::new();
                    let mut buffer = [0; 65536];
                    loop {
                        let n = entry.read(&mut buffer)?;
                        if n == 0 {
                            break;
                        }
                        hasher.update(&buffer[..n]);
                    }
                    let calculated_hash = hex::encode(hasher.finalize());
                    if calculated_hash != hash {
                        return Ok(false);
                    }
                }
            }
        }
    }

    Ok(has_metadata)
}
