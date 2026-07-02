use rusqlite::{params, Connection, Result};
use std::path::Path;

pub fn init_db<P: AsRef<Path>>(db_path: P) -> Result<()> {
    if let Some(parent) = db_path.as_ref().parent() {
        std::fs::create_dir_all(parent).ok();
    }
    let conn = Connection::open(db_path)?;

    // Enable foreign keys
    conn.execute("PRAGMA foreign_keys = ON;", [])?;

    // Create cas_files table
    conn.execute(
        "CREATE TABLE IF NOT EXISTS cas_files (
            hash TEXT PRIMARY KEY,
            file_name TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );",
        [],
    )?;

    // Create environments table
    conn.execute(
        "CREATE TABLE IF NOT EXISTS environments (
            env_path TEXT PRIMARY KEY,
            python_version TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );",
        [],
    )?;

    // Create env_packages table linking environments to packages and their CAS wheels
    conn.execute(
        "CREATE TABLE IF NOT EXISTS env_packages (
            env_path TEXT NOT NULL,
            package_name TEXT NOT NULL,
            version TEXT NOT NULL,
            wheel_hash TEXT NOT NULL,
            PRIMARY KEY (env_path, package_name),
            FOREIGN KEY (env_path) REFERENCES environments(env_path) ON DELETE CASCADE,
            FOREIGN KEY (wheel_hash) REFERENCES cas_files(hash)
        );",
        [],
    )?;

    Ok(())
}

pub fn add_cas_file<P: AsRef<Path>>(
    db_path: P,
    hash: &str,
    file_name: &str,
    file_size: u64,
) -> Result<()> {
    let conn = Connection::open(db_path)?;
    conn.execute(
        "INSERT OR REPLACE INTO cas_files (hash, file_name, file_size) VALUES (?1, ?2, ?3);",
        params![hash, file_name, file_size],
    )?;
    Ok(())
}

pub fn register_environment<P: AsRef<Path>>(
    db_path: P,
    env_path: &str,
    python_version: &str,
) -> Result<()> {
    let conn = Connection::open(db_path)?;
    conn.execute(
        "INSERT OR REPLACE INTO environments (env_path, python_version) VALUES (?1, ?2);",
        params![env_path, python_version],
    )?;
    Ok(())
}

pub fn register_env_package<P: AsRef<Path>>(
    db_path: P,
    env_path: &str,
    package_name: &str,
    version: &str,
    wheel_hash: &str,
) -> Result<()> {
    let conn = Connection::open(db_path)?;
    conn.execute(
        "INSERT OR REPLACE INTO env_packages (env_path, package_name, version, wheel_hash) VALUES (?1, ?2, ?3, ?4);",
        params![env_path, package_name, version, wheel_hash],
    )?;
    Ok(())
}

pub fn get_env_packages<P: AsRef<Path>>(
    db_path: P,
    env_path: &str,
) -> Result<Vec<(String, String, String)>> {
    let conn = Connection::open(db_path)?;
    let mut stmt = conn.prepare(
        "SELECT package_name, version, wheel_hash FROM env_packages WHERE env_path = ?1;",
    )?;
    let rows = stmt.query_map(params![env_path], |row| {
        Ok((row.get(0)?, row.get(1)?, row.get(2)?))
    })?;

    let mut pkgs = Vec::new();
    for r in rows {
        pkgs.push(r?);
    }
    Ok(pkgs)
}

pub fn clear_env_packages<P: AsRef<Path>>(db_path: P, env_path: &str) -> Result<()> {
    let conn = Connection::open(db_path)?;
    conn.execute(
        "DELETE FROM env_packages WHERE env_path = ?1;",
        params![env_path],
    )?;
    Ok(())
}

pub fn get_all_cas_files<P: AsRef<Path>>(db_path: P) -> Result<Vec<(String, String, u64)>> {
    let conn = Connection::open(db_path)?;
    let mut stmt = conn.prepare("SELECT hash, file_name, file_size FROM cas_files;")?;
    let rows = stmt.query_map([], |row| {
        let size_i64: i64 = row.get(2)?;
        Ok((row.get(0)?, row.get(1)?, size_i64 as u64))
    })?;

    let mut files = Vec::new();
    for r in rows {
        files.push(r?);
    }
    Ok(files)
}

pub fn remove_cas_file<P: AsRef<Path>>(db_path: P, hash: &str) -> Result<()> {
    let conn = Connection::open(db_path)?;
    conn.execute("DELETE FROM cas_files WHERE hash = ?1;", params![hash])?;
    Ok(())
}
