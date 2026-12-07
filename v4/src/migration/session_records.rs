//! Import lossless, session-owned rows from the two supported legacy layouts.
use super::{
    Layout, Snapshot, columns, inventory, record, session_children::SessionChildren, sessions,
    snapshots, tasks,
};
use crate::{platform, store};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use rusqlite::{Connection, Rows};
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::cmp::Reverse;
use std::path::Path;

pub(crate) struct SessionRecords {
    native_graph: SessionChildren,
    native_prefix: &'static str,
    native_field: &'static str,
    with_progress: bool,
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
    native_graph: snapshots::GRAPH,
    native_prefix: snapshots::PREFIX,
    native_field: "snapshot",
    with_progress: false,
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
    native_graph: tasks::GRAPH,
    native_prefix: tasks::PREFIX,
    native_field: "task",
    with_progress: true,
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

#[derive(Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct SessionPage {
    /// ID of the owning session.
    pub(crate) session_id: String,
    /// Maximum number of records to return (1 to 100, default 20).
    #[serde(default = "default_limit")]
    #[schemars(range(min = 1, max = 100))]
    limit: u32,
    /// Number of matching records to skip (default zero).
    #[serde(default)]
    offset: u32,
}

fn default_limit() -> u32 {
    20
}

impl SessionPage {
    pub(super) fn first(id: &str) -> Self {
        Self {
            session_id: id.to_owned(),
            limit: default_limit(),
            offset: 0,
        }
    }
    pub(crate) fn validate(&self) -> Result<()> {
        ensure!(
            !self.session_id.is_empty() && self.session_id.len() <= store::MAX_INLINE,
            "invalid legacy session ID length"
        );
        ensure!((1..=100).contains(&self.limit), "limit must be 1 to 100");
        Ok(())
    }
}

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
            {
                let native_ids: Vec<_> = records
                    .iter()
                    .map(|r| r.id.as_str())
                    .filter(|id| id.starts_with(self.native_prefix))
                    .collect();
                if !native_ids.is_empty() {
                    let found = self
                        .native_graph
                        .fetch(client, native_ids.iter().copied())
                        .await?;
                    for i in 0..native_ids.len() {
                        ensure!(
                            found[format!("d{i}")] == json!([]),
                            "source {} ID conflicts with a native record",
                            self.name
                        );
                    }
                }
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

    pub(crate) async fn list(
        &self,
        client: &Client,
        engagement: &str,
        page: SessionPage,
        status: Option<&str>,
    ) -> Result<Value> {
        let session = sessions::show(client, engagement, &page.session_id).await?;
        self.list_for_session(client, engagement, page, status, &session)
            .await
    }

    pub(super) async fn list_for_session(
        &self,
        client: &Client,
        engagement: &str,
        page: SessionPage,
        status: Option<&str>,
        session: &Value,
    ) -> Result<Value> {
        let mut order = Vec::new();
        collect_keys(
            client,
            &self.graph,
            &page.session_id,
            status,
            None,
            &mut order,
        )
        .await?;
        collect_keys(
            client,
            &self.native_graph,
            &page.session_id,
            status,
            None,
            &mut order,
        )
        .await?;
        order.sort_unstable();
        let start = (page.offset as usize).min(order.len());
        let end = (start + page.limit as usize).min(order.len());
        let keys: Vec<_> = order[start..end]
            .iter()
            .map(|(_, id)| id.as_str())
            .collect();
        let records: Vec<_> = self
            .read_many(client, engagement, &keys, self.with_progress)
            .await?
            .into_iter()
            .collect::<Option<_>>()
            .context("session record missing from page")?;
        Ok(json!({
            "engagement_id": engagement, "session_id": page.session_id, "source_sha256": session["source_sha256"],
            (self.table): records, "next_offset": (end < order.len()).then_some(end),
        }))
    }

    pub(crate) async fn show(
        &self,
        client: &Client,
        engagement: &str,
        id: &str,
    ) -> Result<Vec<u8>> {
        let record = self
            .lookup(client, engagement, id)
            .await?
            .with_context(|| format!("{} not found", self.name))?;
        Ok(serde_json::to_vec(&record)?)
    }

    pub(super) async fn lookup(
        &self,
        client: &Client,
        engagement: &str,
        id: &str,
    ) -> Result<Option<Value>> {
        Ok(self
            .read_many(client, engagement, &[id], self.with_progress)
            .await?
            .pop()
            .flatten())
    }

    pub(super) async fn original(
        &self,
        client: &Client,
        engagement: &str,
        id: &str,
    ) -> Result<Option<Value>> {
        Ok(self
            .read_many(client, engagement, &[id], false)
            .await?
            .pop()
            .flatten())
    }

    async fn read_many(
        &self,
        client: &Client,
        engagement: &str,
        ids: &[&str],
        with_progress: bool,
    ) -> Result<Vec<Option<Value>>> {
        if ids.is_empty() {
            return Ok(Vec::new());
        }
        let mut graph = self.graph;
        if with_progress {
            graph.properties = &["legacy_fields", "progress_head"];
        }
        let legacy = graph.fetch(client, ids.iter().copied()).await?;
        let native = if ids.iter().any(|id| id.starts_with(self.native_prefix)) {
            let mut graph = self.native_graph;
            if with_progress {
                graph.properties = &["task_fields", "progress_head"];
            }
            Some(graph.fetch(client, ids.iter().copied()).await?)
        } else {
            None
        };
        let mut rows = Vec::with_capacity(ids.len());
        for (i, id) in ids.iter().enumerate() {
            let key = format!("d{i}");
            let record = match &native {
                Some(found) if found[&key] != json!([]) => {
                    ensure!(
                        legacy[&key] == json!([]),
                        "ambiguous native and imported {} ID",
                        self.name
                    );
                    Some(self.result(found, i, engagement, id, true)?)
                }
                _ if legacy[&key] == json!([]) => None,
                _ => Some(self.result(&legacy, i, engagement, id, false)?),
            };
            rows.push(record);
        }
        Ok(rows)
    }

    fn result(
        &self,
        found: &Value,
        i: usize,
        engagement: &str,
        id: &str,
        native: bool,
    ) -> Result<Value> {
        let [data]: [Value; 1] = serde_json::from_value(found[format!("d{i}")].clone())
            .with_context(|| format!("{} not found or ambiguous", self.name))?;
        let fields: Value = serde_json::from_str(
            data[if native {
                self.native_graph.properties[0]
            } else {
                "legacy_fields"
            }]
            .as_str()
            .with_context(|| format!("missing {} fields", self.name))?,
        )?;
        let session = fields["session_id"]
            .as_str()
            .with_context(|| format!("missing {} session ID", self.name))?;
        let [header]: [Value; 1] = serde_json::from_value(found[format!("h{i}")].clone())
            .with_context(|| format!("missing or ambiguous {} engagement", self.name))?;
        ensure!(
            fields["id"] == id
                && header["id"] == engagement
                && found[format!("o{i}")] == json!([{"key":store::sha256_hex(session.as_bytes())}]),
            "{} identity or ownership mismatch",
            self.name
        );
        let mut record = if native {
            json!({"engagement_id": engagement, "session_id": session, (self.id_field): id, "origin": "native", (self.native_field): fields})
        } else {
            let digest = header["session_import_v1"]
                .as_str()
                .context("missing import source digest")?;
            json!({
                "engagement_id": engagement,
                (self.id_field): id,
                "session_id": session,
                "source_sha256": digest,
                "legacy_fields": fields,
            })
        };
        if let Some(head) = data["progress_head"].as_str() {
            let head: tasks::Revision = serde_json::from_str(head)?;
            let mut current = fields;
            current
                .as_object_mut()
                .context("invalid task fields")?
                .extend(head.progress);
            record["task"] = current;
            record["revision"] = json!(head.number);
        }
        Ok(record)
    }
}

