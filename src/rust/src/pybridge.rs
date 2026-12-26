use std::path::Path;

use chrono::{Datelike, Timelike};
use pyo3::prelude::*;
use pyo3::types::{PyDateTime, PyDict, PyList, PyTuple, PyTzInfo};

use crate::consistency;
use crate::migration;
use crate::parser;
use crate::scanner;
use crate::scanner::MetaFilterValue;
use crate::types::{naive_timezone, YamlValue, ZettelData};

/// Convert YamlValue to a Python object.
fn yaml_value_to_py(py: Python<'_>, val: &YamlValue) -> PyResult<Py<PyAny>> {
    match val {
        YamlValue::Null => Ok(py.None()),
        YamlValue::Bool(b) => Ok(b.into_pyobject(py)?.to_owned().into_any().unbind()),
        YamlValue::Int(i) => Ok(i.into_pyobject(py)?.into_any().unbind()),
        YamlValue::Float(f) => Ok(f.into_pyobject(py)?.into_any().unbind()),
        YamlValue::String(s) => Ok(s.into_pyobject(py)?.into_any().unbind()),
        YamlValue::List(items) => {
            let py_items: Vec<Py<PyAny>> = items
                .iter()
                .map(|item| yaml_value_to_py(py, item))
                .collect::<PyResult<_>>()?;
            Ok(PyList::new(py, &py_items)?.into_any().unbind())
        }
        YamlValue::Dict(map) => {
            let dict = PyDict::new(py);
            for (key, val) in map {
                dict.set_item(key, yaml_value_to_py(py, val)?)?;
            }
            Ok(dict.into_any().unbind())
        }
        YamlValue::DateTime(dt) => {
            let (y, mo, d, h, mi, s, us, tz) = utc_fields(py, dt)?;
            let py_dt = PyDateTime::new(py, y, mo, d, h, mi, s, us, Some(&tz))?;
            Ok(py_dt.into_any().unbind())
        }
        YamlValue::CalendarDate(dt) => {
            let py_dt = py
                .import("buvis.pybase.zettel.naive_timezone")?
                .getattr("CalendarDate")?
                .call1(utc_fields(py, dt)?)?;
            Ok(py_dt.unbind())
        }
    }
}

type UtcFields<'py> = (i32, u8, u8, u8, u8, u8, u32, Bound<'py, PyTzInfo>);

/// UTC wall-clock fields (microsecond 0) of `dt` plus Python's `timezone.utc`.
fn utc_fields<'py>(
    py: Python<'py>,
    dt: &chrono::DateTime<chrono::FixedOffset>,
) -> PyResult<UtcFields<'py>> {
    let u = dt.with_timezone(&chrono::Utc);
    let tz = py
        .import("datetime")?
        .getattr("timezone")?
        .getattr("utc")?
        .cast_into()?;
    Ok((
        u.year(),
        u.month() as u8,
        u.day() as u8,
        u.hour() as u8,
        u.minute() as u8,
        u.second() as u8,
        0,
        tz,
    ))
}

/// Convert IndexMap<String, YamlValue> to Python dict (preserves insertion order).
fn map_to_pydict(
    py: Python<'_>,
    map: &indexmap::IndexMap<String, YamlValue>,
) -> PyResult<Py<PyDict>> {
    let dict = PyDict::new(py);
    for (key, val) in map {
        dict.set_item(key, yaml_value_to_py(py, val)?)?;
    }
    Ok(dict.unbind())
}

/// Convert error pairs to Python list of (path, message) tuples.
fn errors_to_pylist(py: Python<'_>, errors: &[(String, String)]) -> PyResult<Py<PyList>> {
    let items: Vec<Py<PyTuple>> = errors
        .iter()
        .map(|(path, msg)| Ok(PyTuple::new(py, [path.as_str(), msg.as_str()])?.unbind()))
        .collect::<PyResult<_>>()?;
    Ok(PyList::new(py, &items)?.unbind())
}

