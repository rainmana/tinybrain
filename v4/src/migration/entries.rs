//! Extend a completed legacy session import with its original memory records.
use super::{Layout, Snapshot, columns, files, inventory, record, sessions};
use crate::{platform, store};
use anyhow::{Context, Result, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use helix_db::{Client, dsl::prelude::*};
use rusqlite::{Connection, Row, Rows, types::ValueRef};
use serde_json::{Value, json};
use std::path::Path;

const SELECT: &str =
    "SELECT * FROM main.memory_entries WHERE id COLLATE BINARY > ?1 ORDER BY id COLLATE BINARY";

struct Entry {
    id: String,
    session: String,
    fields: String,
    digest: String,
}

impl Entry {
    fn read(row: &Row<'_>, names: &[String]) -> Result<Self> {
        let fields = record::fields(row, names, "memory entry")?;
        let id: String = row
            .get("id")
            .context("memory entry ID must be UTF-8 text")?;
        let session: String = row
            .get("session_id")
            .context("memory entry session ID must be UTF-8 text")?;
        ensure!(
            !id.is_empty() && !session.is_empty(),
            "missing memory entry or session ID"
        );
        let bytes = match row.get_ref("content")? {
            ValueRef::Text(b) | ValueRef::Blob(b) => b,
            _ => anyhow::bail!("memory entry content must be SQLite text or blob"),
        };
        Ok(Self {
            id,
            session,
            fields,
            digest: store::sha256_hex(bytes),
        })
    }
}

fn batch(rows: &mut Rows<'_>, names: &[String]) -> Result<Vec<Entry>> {
    let mut entries = Vec::new();
    let mut bytes = 0;
    while entries.len() < record::BATCH && bytes < store::MAX_INLINE / 2 {
        let Some(row) = rows.next()? else { break };
        let entry = Entry::read(row, names)?;
        bytes += entry.fields.len();
        entries.push(entry);
    }
    Ok(entries)
}

fn preflight(db: &Connection, mut files: Option<&mut files::Files<'_>>) -> Result<()> {
    ensure!(
        columns(db, "memory_entries")?
            .iter()
            .all(|(name, c)| c.hidden == 0 && (c.primary_key == 0 || name == "id")),
        "entry import requires stored columns and a single primary key"
    );
    let orphans: i64 = db.query_row(
        "SELECT count(*) FROM main.memory_entries m WHERE NOT EXISTS
        (SELECT 1 FROM main.sessions s WHERE s.id COLLATE BINARY = m.session_id)",
        [],
        |r| r.get(0),
    )?;
    ensure!(
        orphans == 0,
        "{orphans} memory entries have no matching source session"
    );
    let mut stmt = db.prepare("SELECT * FROM main.memory_entries ORDER BY id COLLATE BINARY")?;
    let names = record::column_names(&stmt);
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        let entry = Entry::read(row, &names)?;
        if let Some(f) = files.as_deref_mut() {
            f.inspect_row(row, &entry.id)?;
        }
    }
    Ok(())
}

async fn checkpoint(client: &Client) -> Result<(String, i64)> {
    let result: Value = client
        .query(QueryRequest::read(
            read_batch()
                .var_as(
                    "header",
                    g().n_with_label("TinybrainEngagement").values(vec![
                        "id",
                        "entry_after",
                        "entry_count",
                    ]),
                )
                .var_as("total", g().n_with_label("LegacyMemoryEntry").count())
                .returning(["header", "total"]),
        ))
        .send()
        .await?;
    let header = one(&result["header"])?;
    let total = result["total"].as_i64().context("invalid entry count")?;
    match (
        header["entry_after"].as_str(),
        header["entry_count"].as_str(),
    ) {
        (None, None) if total == 0 => Ok((String::new(), 0)),
        (Some(after), Some(count))
            if !after.is_empty() && total > 0 && count.parse::<i64>()? == total =>
        {
            Ok((after.to_owned(), total))
        }
        _ => anyhow::bail!("entry count differs from checkpoint"),
    }
}

