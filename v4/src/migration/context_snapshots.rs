//! Import the original context snapshot rows into their owning Helix sessions.
use super::{
    Layout, Snapshot, columns, inventory, record, session_children::SessionChildren, sessions,
};
use crate::{platform, store};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use rusqlite::{Connection, Rows};
use serde_json::{Value, json};
use std::path::Path;

const TABLE: &str = "context_snapshots";
const GRAPH: SessionChildren = SessionChildren {
    label: "LegacyContextSnapshot",
    edge: "HAS_CONTEXT_SNAPSHOT",
    properties: &["legacy_fields"],
};
const AFTER: &str = "snapshot_after";
const COUNT: &str = "snapshot_count";

struct Row {
    id: String,
    session: String,
    fields: String,
}

fn batch(rows: &mut Rows<'_>, names: &[String]) -> Result<Vec<Row>> {
    let mut out = Vec::new();
    let mut bytes = 0;
    while out.len() < record::BATCH && bytes < store::MAX_INLINE / 2 {
        let Some(row) = rows.next()? else { break };
        let id: String = row
            .get("id")
            .context("context snapshot ID must be UTF-8 text")?;
        let session: String = row
            .get("session_id")
            .context("context snapshot session ID must be UTF-8 text")?;
        ensure!(
            !id.is_empty() && !session.is_empty(),
            "missing context snapshot or session ID"
        );
        let fields = record::fields(row, names, "context snapshot")?;
        bytes += fields.len();
        out.push(Row {
            id,
            session,
            fields,
        });
    }
    Ok(out)
}

// Validate the whole source before writing and verify every row already covered by the checkpoint.
async fn verify(
    client: &Client,
    db: &Connection,
    engagement: &str,
    digest: &str,
    after: &str,
    expected: i64,
) -> Result<()> {
    let mut stmt = db.prepare("SELECT * FROM main.context_snapshots ORDER BY id COLLATE BINARY")?;
    let names = record::column_names(&stmt);
    let mut rows = stmt.query([])?;
    let mut count = 0;
    let mut last = String::new();
    let header = json!([{"id": engagement, "session_import_v1": digest}]);
    loop {
        let records = batch(&mut rows, &names)?;
        if records.is_empty() {
            break;
        }
        let n = records.partition_point(|row| row.id.as_str() <= after);
        let prefix = &records[..n];
        if let Some(end) = prefix.last() {
            let found = GRAPH
                .fetch(client, prefix.iter().map(|row| row.id.as_str()))
                .await?;
            for (i, row) in prefix.iter().enumerate() {
                ensure!(
                    found[format!("d{i}")] == json!([{"legacy_fields": row.fields}])
                        && found[format!("o{i}")]
                            == json!([{"key": store::sha256_hex(row.session.as_bytes())}])
                        && found[format!("h{i}")] == header,
                    "imported context snapshot or its session link differs from source"
                );
            }
            last.clone_from(&end.id);
            count += n as i64;
        }
    }
    ensure!(
        last == after && count == expected,
        "source prefix differs from context snapshot checkpoint"
    );
    Ok(())
}

async fn append(client: &Client, db: &Connection, after: &str, mut count: i64) -> Result<()> {
    store::create_index(client, IndexSpec::node_unique_equality(GRAPH.label, "key")).await?;
    let mut stmt = db.prepare("SELECT * FROM main.context_snapshots WHERE id COLLATE BINARY > ?1 ORDER BY id COLLATE BINARY")?;
    let names = record::column_names(&stmt);
    let mut rows = stmt.query([after])?;
    loop {
        let records = batch(&mut rows, &names)?;
        let Some(last) = records.last() else {
            return Ok(());
        };
        let mut write = write_batch();
        for (i, row) in records.iter().enumerate() {
            let key = store::sha256_hex(row.id.as_bytes());
            write = GRAPH.add(
                write,
                i,
                &row.session,
                vec![("key", &key), ("legacy_fields", &row.fields)],
            );
        }
        count += records.len() as i64;
        let write = write
            .var_as(
                "saved",
                g().n_with_label("TinybrainEngagement")
                    .set_property(AFTER, last.id.as_str())
                    .set_property(COUNT, count.to_string())
                    .count(),
            )
            .returning(["saved"]);
        let result: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(
            result["saved"] == 1,
            "context snapshot checkpoint write failed"
        );
        eprintln!("Committed {count} context snapshots");
    }
}

