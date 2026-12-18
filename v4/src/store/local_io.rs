//! Preserve the operation and OS error without including private filenames.
use object_store::{Error, path::Path};
use std::io;

pub(super) fn area(path: &Path) -> &'static str {
    match path.as_ref().split('/').nth(1) {
        Some("manifest") => "the manifest",
        Some("wal") => "the write-ahead log",
        Some("compactions") => "compaction metadata",
        Some("compacted") => "a storage table",
        Some("fts") => "the text index",
        _ => "notebook data",
    }
}

pub(super) fn os_detail(source: &(dyn std::error::Error + 'static)) -> String {
    let mut cause = Some(source);
    while let Some(e) = cause {
        if let Some(io) = e.downcast_ref::<io::Error>() {
            let reason = io
                .raw_os_error()
                .map(io::Error::from_raw_os_error)
                .unwrap_or_else(|| io.kind().into());
            return format!(" ({reason})");
        }
        cause = e.source();
    }
    String::new()
}

pub(super) fn read_error(path: Option<&Path>, error: Error) -> Error {
    // Preserve the error class used by the engine's retry and conflict logic.
    match error {
        Error::Generic { source, .. } => {
            let area = path.map(area).unwrap_or("notebook data");
            let detail = os_detail(source.as_ref());
            Error::Generic {
                store: "TinyBrain",
                source: format!("local storage error reading {area}{detail}").into(),
            }
        }
        other => other,
    }
}
