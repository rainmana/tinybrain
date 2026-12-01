//! Collection layout from ff724f1's v2.0/internal/database/collections.go.
use super::{Column, Layout, MissingParent, columns};
use anyhow::{Context, Result, ensure};
use rusqlite::Connection;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};

struct ExpectedCollection {
    name: &'static str,
    text: &'static [&'static str],
    number: &'static [&'static str],
    json: &'static [&'static str],
}

const COLLECTIONS: &[ExpectedCollection] = &[
    ExpectedCollection {
        name: "sessions",
        text: &["name", "task_type", "status", "description"],
        number: &[],
        json: &["metadata"],
    },
    ExpectedCollection {
        name: "memory_entries",
        text: &[
            "session_id",
            "title",
            "content",
            "category",
            "source",
            "content_type",
        ],
        number: &["priority", "confidence"],
        json: &["tags"],
    },
    ExpectedCollection {
        name: "relationships",
        text: &["source_id", "target_id", "type", "description"],
        number: &["strength"],
        json: &[],
    },
    ExpectedCollection {
        name: "context_snapshots",
        text: &["session_id", "name", "description"],
        number: &[],
        json: &["context_data"],
    },
    ExpectedCollection {
        name: "task_progress",
        text: &["session_id", "task_name", "stage", "status", "notes"],
        number: &["progress_percentage"],
        json: &[],
    },
];

#[derive(Serialize)]
pub(super) struct Collection {
    pub(super) id: String,
    pub(super) rows: i64,
    #[serde(skip)]
    pub(super) file_fields: BTreeMap<String, usize>,
    extra_fields: BTreeMap<String, String>,
    unregistered_columns: Vec<String>,
}

#[derive(Deserialize)]
struct Field {
    name: String,
    #[serde(rename = "type")]
    kind: String,
    #[serde(default)]
    options: serde_json::Value,
}

fn take_column(
    actual: &mut BTreeMap<String, Column>,
    table: &str,
    name: &str,
    sql_type: &str,
    not_null: bool,
) -> Result<()> {
    ensure!(
        actual
            .remove(name)
            .is_some_and(|c| c.declared_type.eq_ignore_ascii_case(sql_type)
                && c.primary_key == i64::from(name == "id")
                && c.hidden == 0
                && c.not_null == not_null),
        "unrecognized PocketBase column {table}.{name}"
    );
    Ok(())
}

fn inspect_collection(
    db: &Connection,
    expected: &ExpectedCollection,
    id: String,
) -> Result<Collection> {
    let table = expected.name;
    let schema: String = db.query_row(
        "SELECT CAST(schema AS TEXT) FROM main._collections WHERE id = ?1 COLLATE BINARY AND name = ?2 COLLATE BINARY AND type = 'base' AND system = 0",
        [id.as_str(), table], |row| row.get(0),
    ).with_context(|| format!("expected PocketBase base collection {table}"))?;
    let fields: Vec<Field> = serde_json::from_str(&schema)
        .with_context(|| format!("invalid PocketBase field metadata for {table}"))?;
    let mut metadata = BTreeMap::new();
    let mut file_fields = BTreeMap::new();
    for field in fields {
        if field.kind == "file" {
            let max = field.options["maxSelect"]
                .as_u64()
                .and_then(|n| usize::try_from(n).ok())
                .unwrap_or(0);
            file_fields.insert(field.name.clone(), max);
        }
        ensure!(
            !field.name.is_empty()
                && !field.kind.is_empty()
                && metadata.insert(field.name, field.kind).is_none(),
            "invalid or duplicate PocketBase field in {table}"
        );
    }
    let mut actual = columns(db, table)?;
    for name in ["id", "created", "updated"] {
        take_column(&mut actual, table, name, "TEXT", true)?;
    }
    for (names, kind, sql_type) in [
        (expected.text, "text", "TEXT"),
        (expected.number, "number", "NUMERIC"),
        (expected.json, "json", "JSON"),
    ] {
        for &name in names {
            ensure!(
                metadata.remove(name).as_deref() == Some(kind),
                "unrecognized PocketBase field {table}.{name}"
            );
            take_column(&mut actual, table, name, sql_type, kind != "json")?;
        }
    }
    ensure!(
        actual.values().all(|c| c.primary_key == 0),
        "unexpected PocketBase primary key in {table}"
    );
    for name in metadata.keys() {
        ensure!(
            actual.remove(name).is_some(),
            "missing column for additional PocketBase field in {table}"
        );
    }
    let rows = db.query_row(&format!("SELECT count(*) FROM main.\"{table}\""), [], |r| {
        r.get(0)
    })?;
    Ok(Collection {
        id,
        rows,
        extra_fields: metadata,
        file_fields,
        unregistered_columns: actual.into_keys().collect(),
    })
}

pub(super) fn inventory(
    db: &Connection,
    mut other_objects: BTreeMap<String, String>,
) -> Result<(Layout, Vec<MissingParent>)> {
    ensure!(
        other_objects.remove("_collections").as_deref() == Some("table"),
        "unrecognized PocketBase metadata table"
    );
    let mut catalog = columns(db, "_collections")?;
    for (name, kind) in [
        ("id", "TEXT"),
        ("name", "TEXT"),
        ("system", "BOOLEAN"),
        ("type", "TEXT"),
        ("schema", "JSON"),
    ] {
        take_column(&mut catalog, "_collections", name, kind, true)?;
    }
    let mut stmt = db.prepare("SELECT name, type, id FROM main._collections")?;
    let entries = stmt.query_map([], |r| {
        Ok((
            r.get::<_, String>(0)?,
            r.get::<_, String>(1)?,
            r.get::<_, String>(2)?,
        ))
    })?;
    let mut other_collections = BTreeMap::new();
    let mut ids = BTreeSet::new();
    for entry in entries {
        let (name, kind, id) = entry?;
        ensure!(
            !id.is_empty()
                && ids.insert(id.clone())
                && other_collections.insert(name, (kind, id)).is_none(),
            "duplicate or missing PocketBase collection identity"
        );
    }
    let mut collections = BTreeMap::new();
    for expected in COLLECTIONS {
        let name = expected.name;
        let (kind, id) = other_collections.remove(name).with_context(|| {
            format!("unrecognized PocketBase layout: missing collection {name}")
        })?;
        ensure!(
            kind == "base" && other_objects.remove(name).as_deref() == Some("table"),
            "expected ordinary PocketBase base collection {name}"
        );
        collections.insert(name.to_owned(), inspect_collection(db, expected, id)?);
    }
    // v2 stored these links as text. SQLite foreign_key_list does not describe them.
    let references = [
        ("context_snapshots", "session_id", "sessions"),
        ("memory_entries", "session_id", "sessions"),
        ("relationships", "source_id", "memory_entries"),
        ("relationships", "target_id", "memory_entries"),
        ("task_progress", "session_id", "sessions"),
    ]
    .map(|(table, column, parent)| MissingParent {
        table: table.into(),
        column: column.into(),
        parent_table: parent.into(),
        parent_column: "id".into(),
        rows: 0,
    });
    let other_collections = other_collections
        .into_iter()
        .map(|(name, (kind, _))| (name, kind))
        .collect();
    Ok((
        Layout::PocketBase {
            collections,
            other_collections,
            other_objects,
        },
        Vec::from(references),
    ))
}