pub(super) async fn task_by_name(client: &Client, session: &str, name: &str) -> Result<String> {
    let mut found = Vec::new();
    for graph in [&TASK_PROGRESS.graph, &tasks::GRAPH] {
        collect_keys(client, graph, session, None, Some(name), &mut found).await?;
    }
    ensure!(!found.is_empty(), "task not found in selected session");
    ensure!(
        found.len() == 1,
        "ambiguous task name in selected session; use task_id"
    );
    Ok(found.pop().unwrap().1)
}

async fn collect_keys(
    client: &Client,
    graph: &SessionChildren,
    session: &str,
    status: Option<&str>,
    name: Option<&str>,
    order: &mut Vec<(Reverse<Option<String>>, String)>,
) -> Result<()> {
    let field = graph.properties[0];
    let read = read_batch()
        .var_as(
            "children",
            sessions::session_node(session)
                .out(Some(graph.edge))
                .has_label(graph.label)
                .id(),
        )
        .returning(["children"]);
    #[derive(Deserialize)]
    struct Children {
        children: Vec<u64>,
    }
    let found: Children = client.query(QueryRequest::read(read)).send().await?;
    // Alpha.3 stores the creation time and status inside the lossless payload. Read
    // bounded batches and retain only ordering keys while selecting a page.
    let mut properties = vec!["key", field];
    if status.is_some() {
        properties.push("progress_head");
    }
    for batch in found.children.chunks(16) {
        let read = read_batch()
            .var_as(
                "rows",
                g().n(NodeRef::ids(batch.iter().copied()))
                    .values(properties.clone()),
            )
            .returning(["rows"]);
        #[derive(Deserialize)]
        struct Rows {
            rows: Vec<Value>,
        }
        let fields: Rows = client.query(QueryRequest::read(read)).send().await?;
        ensure!(
            fields.rows.len() == batch.len(),
            "missing imported session record"
        );
        for stored in fields.rows {
            let row: Value = serde_json::from_str(
                stored[field]
                    .as_str()
                    .context("missing session record fields")?,
            )?;
            let id = row["id"].as_str().context("missing legacy record ID")?;
            ensure!(
                row["session_id"] == session && stored["key"] == store::sha256_hex(id.as_bytes()),
                "legacy record identity or ownership mismatch"
            );
            if name.is_some_and(|value| row["task_name"].as_str() != Some(value)) {
                continue;
            }
            if let Some(filter) = status.filter(|value| !value.is_empty()) {
                let head = stored["progress_head"]
                    .as_str()
                    .map(serde_json::from_str::<tasks::Revision>)
                    .transpose()?;
                let current = head
                    .as_ref()
                    .and_then(|r| r.progress.get("status"))
                    .unwrap_or(&row["status"]);
                if current.as_str() != Some(filter) {
                    continue;
                }
            }
            let time = row
                .get("created_at")
                .or_else(|| row.get("created"))
                .and_then(Value::as_str);
            order.push((Reverse(time.map(str::to_owned)), id.to_owned()));
        }
    }
    Ok(())
}
