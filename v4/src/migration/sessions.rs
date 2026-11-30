//! Resume a session import from a byte-identical source into its own Helix engagement.
use super::{Snapshot, columns, inventory};
use crate::{platform, store};
use anyhow::{Context, Result, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use helix_db::{Client, dsl::prelude::*};
use rusqlite::{Connection, Rows, types::ValueRef};
use serde::Deserialize;
use serde_json::{Map, Value, json};
use std::path::Path;

// Bound both the size of one retained record and the payload per transaction.
const BATCH: usize = 16;

struct Session {
    id: String,
    fields: String,
}

fn next_record(rows: &mut Rows<'_>, names: &[String]) -> Result<Option<Session>> {
    let Some(row) = rows.next()? else {
        return Ok(None);
    };
    let id: String = row
        .get("id")
        .context("legacy session ID must be UTF-8 text")?;
    ensure!(!id.is_empty(), "missing legacy session ID");
    let mut record = Map::new();
    let mut bytes = 0;
    for (i, name) in names.iter().enumerate() {
        let raw = row.get_ref(i)?;
        bytes += name.len()
            + match raw {
                ValueRef::Text(s) | ValueRef::Blob(s) => s.len(),
                _ => 8,
            };
        ensure!(
            bytes <= store::MAX_INLINE,
            "legacy session exceeds the 1 MiB record limit"
        );
        let value = match raw {
            ValueRef::Null => Value::Null,
            ValueRef::Integer(n) => json!(n),
            ValueRef::Real(n) => json!({"sqlite_real_bits": format!("{:016x}", n.to_bits())}),
            ValueRef::Blob(b) => json!({"sqlite_blob_base64": STANDARD.encode(b)}),
            ValueRef::Text(b) => match std::str::from_utf8(b) {
                Ok(text) => json!(text),
                Err(_) => json!({"sqlite_text_base64": STANDARD.encode(b)}),
            },
        };
        record.insert(name.clone(), value);
    }
    let fields = serde_json::to_string(&record)?;
    ensure!(
        fields.len() <= store::MAX_INLINE,
        "legacy session exceeds the 1 MiB record limit"
    );
    Ok(Some(Session { id, fields }))
}

const SELECT: &str =
    "SELECT * FROM main.sessions WHERE id COLLATE BINARY > ?1 ORDER BY id COLLATE BINARY";
fn column_names(stmt: &rusqlite::Statement<'_>) -> Vec<String> {
    stmt.column_names().map(str::to_owned).collect()
}

fn next_batch(rows: &mut Rows<'_>, names: &[String]) -> Result<Vec<Session>> {
    let mut records = Vec::new();
    let mut bytes = 0;
    while records.len() < BATCH && bytes < store::MAX_INLINE / 2 {
        let Some(record) = next_record(rows, names)? else {
            break;
        };
        bytes += record.fields.len();
        records.push(record);
    }
    Ok(records)
}

fn session_node(id: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n_with_label_where(
        "Session",
        SourcePredicate::eq("key", store::sha256_hex(id.as_bytes())),
    )
}

fn protect_source(source: &Path, into: &Path) -> Result<()> {
    let name = into.file_name().context("select a destination directory")?;
    if platform::parent(source).canonicalize()? == platform::parent(into).canonicalize()? {
        for suffix in ["", "-wal", "-shm", "-journal"] {
            let mut reserved = source
                .file_name()
                .context("missing source filename")?
                .to_owned();
            reserved.push(suffix);
            ensure!(
                !reserved
                    .as_encoded_bytes()
                    .eq_ignore_ascii_case(name.as_encoded_bytes()),
                "destination conflicts with the SQLite source or its sidecars"
            );
        }
    }
    Ok(())
}

#[derive(Deserialize)]
struct Checkpoint {
    #[serde(rename = "session_import_v1")]
    source: String,
    #[serde(rename = "session_after")]
    after: String,
    #[serde(rename = "session_count")]
    count: String,
}

async fn checkpoint(client: &Client, digest: &str) -> Result<(String, i64)> {
    let result: Value = client
        .query(QueryRequest::read(
            read_batch()
                .var_as(
                    "header",
                    g().n_with_label("TinybrainEngagement").values(vec![
                        "session_import_v1",
                        "session_after",
                        "session_count",
                    ]),
                )
                .var_as("sessions", g().n_with_label("Session").count())
                .returning(["header", "sessions"]),
        ))
        .send()
        .await?;
    let [header]: [Checkpoint; 1] = serde_json::from_value(result["header"].clone())
        .context("destination is not a session import")?;
    ensure!(
        header.source == digest,
        "source digest differs from the original import"
    );
    let count: i64 = header
        .count
        .parse()
        .context("invalid session import checkpoint")?;
    ensure!(
        result["sessions"] == count && (count == 0) == header.after.is_empty(),
        "session count differs from checkpoint"
    );
    Ok((header.after, count))
}

async fn write_sessions(
    client: &Client,
    db: &Connection,
    after: &str,
    mut count: i64,
) -> Result<i64> {
    let mut stmt = db.prepare(SELECT)?;
    let names = column_names(&stmt);
    let mut rows = stmt.query([after])?;
    loop {
        let records = next_batch(&mut rows, &names)?;
        let Some(last) = records.last() else {
            return Ok(count);
        };
        let mut batch = write_batch().var_as("engagement", g().n_with_label("TinybrainEngagement"));
        for (i, record) in records.iter().enumerate() {
            let alias = format!("s{i}");
            batch = batch
                .var_as(
                    &alias,
                    g().add_n(
                        "Session",
                        vec![
                            ("key", store::sha256_hex(record.id.as_bytes()).as_str()),
                            ("legacy_fields", record.fields.as_str()),
                        ],
                    ),
                )
                .var_as(
                    &format!("e{i}"),
                    g().n(NodeRef::var("engagement"))
                        .add_e(
                            "HAS_SESSION",
                            NodeRef::var(&alias),
                            Vec::<(&str, &str)>::new(),
                        )
                        .count(),
                );
        }
        count += records.len() as i64;
        let write = batch
            .var_as(
                "checkpoint",
                g().n(NodeRef::var("engagement"))
                    .set_property("session_after", last.id.as_str())
                    .set_property("session_count", count.to_string())
                    .count(),
            )
            .returning(["checkpoint"]);
        let result: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(result["checkpoint"] == 1, "session checkpoint write failed");
        eprintln!("Committed {count} sessions");
    }
}

// Reopen the destination read-only and compare each source record and its owning edge.
async fn verify(client: &Client, db: &Connection, engagement: &str, total: i64) -> Result<()> {
    let mut stmt = db.prepare(SELECT)?;
    let names = column_names(&stmt);
    let mut rows = stmt.query([""])?;
    let mut verified = 0_i64;
    loop {
        let records = next_batch(&mut rows, &names)?;
        if records.is_empty() {
            break;
        }
        let mut batch = read_batch();
        let mut returns = Vec::new();
        for (i, record) in records.iter().enumerate() {
            let node = format!("s{i}");
            let data = format!("d{i}");
            let owner = format!("o{i}");
            batch = batch
                .var_as(&node, session_node(&record.id))
                .var_as(
                    &data,
                    g().n(NodeRef::var(&node)).values(vec!["legacy_fields"]),
                )
                .var_as(
                    &owner,
                    g().n(NodeRef::var(&node))
                        .in_(Some("HAS_SESSION"))
                        .has_label("TinybrainEngagement")
                        .values(vec!["id"]),
                );
            returns.extend([data, owner]);
        }
        let result: Value = client
            .query(QueryRequest::read(batch.returning(returns)))
            .send()
            .await?;
        for (i, record) in records.iter().enumerate() {
            ensure!(
                result[format!("d{i}")] == json!([{"legacy_fields":record.fields}])
                    && result[format!("o{i}")] == json!([{"id":engagement}]),
                "imported session or ownership edge differs from source"
            );
            verified += 1;
        }
    }
    ensure!(
        verified == total,
        "verified session count differs from source"
    );
    Ok(())
}

pub(crate) async fn import(source: &Path, into: &Path, resume: bool) -> Result<Value> {
    protect_source(source, into)?;
    let snapshot = Snapshot::open(source)?;
    let report = inventory(&snapshot)?;
    let db = &snapshot.db;
    ensure!(
        columns(db, "sessions")?
            .iter()
            .all(|(n, c)| c.hidden == 0 && (c.primary_key == 0 || n == "id")),
        "session import requires stored columns and a single primary key"
    );
    // Reject a permanently unmappable row before publishing a destination.
    let total = {
        let mut stmt = db.prepare("SELECT * FROM main.sessions ORDER BY id COLLATE BINARY")?;
        let names = column_names(&stmt);
        let mut rows = stmt.query([])?;
        let mut count = 0_i64;
        while next_record(&mut rows, &names)?.is_some() {
            count += 1;
        }
        count
    };
    let sha = &report.source_sha256;
    snapshot.verify_source(source)?;
    let initialized = if resume {
        None
    } else {
        Some(store::init_with_source(into, Some(sha)).await?)
    };
    let guard = platform::lock_engagement(into, true)?;
    let root = platform::locked_root(&guard)?;
    let id = store::inspect_closed(&root).await?;
    ensure!(
        initialized.is_none_or(|init| init["engagement_id"] == id),
        "engagement identity changed"
    );
    let reader = Client::open_reader(store::disk(&root)).await?;
    let saved = checkpoint(&reader, sha).await;
    let (after, existing) = store::close_after(reader, saved).await?;
    let prefix: i64 = db.query_row(
        "SELECT count(*) FROM main.sessions WHERE id COLLATE BINARY <= ?1",
        [&after],
        |r| r.get(0),
    )?;
    ensure!(prefix == existing, "source prefix differs from checkpoint");
    if existing < total {
        let writer = Client::open(store::disk(&root)).await?;
        let result = write_sessions(&writer, db, &after, existing).await;
        ensure!(
            store::close_after(writer, result).await? == total,
            "incomplete session import"
        );
    }
    let reader = Client::open_reader(store::disk(&root)).await?;
    let result = async {
        ensure!(
            checkpoint(&reader, sha).await?.1 == total,
            "incomplete session checkpoint"
        );
        verify(&reader, db, &id, total).await
    }
    .await;
    store::close_after(reader, result).await?;
    snapshot.verify_source(source)?;
    Ok(
        json!({"format":"tinybrain.session-import.v1","engagement_id":id,"source_sha256":sha,
        "already_committed":existing,"new_sessions":total-existing,"verified_sessions":total}),
    )
}

pub(crate) async fn show(client: &Client, engagement: &str, id: &str) -> Result<Vec<u8>> {
    let result: Value = client
        .query(QueryRequest::read(
            read_batch()
                .var_as("session", session_node(id))
                .var_as(
                    "data",
                    g().n(NodeRef::var("session")).values(vec!["legacy_fields"]),
                )
                .var_as(
                    "owner",
                    g().n(NodeRef::var("session"))
                        .in_(Some("HAS_SESSION"))
                        .has_label("TinybrainEngagement")
                        .values(vec!["id", "session_import_v1"]),
                )
                .returning(["data", "owner"]),
        ))
        .send()
        .await?;
    let [record]: [Value; 1] =
        serde_json::from_value(result["data"].clone()).context("session not found or ambiguous")?;
    let [owner]: [Value; 1] =
        serde_json::from_value(result["owner"].clone()).context("invalid session ownership")?;
    ensure!(owner["id"] == engagement, "session ownership mismatch");
    let fields: Value = serde_json::from_str(
        record["legacy_fields"]
            .as_str()
            .context("missing session fields")?,
    )?;
    ensure!(fields["id"] == id, "legacy session ID mismatch");
    Ok(serde_json::to_vec(
        &json!({"engagement_id":engagement,"session_id":id,"source_sha256":owner["session_import_v1"],"legacy_fields":fields}),
    )?)
}
