use pyo3::exceptions::{PyIOError, PyRuntimeError};
use pyo3::prelude::*;

mod bundle;
mod cas;
mod db;

fn to_io_err(err: std::io::Error) -> PyErr {
    PyIOError::new_err(err.to_string())
}

fn to_db_err(err: rusqlite::Error) -> PyErr {
    PyRuntimeError::new_err(err.to_string())
}

#[pyfunction]
fn init_db(db_path: &str) -> PyResult<()> {
    db::init_db(db_path).map_err(to_db_err)
}

#[pyfunction]
fn add_cas_file(db_path: &str, hash: &str, file_name: &str, file_size: u64) -> PyResult<()> {
    if !cas::is_valid_hash(hash) {
        return Err(pyo3::exceptions::PyValueError::new_err(
            "Invalid SHA-256 hash",
        ));
    }
    db::add_cas_file(db_path, hash, file_name, file_size).map_err(to_db_err)
}

#[pyfunction]
fn register_environment(db_path: &str, env_path: &str, python_version: &str) -> PyResult<()> {
    db::register_environment(db_path, env_path, python_version).map_err(to_db_err)
}

#[pyfunction]
fn register_env_package(
    db_path: &str,
    env_path: &str,
    package_name: &str,
    version: &str,
    wheel_hash: &str,
) -> PyResult<()> {
    if !cas::is_valid_hash(wheel_hash) {
        return Err(pyo3::exceptions::PyValueError::new_err(
            "Invalid SHA-256 hash",
        ));
    }
    db::register_env_package(db_path, env_path, package_name, version, wheel_hash)
        .map_err(to_db_err)
}

#[pyfunction]
fn get_env_packages(db_path: &str, env_path: &str) -> PyResult<Vec<(String, String, String)>> {
    db::get_env_packages(db_path, env_path).map_err(to_db_err)
}

#[pyfunction]
fn clear_env_packages(db_path: &str, env_path: &str) -> PyResult<()> {
    db::clear_env_packages(db_path, env_path).map_err(to_db_err)
}

#[pyfunction]
fn get_all_cas_files(db_path: &str) -> PyResult<Vec<(String, String, u64)>> {
    db::get_all_cas_files(db_path).map_err(to_db_err)
}

#[pyfunction]
fn remove_cas_file(db_path: &str, hash: &str) -> PyResult<()> {
    if !cas::is_valid_hash(hash) {
        return Err(pyo3::exceptions::PyValueError::new_err(
            "Invalid SHA-256 hash",
        ));
    }
    db::remove_cas_file(db_path, hash).map_err(to_db_err)
}

#[pyfunction]
fn calculate_hash(file_path: &str) -> PyResult<String> {
    cas::calculate_hash(file_path).map_err(to_io_err)
}

#[pyfunction]
fn get_cas_path(cas_dir: &str, hash: &str) -> PyResult<String> {
    if !cas::is_valid_hash(hash) {
        return Err(pyo3::exceptions::PyValueError::new_err(
            "Invalid SHA-256 hash",
        ));
    }
    Ok(cas::get_cas_path(cas_dir, hash)
        .to_string_lossy()
        .into_owned())
}

#[pyfunction]
fn add_to_cas(cas_dir: &str, src_file: &str) -> PyResult<(String, String, u64)> {
    let (hash, dest_path, file_size) = cas::add_to_cas(cas_dir, src_file).map_err(to_io_err)?;
    Ok((hash, dest_path.to_string_lossy().into_owned(), file_size))
}

#[pyfunction]
fn verify_cas_file(cas_dir: &str, hash: &str) -> bool {
    cas::verify_cas_file(cas_dir, hash)
}

#[pyfunction]
fn create_bundle(
    metadata_json: &str,
    wheel_paths: Vec<(String, String)>,
    output_path: &str,
) -> PyResult<()> {
    bundle::create_bundle(metadata_json, wheel_paths, output_path).map_err(to_io_err)
}

#[pyfunction]
fn extract_bundle(bundle_path: &str, cas_dir: &str) -> PyResult<String> {
    bundle::extract_bundle(bundle_path, cas_dir).map_err(to_io_err)
}

#[pyfunction]
fn inspect_bundle(bundle_path: &str) -> PyResult<String> {
    bundle::inspect_bundle(bundle_path).map_err(to_io_err)
}

#[pyfunction]
fn verify_bundle(bundle_path: &str) -> PyResult<bool> {
    bundle::verify_bundle(bundle_path).map_err(to_io_err)
}

/// A Python module implemented in Rust.
#[pymodule]
fn kyrex_rust(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(init_db, m)?)?;
    m.add_function(wrap_pyfunction!(add_cas_file, m)?)?;
    m.add_function(wrap_pyfunction!(register_environment, m)?)?;
    m.add_function(wrap_pyfunction!(register_env_package, m)?)?;
    m.add_function(wrap_pyfunction!(get_env_packages, m)?)?;
    m.add_function(wrap_pyfunction!(clear_env_packages, m)?)?;
    m.add_function(wrap_pyfunction!(get_all_cas_files, m)?)?;
    m.add_function(wrap_pyfunction!(remove_cas_file, m)?)?;
    m.add_function(wrap_pyfunction!(calculate_hash, m)?)?;
    m.add_function(wrap_pyfunction!(get_cas_path, m)?)?;
    m.add_function(wrap_pyfunction!(add_to_cas, m)?)?;
    m.add_function(wrap_pyfunction!(verify_cas_file, m)?)?;
    m.add_function(wrap_pyfunction!(create_bundle, m)?)?;
    m.add_function(wrap_pyfunction!(extract_bundle, m)?)?;
    m.add_function(wrap_pyfunction!(inspect_bundle, m)?)?;
    m.add_function(wrap_pyfunction!(verify_bundle, m)?)?;
    Ok(())
}
