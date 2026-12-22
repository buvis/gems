use pyo3::prelude::*;

pub mod consistency;
pub mod migration;
pub mod parser;
pub mod pybridge;
pub mod scanner;
pub mod types;

#[cfg(test)]
mod scanner_tests;

/// Python module: buvis.pybase.zettel._core
#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(pybridge::parse_file, m)?)?;
    m.add_function(wrap_pyfunction!(pybridge::validate_reference, m)?)?;
    m.add_function(wrap_pyfunction!(pybridge::load_all, m)?)?;
    m.add_function(wrap_pyfunction!(pybridge::load_filtered, m)?)?;
    m.add_function(wrap_pyfunction!(pybridge::search, m)?)?;
    m.add_function(wrap_pyfunction!(pybridge::refresh_cache, m)?)?;
    m.add_function(wrap_pyfunction!(pybridge::set_naive_timezone, m)?)?;
    Ok(())
}
