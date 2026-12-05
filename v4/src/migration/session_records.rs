//! Import lossless, session-owned rows from the two supported legacy layouts.
use super::{
    Layout, Snapshot, columns, inventory, record, session_children::SessionChildren, sessions,
};
use crate::{platform, store};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use rusqlite::{Connection, Rows};
use serde_json::{Value, json};
use std::path::Path;

pub(crate) struct SessionRecords {
    name: &'static str,
    table: &'static str,
    graph: SessionChildren,
    after: &'static str,
    count: &'static str,
    id_field: &'static str,
    format: &'static str,
    count_noun: &'static str,
}

pub(crate) const CONTEXT_SNAPSHOTS: SessionRecords = SessionRecords {
    name: "context snapshot",
    table: "context_snapshots",
    graph: SessionChildren {
        label: "LegacyContextSnapshot",
        edge: "HAS_CONTEXT_SNAPSHOT",
        properties: &["legacy_fields"],
    },
    after: "snapshot_after",
    count: "snapshot_count",
    id_field: "context_snapshot_id",
    format: "tinybrain.context-snapshot-import.v1",
    count_noun: "snapshots",
};

pub(crate) const TASK_PROGRESS: SessionRecords = SessionRecords {
    name: "task progress record",
    table: "task_progress",
    graph: SessionChildren {
        label: "LegacyTaskProgress",
        edge: "HAS_TASK_PROGRESS",
        properties: &["legacy_fields"],
    },
    after: "task_progress_after",
    count: "task_progress_count",
    id_field: "task_progress_id",
    format: "tinybrain.task-progress-import.v1",
    count_noun: "tasks",
};

struct Row {
    id: String,
    session: String,
    fields: String,
}

impl SessionRecords {
    fn batch(&self, rows: &mut Rows<'_>, names: &[String]) -> Result<Vec<Row>> {
        let mut records = Vec::new();
        let mut bytes = 0;
        while records.len() < record::BATCH && bytes < store::MAX_INLINE / 2 {
            let Some(row) = rows.next()? else { break };
            let id: String = row
                .get("id")
                .with_context(|| format!("{} ID must be UTF-8 text", self.name))?;
            let session: String = row
                .get("session_id")
                .with_context(|| format!("{} session ID must be UTF-8 text", self.name))?;
            ensure!(
                !id.is_empty() && !session.is_empty(),
                "missing {} or session ID",
                self.name
            );
            let fields = record::fields(row, names, self.name)?;
            bytes += fields.len();
            records.push(Row {
                id,
                session,
                fields,
            });
        }
        Ok(records)
    }

    // Validate the whole source before writing and verify every row already covered by the checkpoint.
    async fn verify(
        &self,
        client: &Client,
        db: &Connection,
        engagement: &str,
        digest: &str,
        after: &str,
        expected: i64,
    ) -> Result<()> {
        let mut stmt = db.prepare(&format!(
            "SELECT * FROM main.{} ORDER BY id COLLATE BINARY",
            self.table
        ))?;
        let names = record::column_names(&stmt);
        let mut rows = stmt.query([])?;
        let mut count = 0;
        let mut last = String::new();
        let header = json!([{"id": engagement, "session_import_v1": digest}]);
        loop {
            let records = self.batch(&mut rows, &names)?;
            if records.is_empty() {
                break;
            }
            let n = records.partition_point(|row| row.id.as_str() <= after);
            let prefix = &records[..n];
            if let Some(end) = prefix.last() {
                let found = self
                    .graph
                    .fetch(client, prefix.iter().map(|row| row.id.as_str()))
                    .await?;
                for (i, row) in prefix.iter().enumerate() {
                    ensure!(
                        found[format!("d{i}")] == json!([{"legacy_fields": row.fields}])
                            && found[format!("o{i}")]
                                == json!([{"key": store::sha256_hex(row.session.as_bytes())}])
                            && found[format!("h{i}")] == header,
                        "imported {} or its session link differs from source",
                        self.name
                    );
                }
                last.clone_from(&end.id);
                count += n as i64;
            }
        }
        ensure!(
            last == after && count == expected,
            "source prefix differs from {} checkpoint",
            self.name
        );
        Ok(())
    }

