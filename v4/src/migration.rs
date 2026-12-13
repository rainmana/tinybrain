//! Read-only access to source databases for legacy inspection and migration.
pub(crate) mod entries;
pub(crate) mod files;
mod pocketbase;
mod record;
pub(crate) mod relationships;
mod session_children;
pub(crate) mod session_records;
pub(crate) mod sessions;
pub(crate) mod snapshots;
pub(crate) mod tasks;
use crate::platform;
use anyhow::{Context, Result, ensure};
use rusqlite::{Connection, OpenFlags, config::DbConfig};
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs::{self, File},
    io::{self, Read, Seek, Write},
    path::Path,
};

const V3_SCHEMA: &str = include_str!("../../internal/database/schema.sql");

#[derive(Serialize)]
pub(crate) struct Inventory {
    source_sha256: String,
    source_bytes: u64,
    #[serde(flatten)]
    layout: Layout,
    missing_parents: Vec<MissingParent>,
    cross_session_relationships: i64,
}

#[derive(Serialize)]
#[serde(tag = "report_format")]
enum Layout {
    #[serde(rename = "tinybrain.v3-sqlite-inventory.v1")]
    V3 {
        tables: BTreeMap<String, Table>,
        other_objects: BTreeMap<String, String>,
    },
    #[serde(rename = "tinybrain.v2-pocketbase-inventory.v1")]
    PocketBase {
        collections: BTreeMap<String, pocketbase::Collection>,
        other_collections: BTreeMap<String, String>,
        other_objects: BTreeMap<String, String>,
    },
}

impl Layout {
    fn relationship_columns(&self) -> (&'static str, &'static str) {
        match self {
            Self::V3 { .. } => ("source_entry_id", "target_entry_id"),
            Self::PocketBase { .. } => ("source_id", "target_id"),
        }
    }

    fn rows(&self, table: &str) -> i64 {
        match self {
            Self::V3 { tables, .. } => tables[table].rows,
            Self::PocketBase { collections, .. } => collections[table].rows,
        }
    }
}

#[derive(Serialize)]
struct Table {
    rows: i64,
    extra_columns: Vec<String>,
}

#[derive(Serialize)]
struct MissingParent {
    table: String,
    column: String,
    parent_table: String,
    parent_column: String,
    rows: i64,
}

fn check_sidecars(path: &Path) -> Result<()> {
    for suffix in ["-wal", "-shm", "-journal"] {
        let mut sidecar = path.as_os_str().to_owned();
        sidecar.push(suffix);
        match fs::symlink_metadata(sidecar) {
            Ok(_) => anyhow::bail!(
                "SQLite {suffix} sidecar present. Close the legacy application or supply a consistent standalone SQLite backup."
            ),
            Err(e) if e.kind() == io::ErrorKind::NotFound => (),
            Err(e) => return Err(e).context("checking SQLite sidecars"),
        }
    }
    Ok(())
}

pub(crate) fn copy_and_hash(source: File, mut destination: impl Write) -> Result<(u64, String)> {
    let length = source.metadata()?.len();
    let result = stream_and_hash(source.take(length.saturating_add(1)), &mut destination)?;
    ensure!(
        result.0 == length,
        "legacy source changed during inspection"
    );
    Ok(result)
}

pub(crate) fn stream_and_hash(
    mut source: impl Read,
    mut destination: impl Write,
) -> Result<(u64, String)> {
    let mut digest = Sha256::new();
    let mut bytes = 0;
    let mut buffer = [0u8; 65536];
    loop {
        let n = source.read(&mut buffer)?;
        if n == 0 {
            break;
        }
        destination.write_all(&buffer[..n])?;
        digest.update(&buffer[..n]);
        bytes += n as u64;
    }
    let hash = digest
        .finalize()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect();
    Ok((bytes, hash))
}

fn objects(db: &Connection) -> Result<BTreeMap<String, String>> {
    let mut stmt = db.prepare("PRAGMA main.table_list")?;
    let objects: BTreeMap<String, String> = stmt
        .query_map([], |row| Ok((row.get(1)?, row.get(2)?)))?
        .collect::<rusqlite::Result<_>>()?;
    Ok(objects)
}

#[derive(PartialEq, Eq)]
struct Column {
    declared_type: String,
    not_null: bool,
    primary_key: i64,
    hidden: i64,
}

// SQL identifiers come from the embedded v3 schema or the known v2 collection layout.
// Extra objects and columns from the input only appear as data in the report.
fn columns(db: &Connection, table: &str) -> Result<BTreeMap<String, Column>> {
    let mut stmt = db.prepare(&format!("PRAGMA main.table_xinfo(\"{table}\")"))?;
    Ok(stmt
        .query_map([], |row| {
            Ok((
                row.get(1)?,
                Column {
                    declared_type: row.get(2)?,
                    not_null: row.get(3)?,
                    primary_key: row.get(5)?,
                    hidden: row.get(6)?,
                },
            ))
        })?
        .collect::<rusqlite::Result<_>>()?)
}

struct Snapshot {
    // Drop SQLite before removing the private directory (including on Windows).
    db: Connection,
    scratch: platform::Stage,
    source_bytes: u64,
    source_sha256: String,
}