async fn append(
    client: &Client,
    db: &Connection,
    after: &str,
    mut count: i64,
    files: Option<&files::Files<'_>>,
) -> Result<()> {
    store::create_index(
        client,
        IndexSpec::node_unique_equality("LegacyMemoryEntry", "key"),
    )
    .await?;
    let mut stmt = db.prepare(SELECT)?;
    let names = record::column_names(&stmt);
    let mut rows = stmt.query([after])?;
    loop {
        let entries = batch(&mut rows, &names)?;
        let Some(last) = entries.last() else {
            return Ok(());
        };
        let mut write = write_batch();
        for (i, e) in entries.iter().enumerate() {
            let parent = format!("s{i}");
            let node = format!("n{i}");
            let key = store::sha256_hex(e.id.as_bytes());
            let mut props = vec![
                ("key", key.as_str()),
                ("legacy_fields", e.fields.as_str()),
                ("content_sha256", e.digest.as_str()),
            ];
            let manifest = files.map(|f| f.manifest(&e.id)).transpose()?.flatten();
            if let Some(ref list) = manifest {
                props.push(("attachments_v1", list));
            }
            write = write
                .var_as(&parent, sessions::session_node(&e.session))
                .var_as(&node, g().add_n("LegacyMemoryEntry", props))
                .var_as(
                    &format!("edge{i}"),
                    g().n(NodeRef::var(&parent))
                        .add_e(
                            "HAS_MEMORY_ENTRY",
                            NodeRef::var(&node),
                            Vec::<(&str, &str)>::new(),
                        )
                        .count(),
                );
        }
        count += entries.len() as i64;
        let result: Value = client
            .query(QueryRequest::write(
                write
                    .var_as(
                        "saved",
                        g().n_with_label("TinybrainEngagement")
                            .set_property("entry_after", last.id.as_str())
                            .set_property("entry_count", count.to_string())
                            .count(),
                    )
                    .returning(["saved"]),
            ))
            .send()
            .await?;
        ensure!(result["saved"] == 1, "entry checkpoint write failed");
        eprintln!("Committed {count} memory entries");
    }
}

async fn fetch<'a>(client: &Client, ids: impl Iterator<Item = &'a str>) -> Result<Value> {
    let mut read = read_batch();
    let mut returns = Vec::new();
    for (i, id) in ids.enumerate() {
        let node = format!("n{i}");
        let parent = format!("s{i}");
        let fields = format!("d{i}");
        let owner = format!("o{i}");
        let header = format!("h{i}");
        read = read
            .var_as(
                &node,
                g().n_with_label_where(
                    "LegacyMemoryEntry",
                    SourcePredicate::eq("key", store::sha256_hex(id.as_bytes())),
                ),
            )
            .var_as(
                &fields,
                g().n(NodeRef::var(&node)).values(vec![
                    "legacy_fields",
                    "content_sha256",
                    "attachments_v1",
                ]),
            )
            .var_as(
                &parent,
                g().n(NodeRef::var(&node))
                    .in_(Some("HAS_MEMORY_ENTRY"))
                    .has_label("Session"),
            )
            .var_as(&owner, g().n(NodeRef::var(&parent)).values(vec!["key"]))
            .var_as(
                &header,
                g().n(NodeRef::var(&parent))
                    .in_(Some("HAS_SESSION"))
                    .has_label("TinybrainEngagement")
                    .values(vec!["id", "session_import_v1"]),
            );
        returns.extend([fields, owner, header]);
    }
    Ok(client
        .query(QueryRequest::read(read.returning(returns)))
        .send()
        .await?)
}

fn one(values: &Value) -> Result<&Value> {
    match values.as_array().map(Vec::as_slice) {
        Some([item]) => Ok(item),
        _ => anyhow::bail!("memory entry or owner not found or ambiguous"),
    }
}

async fn verify(
    client: &Client,
    db: &Connection,
    engagement: &str,
    sha: &str,
    total: i64,
    files: Option<&files::Files<'_>>,
) -> Result<()> {
    let mut stmt = db.prepare(SELECT)?;
    let names = record::column_names(&stmt);
    let mut rows = stmt.query([""])?;
    let mut verified = 0;
    loop {
        let entries = batch(&mut rows, &names)?;
        if entries.is_empty() {
            break;
        }
        let result = fetch(client, entries.iter().map(|e| e.id.as_str())).await?;
        for (i, e) in entries.iter().enumerate() {
            let data = one(&result[format!("d{i}")])?;
            ensure!(
                data["legacy_fields"] == e.fields
                    && data["content_sha256"] == e.digest
                    && data.get("attachments_v1").and_then(Value::as_str)
                        == files
                            .map(|f| f.manifest(&e.id))
                            .transpose()?
                            .flatten()
                            .as_deref()
                    && one(&result[format!("o{i}")])?["key"]
                        == store::sha256_hex(e.session.as_bytes())
                    && one(&result[format!("h{i}")])?
                        == &json!({"id":engagement, "session_import_v1":sha}),
                "imported memory entry, content digest or session link differs from source"
            );
            verified += 1;
        }
    }
    ensure!(
        verified == total,
        "verified entry count differs from source"
    );
    Ok(())
}