    async fn append(
        &self,
        client: &Client,
        db: &Connection,
        after: &str,
        mut count: i64,
    ) -> Result<()> {
        store::create_index(
            client,
            IndexSpec::node_unique_equality(self.graph.label, "key"),
        )
        .await?;
        let mut stmt = db.prepare(&format!(
            "SELECT * FROM main.{} WHERE id COLLATE BINARY > ?1 ORDER BY id COLLATE BINARY",
            self.table
        ))?;
        let names = record::column_names(&stmt);
        let mut rows = stmt.query([after])?;
        loop {
            let records = self.batch(&mut rows, &names)?;
            let Some(last) = records.last() else {
                return Ok(());
            };
            let mut write = write_batch();
            for (i, row) in records.iter().enumerate() {
                let key = store::sha256_hex(row.id.as_bytes());
                write = self.graph.add(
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
                        .set_property(self.after, last.id.as_str())
                        .set_property(self.count, count.to_string())
                        .count(),
                )
                .returning(["saved"]);
            let result: Value = client.query(QueryRequest::write(write)).send().await?;
            ensure!(
                result["saved"] == 1,
                "{} checkpoint write failed",
                self.name
            );
            eprintln!("Committed {count} {}s", self.name);
        }
    }

    pub(crate) async fn import(&self, path: &Path, into: &Path) -> Result<Value> {
        let snapshot = Snapshot::open(path)?;
        let report = inventory(&snapshot)?;
        let digest = &report.source_sha256;
        let total = report.layout.rows(self.table);
        let db = &snapshot.db;
        ensure!(
            columns(db, self.table)?
                .iter()
                .all(|(name, c)| c.hidden == 0 && (c.primary_key == 0 || name == "id")),
            "{} import requires stored columns and a single primary key",
            self.name
        );
        let missing: i64 = db.query_row(
            &format!(
                "SELECT count(*) FROM main.{} c WHERE NOT EXISTS
                 (SELECT 1 FROM main.sessions s WHERE s.id COLLATE BINARY = c.session_id)",
                self.table
            ),
            [],
            |r| r.get(0),
        )?;
        ensure!(
            missing == 0,
            "{missing} {}s have no matching source session",
            self.name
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
            let (after, count) =
                record::checkpoint(&reader, self.graph.label, self.after, self.count).await?;
            self.verify(&reader, db, &id, digest, &after, count).await?;
            Ok((after, count))
        }
        .await;
        let (after, existing) = store::close_after(reader, checked).await?;
        snapshot.verify_source(path)?;
        if existing < total {
            let writer = Client::open(store::disk(&root)).await?;
            let result = self.append(&writer, db, &after, existing).await;
            store::close_after(writer, result).await?;
            let reader = Client::open_reader(store::disk(&root)).await?;
            let checked = async {
                let (after, count) =
                    record::checkpoint(&reader, self.graph.label, self.after, self.count).await?;
                ensure!(count == total, "incomplete {} import", self.name);
                self.verify(&reader, db, &id, digest, &after, total).await
            }
            .await;
            store::close_after(reader, checked).await?;
            snapshot.verify_source(path)?;
        }
        let mut receipt = json!({
            "format": self.format,
            "engagement_id": id,
            "source_sha256": digest,
            "already_committed": existing,
            (format!("new_{}", self.count_noun)): total - existing,
            (format!("verified_{}", self.count_noun)): total,
        });
        if let Layout::PocketBase { collections, .. } = &report.layout {
            let files = &collections[self.table].file_fields;
            if !files.is_empty() {
                receipt["file_reference_only_fields"] = json!(files.keys().collect::<Vec<_>>());
            }
        }
        Ok(receipt)
    }

    pub(crate) async fn show(
        &self,
        client: &Client,
        engagement: &str,
        id: &str,
    ) -> Result<Vec<u8>> {
        let found = self.graph.fetch(client, std::iter::once(id)).await?;
        let [data]: [Value; 1] = serde_json::from_value(found["d0"].clone())
            .with_context(|| format!("{} not found or ambiguous", self.name))?;
        let fields: Value = serde_json::from_str(
            data["legacy_fields"]
                .as_str()
                .with_context(|| format!("missing {} fields", self.name))?,
        )?;
        let session = fields["session_id"]
            .as_str()
            .with_context(|| format!("missing {} session ID", self.name))?;
        let [header]: [Value; 1] = serde_json::from_value(found["h0"].clone())
            .with_context(|| format!("missing or ambiguous {} engagement", self.name))?;
        ensure!(
            fields["id"] == id
                && header["id"] == engagement
                && found["o0"] == json!([{"key":store::sha256_hex(session.as_bytes())}]),
            "{} identity or ownership mismatch",
            self.name
        );
        let digest = header["session_import_v1"]
            .as_str()
            .context("missing import source digest")?;
        Ok(serde_json::to_vec(&json!({
            "engagement_id": engagement,
            (self.id_field): id,
            "session_id": session,
            "source_sha256": digest,
            "legacy_fields": fields,
        }))?)
    }
}