pub(crate) async fn import(path: &Path, into: &Path) -> Result<Value> {
    let snapshot = Snapshot::open(path)?;
    let report = inventory(&snapshot)?;
    let digest = &report.source_sha256;
    let total = report.layout.rows(TABLE);
    let db = &snapshot.db;
    ensure!(
        columns(db, TABLE)?
            .iter()
            .all(|(name, c)| c.hidden == 0 && (c.primary_key == 0 || name == "id")),
        "context snapshot import requires stored columns and a single primary key"
    );
    let missing: i64 = db.query_row(
        "SELECT count(*) FROM main.context_snapshots c WHERE NOT EXISTS
        (SELECT 1 FROM main.sessions s WHERE s.id COLLATE BINARY = c.session_id)",
        [],
        |r| r.get(0),
    )?;
    ensure!(
        missing == 0,
        "{missing} context snapshots have no matching source session"
    );

    let guard = platform::lock_engagement(into, true)?;
    let root = platform::locked_root(&guard)?;
    let id = store::inspect_closed(&root).await?;
    let reader = Client::open_reader(store::disk(&root)).await?;
    let checked = async {
        let (_, parents) = sessions::checkpoint(&reader, digest).await?;
        ensure!(
            parents == report.layout.rows("sessions"),
            "complete the session import first"
        );
        sessions::verify(&reader, db, &id, parents).await?;
        let (after, count) = record::checkpoint(&reader, GRAPH.label, AFTER, COUNT).await?;
        verify(&reader, db, &id, digest, &after, count).await?;
        Ok((after, count))
    }
    .await;
    let (after, existing) = store::close_after(reader, checked).await?;
    snapshot.verify_source(path)?;
    if existing < total {
        let writer = Client::open(store::disk(&root)).await?;
        let result = append(&writer, db, &after, existing).await;
        store::close_after(writer, result).await?;
        let reader = Client::open_reader(store::disk(&root)).await?;
        let checked = async {
            let (after, count) = record::checkpoint(&reader, GRAPH.label, AFTER, COUNT).await?;
            ensure!(count == total, "incomplete context snapshot import");
            verify(&reader, db, &id, digest, &after, total).await
        }
        .await;
        store::close_after(reader, checked).await?;
        snapshot.verify_source(path)?;
    }
    let mut receipt = json!({"format":"tinybrain.context-snapshot-import.v1","engagement_id":id,"source_sha256":digest,
        "already_committed":existing,"new_snapshots":total-existing,"verified_snapshots":total});
    if let Layout::PocketBase { collections, .. } = &report.layout {
        let files = &collections[TABLE].file_fields;
        if !files.is_empty() {
            receipt["file_reference_only_fields"] = json!(files.keys().collect::<Vec<_>>());
        }
    }
    Ok(receipt)
}

pub(crate) async fn show(client: &Client, engagement: &str, id: &str) -> Result<Vec<u8>> {
    let found = GRAPH.fetch(client, std::iter::once(id)).await?;
    let [data]: [Value; 1] = serde_json::from_value(found["d0"].clone())
        .context("context snapshot not found or ambiguous")?;
    let fields: Value = serde_json::from_str(
        data["legacy_fields"]
            .as_str()
            .context("missing context snapshot fields")?,
    )?;
    let session = fields["session_id"]
        .as_str()
        .context("missing context snapshot session ID")?;
    let [header]: [Value; 1] = serde_json::from_value(found["h0"].clone())
        .context("missing or ambiguous context snapshot engagement")?;
    ensure!(
        fields["id"] == id
            && header["id"] == engagement
            && found["o0"] == json!([{"key":store::sha256_hex(session.as_bytes())}]),
        "context snapshot identity or ownership mismatch"
    );
    let digest = header["session_import_v1"]
        .as_str()
        .context("missing import source digest")?;
    Ok(serde_json::to_vec(
        &json!({"engagement_id":engagement,"context_snapshot_id":id,"session_id":session,
        "source_sha256":digest,"legacy_fields":fields}),
    )?)
}