impl Snapshot {
    fn open(source: &Path) -> Result<Self> {
        check_sidecars(source)?;
        let mut input = platform::regular(source).context("opening legacy database")?;
        let mut header = [0; 16];
        input
            .read_exact(&mut header)
            .context("missing SQLite header")?;
        ensure!(&header == b"SQLite format 3\0", "unrecognized SQLite file");
        input.rewind()?;

        // SQLite only gets the private copy. Even reader-side WAL bookkeeping
        // cannot create a file beside the user's original.
        let scratch = platform::stage(&std::env::temp_dir(), ".tinybrain-inspect-")?;
        let path = scratch.path().join("snapshot.db");
        let (source_bytes, source_sha256) = copy_and_hash(input, File::create_new(&path)?)?;
        check_sidecars(source)?;
        let db = Connection::open_with_flags(&path, OpenFlags::SQLITE_OPEN_READ_ONLY)?;
        db.set_db_config(DbConfig::SQLITE_DBCONFIG_TRUSTED_SCHEMA, false)?;
        db.set_db_config(DbConfig::SQLITE_DBCONFIG_DEFENSIVE, true)?;
        db.execute_batch("PRAGMA query_only=ON; PRAGMA temp_store=MEMORY;")?;
        Ok(Self {
            db,
            scratch,
            source_bytes,
            source_sha256,
        })
    }

    fn verify_source(&self, source: &Path) -> Result<()> {
        let (bytes, hash) = copy_and_hash(platform::regular(source)?, io::sink())?;
        check_sidecars(source)?;
        ensure!(
            bytes == self.source_bytes && hash == self.source_sha256,
            "legacy source changed during inspection"
        );
        Ok(())
    }
}

pub(crate) fn inspect(source: &Path) -> Result<Inventory> {
    let snapshot = Snapshot::open(source)?;
    let inventory = inventory(&snapshot)?;
    snapshot.verify_source(source)?;
    Ok(inventory)
}

fn inventory(snapshot: &Snapshot) -> Result<Inventory> {
    let db = &snapshot.db;
    let mut other_objects = objects(db)?;
    other_objects.remove("sqlite_schema");
    let (layout, mut missing_parents) = if other_objects.contains_key("_collections") {
        pocketbase::inventory(db, other_objects)?
    } else {
        v3_inventory(db, other_objects)?
    };
    for key in &mut missing_parents {
        let sql = format!(
            "SELECT count(*) FROM main.\"{}\" c WHERE c.\"{}\" IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM main.\"{}\" p WHERE p.\"{}\" COLLATE BINARY = c.\"{}\")",
            key.table, key.column, key.parent_table, key.parent_column, key.column
        );
        key.rows = db.query_row(&sql, [], |r| r.get(0))?;
    }
    missing_parents.retain(|key| key.rows > 0);
    let (source_id, target_id) = layout.relationship_columns();
    let cross_session_relationships = db.query_row(
        &format!(
            "SELECT count(*) FROM main.relationships r
         JOIN main.memory_entries a ON a.id COLLATE BINARY = r.{source_id}
         JOIN main.memory_entries b ON b.id COLLATE BINARY = r.{target_id}
         WHERE a.session_id COLLATE BINARY <> b.session_id"
        ),
        [],
        |r| r.get(0),
    )?;
    Ok(Inventory {
        source_sha256: snapshot.source_sha256.clone(),
        source_bytes: snapshot.source_bytes,
        layout,
        missing_parents,
        cross_session_relationships,
    })
}

fn v3_inventory(
    db: &Connection,
    mut other_objects: BTreeMap<String, String>,
) -> Result<(Layout, Vec<MissingParent>)> {
    let reference = Connection::open_in_memory()?;
    reference.execute_batch(V3_SCHEMA)?;
    let mut tables = BTreeMap::new();
    let mut missing_parents = Vec::new();
    for (table, kind) in objects(&reference)? {
        if table == "sqlite_schema" || kind != "table" {
            continue;
        }
        ensure!(
            other_objects.remove(&table).as_deref() == Some("table"),
            "unrecognized v3 schema: missing ordinary table {table}"
        );
        let mut actual = columns(db, &table)?;
        for (name, expected) in columns(&reference, &table)? {
            ensure!(
                actual.remove(&name).as_ref() == Some(&expected),
                "unrecognized v3 column {table}.{name}"
            );
        }
        let rows = db.query_row(&format!("SELECT count(*) FROM main.\"{table}\""), [], |r| {
            r.get(0)
        })?;
        tables.insert(
            table.clone(),
            Table {
                rows,
                extra_columns: actual.into_keys().collect(),
            },
        );

        let mut stmt = reference.prepare(&format!("PRAGMA main.foreign_key_list(\"{table}\")"))?;
        let keys = stmt.query_map([], |r| {
            Ok((
                r.get::<_, String>(2)?,
                r.get::<_, String>(3)?,
                r.get::<_, String>(4)?,
            ))
        })?;
        for key in keys {
            let (parent, column, parent_column) = key?;
            // Validate every table before querying references, including forward references.
            missing_parents.push(MissingParent {
                table: table.clone(),
                column,
                parent_table: parent,
                parent_column,
                rows: 0,
            });
        }
    }
    Ok((
        Layout::V3 {
            tables,
            other_objects,
        },
        missing_parents,
    ))
}