/// Convert sections to Python list of tuples.
fn sections_to_pylist(py: Python<'_>, sections: &[(String, String)]) -> PyResult<Py<PyList>> {
    let items: Vec<Py<PyTuple>> = sections
        .iter()
        .map(|(heading, content)| {
            Ok(PyTuple::new(py, [heading.as_str(), content.as_str()])?.unbind())
        })
        .collect::<PyResult<_>>()?;
    Ok(PyList::new(py, &items)?.unbind())
}

/// Convert ZettelData to a Python dict with metadata, reference, sections, file_path.
fn zettel_data_to_pydict(py: Python<'_>, data: &ZettelData) -> PyResult<Py<PyAny>> {
    let dict = PyDict::new(py);
    dict.set_item("metadata", map_to_pydict(py, &data.metadata)?)?;
    dict.set_item("reference", map_to_pydict(py, &data.reference)?)?;
    dict.set_item("sections", sections_to_pylist(py, &data.sections)?)?;
    dict.set_item("file_path", data.file_path.as_deref().unwrap_or(""))?;
    Ok(dict.into_any().unbind())
}

/// Check the formatted body and references before replacing a note.
#[pyfunction]
pub fn validate_reference(body: &str) -> PyResult<()> {
    parser::back_matter::extract_reference(body)
        .map(|_| ())
        .map_err(pyo3::exceptions::PyValueError::new_err)
}

/// Parse a single file with full fallback (filesystem date).
/// Returns a dict with metadata, reference, sections, file_path.
#[pyfunction]
pub fn parse_file(py: Python<'_>, path: &str) -> PyResult<Py<PyAny>> {
    let file_path = Path::new(path);
    let mut data =
        parser::parse_file_with_fallback(file_path, naive_timezone()).map_err(|e| match e {
            parser::ParseError::Read(msg) => pyo3::exceptions::PyIOError::new_err(msg),
            parser::ParseError::FrontMatter(msg) | parser::ParseError::BackMatter(msg) => {
                pyo3::exceptions::PyValueError::new_err(msg)
            }
        })?;

    apply_pipeline(&mut data);
    zettel_data_to_pydict(py, &data)
}

/// Bulk load all markdown files from a directory.
/// Returns (list_of_dicts, list_of_error_tuples).
#[pyfunction]
#[pyo3(signature = (directory, extensions=None))]
pub fn load_all(
    py: Python<'_>,
    directory: &str,
    extensions: Option<Vec<String>>,
) -> PyResult<Py<PyAny>> {
    let exts = extensions.unwrap_or_else(|| vec!["md".to_string()]);
    let (results, errors) =
        scanner::load_all(directory, &exts).map_err(pyo3::exceptions::PyRuntimeError::new_err)?;

    let py_list: Vec<Py<PyAny>> = results
        .iter()
        .map(|data| zettel_data_to_pydict(py, data))
        .collect::<PyResult<_>>()?;

    let py_errors = errors_to_pylist(py, &errors)?;
    Ok(PyTuple::new(
        py,
        &[
            PyList::new(py, &py_list)?.into_any().unbind(),
            py_errors.into_any(),
        ],
    )?
    .into_any()
    .unbind())
}

/// Bulk load with metadata eq filtering. Returns (matching_dicts, error_tuples).
#[pyfunction]
#[pyo3(signature = (directory, extensions=None, metadata_eq=None, cache_path=None))]
pub fn load_filtered(
    py: Python<'_>,
    directory: &str,
    extensions: Option<Vec<String>>,
    metadata_eq: Option<&Bound<'_, PyDict>>,
    cache_path: Option<&str>,
) -> PyResult<Py<PyAny>> {
    let exts = extensions.unwrap_or_else(|| vec!["md".to_string()]);

    let conditions = match metadata_eq {
        Some(dict) => pydict_to_conditions(py, dict)?,
        None => vec![],
    };

    if conditions.is_empty() {
        // No filter — fall back to load_all
        return load_all(py, directory, Some(exts));
    }

    let (results, errors) = if let Some(cp) = cache_path {
        scanner::load_cached(directory, &exts, &conditions, cp)
    } else {
        scanner::load_filtered(directory, &exts, &conditions)
    }
    .map_err(pyo3::exceptions::PyRuntimeError::new_err)?;

    let py_list: Vec<Py<PyAny>> = results
        .iter()
        .map(|data| zettel_data_to_pydict(py, data))
        .collect::<PyResult<_>>()?;

    let py_errors = errors_to_pylist(py, &errors)?;
    Ok(PyTuple::new(
        py,
        &[
            PyList::new(py, &py_list)?.into_any().unbind(),
            py_errors.into_any(),
        ],
    )?
    .into_any()
    .unbind())
}