pub(crate) async fn import(source: &Path, into: &Path, storage: Option<&Path>) -> Result<Value> {
    let snapshot = Snapshot::open(source)?;
    let inventory = inventory(&snapshot)?;
    let (sessions_total, total, mut files) = match &inventory.layout {
        Layout::V3 { tables, .. } => {
            ensure!(storage.is_none(), "--storage applies only to PocketBase");
            (tables["sessions"].rows, tables["memory_entries"].rows, None)
        }
        Layout::PocketBase { collections, .. } => {
            let storage = storage
                .map(Path::to_owned)
                .unwrap_or_else(|| platform::parent(source).join("storage"));
            let collection = &collections["memory_entries"];
            (
                collections["sessions"].rows,
                collection.rows,
                Some(files::Files::new(
                    collection,
                    storage,
                    snapshot.scratch.path(),
                )?),
            )
        }
    };
    let db = &snapshot.db;
    preflight(db, files.as_mut())?;
    let files = files.as_ref().filter(|f| f.count > 0);
    if let Some(f) = files {
        f.check_destination(source, into)?;
    }
    let binding = files.map(|f| f.binding()).transpose()?;
    snapshot.verify_source(source)?;
    let digest = &inventory.source_sha256;
    let guard = platform::lock_engagement(into, true)?;
    let root = platform::locked_root(&guard)?;
    let id = store::inspect_closed(&root).await?;
    let reader = Client::open_reader(store::disk(&root)).await?;
    let checked = async {
        let (_, count) = sessions::checkpoint(&reader, digest).await?;
        ensure!(count == sessions_total, "complete the session import first");
        sessions::verify(&reader, db, &id, count).await?;
        let saved = files::recorded_binding(&reader).await?;
        if saved.is_some() {
            ensure!(
                saved == binding,
                "attachment source differs from original import"
            );
        }
        Ok((checkpoint(&reader).await?, saved.is_some()))
    }
    .await;
    let ((after, existing), bound) = store::close_after(reader, checked).await?;
    let prefix: i64 = db.query_row(
        "SELECT count(*) FROM main.memory_entries WHERE id COLLATE BINARY <= ?1",
        [&after],
        |r| r.get(0),
    )?;
    ensure!(
        prefix == existing,
        "source prefix differs from entry checkpoint"
    );
    if let Some(f) = files {
        if !bound {
            ensure!(existing == 0, "missing attachment checkpoint");
            match root.join(files::ARTIFACTS).symlink_metadata() {
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
                Err(e) => return Err(e.into()),
                Ok(_) => anyhow::bail!("artifact directory exists before file import"),
            }
            let writer = Client::open(store::disk(&root)).await?;
            let result = files::bind(
                &writer,
                binding.as_deref().context("missing attachment binding")?,
            )
            .await;
            store::close_after(writer, result).await?;
        }
        f.install(&root)?;
    }
    if existing < total {
        let writer = Client::open(store::disk(&root)).await?;
        let result = append(&writer, db, &after, existing, files).await;
        store::close_after(writer, result).await?;
    }
    let reader = Client::open_reader(store::disk(&root)).await?;
    let result = async {
        ensure!(
            checkpoint(&reader).await?.1 == total,
            "incomplete entry import"
        );
        verify(&reader, db, &id, digest, total, files).await
    }
    .await;
    store::close_after(reader, result).await?;
    snapshot.verify_source(source)?;
    if let Some(f) = files {
        f.verify_sources()?;
    }
    let mut receipt = json!({"format":"tinybrain.memory-entry-import.v1","engagement_id":id,"source_sha256":digest,
        "already_committed":existing,"new_entries":total-existing,"verified_entries":total});
    if matches!(inventory.layout, Layout::PocketBase { .. }) {
        receipt["verified_attachments"] = json!(files.map_or(0, |f| f.count));
    }
    Ok(receipt)
}

pub(crate) async fn show(client: &Client, engagement: &str, id: &str) -> Result<Vec<u8>> {
    let result = fetch(client, std::iter::once(id)).await?;
    let data = one(&result["d0"])?;
    let fields: Value = serde_json::from_str(
        data["legacy_fields"]
            .as_str()
            .context("missing entry fields")?,
    )?;
    let session = fields["session_id"]
        .as_str()
        .context("missing entry session ID")?;
    let owner = one(&result["h0"])?;
    ensure!(
        fields["id"] == id
            && one(&result["o0"])?["key"] == store::sha256_hex(session.as_bytes())
            && owner["id"] == engagement,
        "memory entry identity or ownership mismatch"
    );
    let content = &fields["content"];
    let digest = if let Some(text) = content.as_str() {
        store::sha256_hex(text.as_bytes())
    } else {
        let encoded = content
            .get("sqlite_blob_base64")
            .or_else(|| content.get("sqlite_text_base64"))
            .and_then(Value::as_str)
            .context("invalid stored memory entry content")?;
        store::sha256_hex(&STANDARD.decode(encoded)?)
    };
    ensure!(
        data["content_sha256"] == digest,
        "memory entry content digest mismatch"
    );
    let mut entry = json!({"engagement_id":engagement,"memory_entry_id":id,"session_id":session,
        "source_sha256":owner["session_import_v1"],"content_sha256":digest,"legacy_fields":fields});
    if let Some(list) = data.get("attachments_v1") {
        entry["attachments"] =
            serde_json::from_str(list.as_str().context("invalid attachment manifest")?)?;
    }
    Ok(serde_json::to_vec(&entry)?)
}