/// Convert a Python dict of {str: value} to Rust filter conditions.
fn pydict_to_conditions(
    _py: Python<'_>,
    dict: &Bound<'_, PyDict>,
) -> PyResult<Vec<(String, MetaFilterValue)>> {
    let mut conditions = Vec::new();
    for (key, value) in dict.iter() {
        let key_str: String = key.extract()?;
        let filter_val = if let Ok(b) = value.extract::<bool>() {
            MetaFilterValue::Bool(b)
        } else if let Ok(i) = value.extract::<i64>() {
            MetaFilterValue::Int(i)
        } else if let Ok(s) = value.extract::<String>() {
            MetaFilterValue::Str(s)
        } else {
            return Err(pyo3::exceptions::PyTypeError::new_err(format!(
                "Unsupported filter value type for key '{}'",
                key_str
            )));
        };
        conditions.push((key_str, filter_val));
    }
    Ok(conditions)
}

/// Full-text search across a directory. Returns (matching_zettels, error_tuples).
#[pyfunction]
#[pyo3(signature = (directory, query, extensions=None))]
pub fn search(
    py: Python<'_>,
    directory: &str,
    query: &str,
    extensions: Option<Vec<String>>,
) -> PyResult<Py<PyAny>> {
    let exts = extensions.unwrap_or_else(|| vec!["md".to_string()]);
    let (results, errors) = scanner::search(directory, query, &exts)
        .map_err(pyo3::exceptions::PyRuntimeError::new_err)?;

    let py_list: Vec<Py<PyAny>> = results
        .iter()
        .map(|data| zettel_data_to_pydict(py, data))
        .collect::<PyResult<_>>()?;

    let py_errors = errors_to_pylist(py, &errors)?;
    Ok(PyTuple::new(
        py,
        &[
            PyList::new(py, &py_list)?.into_any().unbind(),
            py_errors.into_any(),
        ],
    )?
    .into_any()
    .unbind())
}

/// Background cache refresh: walk directory, update cache, write stale marker if changed.
/// Returns summary string (empty if no changes).
#[pyfunction]
#[pyo3(signature = (directory, cache_path, extensions=None))]
pub fn refresh_cache(
    directory: &str,
    cache_path: &str,
    extensions: Option<Vec<String>>,
) -> PyResult<String> {
    let exts = extensions.unwrap_or_else(|| vec!["md".to_string()]);
    scanner::refresh_cache(directory, &exts, cache_path)
        .map_err(pyo3::exceptions::PyRuntimeError::new_err)
}

/// Set the IANA zone used to read naive (offset-less) dates.
/// Raises ValueError for an unknown zone name.
#[pyfunction]
pub fn set_naive_timezone(name: &str) -> PyResult<()> {
    crate::types::set_naive_timezone(name).map_err(pyo3::exceptions::PyValueError::new_err)
}

/// Apply the full zettel processing pipeline.
fn apply_pipeline(data: &mut ZettelData) {
    let is_project = data
        .metadata
        .get("type")
        .and_then(|v| v.as_str())
        .map(|t| t == "project" || t == "loop")
        .unwrap_or(false);

    consistency::ensure_consistency(data);
    if is_project {
        consistency::ensure_project_consistency(data);
    }

    if is_project {
        migration::migrate_project(data);
    } else {
        migration::migrate(data);
    }

    consistency::ensure_consistency(data);
    if is_project {
        consistency::ensure_project_consistency(data);
    }
}
