//! Progress revisions belong to the existing task. The imported row or original create
//! receipt stays immutable, even when the task has been completed and reopened.
use super::{GRAPH, Status, TASK_PROGRESS};
use crate::{migration::session_records::task_by_name, store};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

#[derive(Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Update {
    task_id: Option<String>,
    session_id: Option<String>,
    task_name: Option<String>,
    stage: String,
    status: Status,
    notes: Option<String>,
    #[schemars(range(min = 0, max = 100))]
    progress_percentage: Option<u8>,
    /// Zero for a task with no updates. On conflict, reread before retrying.
    base_revision: Option<u32>,
    /// Local observation supporting this revision.
    observation_id: Option<String>,
}

#[derive(Serialize, Deserialize)]
pub(in crate::migration) struct Revision {
    pub(in crate::migration) number: u32,
    pub(in crate::migration) progress: Map<String, Value>,
    evidence: Option<Value>,
}

fn task_node(id: &str, record: &Value) -> Traversal<OnNodes, ReadOnly> {
    let label = if record["origin"] == "native" {
        GRAPH.label
    } else {
        "LegacyTaskProgress"
    };
    g().n_with_label_where(
        label,
        SourcePredicate::eq("key", store::sha256_hex(id.as_bytes())),
    )
}

impl Update {
    pub(crate) fn validate(&self) -> Result<()> {
        match (&self.task_id, &self.session_id, &self.task_name) {
            (Some(id), None, None) => ensure!(
                !id.is_empty() && id.len() <= store::MAX_INLINE,
                "invalid task ID"
            ),
            (None, Some(session), Some(name)) => ensure!(
                !session.is_empty()
                    && session.len() <= store::MAX_INLINE
                    && !name.is_empty()
                    && name.len() <= store::MAX_INLINE,
                "invalid session ID or task name"
            ),
            _ => anyhow::bail!("provide task_id or both session_id and task_name"),
        }
        ensure!(
            !self.stage.trim().is_empty() && self.stage.len() <= 256,
            "stage must contain 1 to 256 bytes"
        );
        ensure!(
            self.notes.as_ref().is_none_or(|n| n.len() <= 8192),
            "notes exceed 8192 bytes"
        );
        ensure!(
            self.progress_percentage.is_none_or(|p| p <= 100),
            "progress_percentage must be 0 to 100"
        );
        if let Some(id) = &self.observation_id {
            store::validate_id(id)?;
        }
        Ok(())
    }

    pub(crate) async fn apply(self, client: &Client, engagement: &str) -> Result<Value> {
        let id = match (&self.task_id, &self.session_id, &self.task_name) {
            (Some(id), None, None) => id.clone(),
            (None, Some(session), Some(name)) => task_by_name(client, session, name).await?,
            _ => anyhow::bail!("invalid task selector"),
        };
        let record = TASK_PROGRESS
            .lookup(client, engagement, &id)
            .await?
            .context("task not found")?;
        let base = record["revision"].as_u64().unwrap_or(0) as u32;
        ensure!(
            self.base_revision.is_none_or(|v| v == base),
            "revision conflict: current revision is {base}"
        );
        let number = base.checked_add(1).context("task revision limit reached")?;
        let original = record.get("task").unwrap_or(&record["legacy_fields"]);
        let previous = original["status"].as_str().unwrap_or("");
        let status = serde_json::to_value(self.status)?;
        ensure!(
            !matches!(previous, "completed" | "failed")
                || status == previous
                || status == "in_progress",
            "reopen a completed or failed task with in_progress"
        );
        let now = OffsetDateTime::now_utc().format(&Rfc3339)?;
        let mut progress = Map::new();
        for field in ["notes", "progress_percentage", "started_at", "completed_at"] {
            if let Some(value) = original.get(field) {
                progress.insert(field.into(), value.clone());
            }
        }
        progress.insert("status".into(), status);
        progress.insert("stage".into(), json!(self.stage));
        progress.insert("updated_at".into(), json!(now));
        if let Some(value) = self.notes {
            progress.insert("notes".into(), json!(value));
        }
        if let Some(value) = self.progress_percentage {
            progress.insert("progress_percentage".into(), json!(value));
        }
        if matches!(self.status, Status::InProgress)
            && original["started_at"].as_str().is_none_or(str::is_empty)
        {
            progress.insert("started_at".into(), json!(now));
        }
        if matches!(self.status, Status::Completed) {
            if previous != "completed"
                || original["completed_at"].as_str().is_none_or(str::is_empty)
            {
                progress.insert("completed_at".into(), json!(now));
            }
        } else {
            progress.insert("completed_at".into(), Value::Null);
        }
        let evidence = match &self.observation_id {
            Some(id) => Some(
                json!({"observation_id":id,"sha256":store::observation_digest(client,id).await?}),
            ),
            None => None,
        };
        let payload = serde_json::to_string(&Revision {
            number,
            progress,
            evidence,
        })?;
        let mut batch = write_batch()
            .var_as(
                "task",
                task_node(&id, &record).set_property("progress_head", payload.as_str()),
            )
            .var_as(
                "revision",
                g().add_n(
                    "TaskProgressRevision",
                    vec![
                        ("number", PropertyValue::from(i64::from(number))),
                        ("payload", payload.as_str().into()),
                    ],
                ),
            )
            .var_as(
                "linked",
                g().n(NodeRef::var("task"))
                    .add_e(
                        "HAS_PROGRESS_REVISION",
                        NodeRef::var("revision"),
                        Vec::<(&str, &str)>::new(),
                    )
                    .count(),
            );
        let mut returns = vec!["linked"];
        if let Some(id) = &self.observation_id {
            batch = batch
                .var_as(
                    "obs",
                    g().n_with_label_where("Observation", SourcePredicate::eq("key", id.as_str())),
                )
                .var_as(
                    "evidence",
                    g().n(NodeRef::var("revision"))
                        .add_e(
                            "SUPPORTED_BY",
                            NodeRef::var("obs"),
                            Vec::<(&str, &str)>::new(),
                        )
                        .count(),
                );
            returns.push("evidence");
        }
        let saved: Value = client
            .query(QueryRequest::write(batch.returning(returns)))
            .send()
            .await?;
        ensure!(
            saved["linked"] == 1 && (self.observation_id.is_none() || saved["evidence"] == 1),
            "unexpected task revision link count"
        );
        TASK_PROGRESS
            .lookup(client, engagement, &id)
            .await?
            .context("task missing after update")
    }
}

#[derive(Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct History {
    task_id: String,
    #[serde(default)]
    after: u32,
    #[serde(default = "default_limit")]
    #[schemars(range(min = 1, max = 100))]
    limit: u32,
}
fn default_limit() -> u32 {
    20
}

impl History {
    pub(in crate::migration) fn at(task_id: &str, revision: u32) -> Self {
        Self {
            task_id: task_id.to_owned(),
            after: revision.saturating_sub(1),
            limit: 1,
        }
    }

    pub(crate) fn validate(&self) -> Result<()> {
        ensure!(
            !self.task_id.is_empty() && self.task_id.len() <= store::MAX_INLINE,
            "invalid task ID"
        );
        ensure!((1..=100).contains(&self.limit), "limit must be 1 to 100");
        Ok(())
    }
    pub(crate) async fn read(self, client: &Client, engagement: &str) -> Result<Value> {
        let original = TASK_PROGRESS
            .original(client, engagement, &self.task_id)
            .await?
            .context("task not found")?;
        let query = read_batch()
            .var_as("task", task_node(&self.task_id, &original))
            .var_as(
                "head",
                g().n(NodeRef::var("task")).values(vec!["progress_head"]),
            )
            .var_as(
                "rows",
                g().n(NodeRef::var("task"))
                    .out(Some("HAS_PROGRESS_REVISION"))
                    .has_label("TaskProgressRevision")
                    .where_(Predicate::gt("number", i64::from(self.after)))
                    .order_by("number", Order::Asc)
                    .limit(self.limit as usize)
                    .values(vec!["number", "payload"]),
            )
            .returning(["head", "rows"]);
        let reply: Value = client.query(QueryRequest::read(query)).send().await?;
        let head = reply["head"][0]["progress_head"]
            .as_str()
            .map(serde_json::from_str::<Revision>)
            .transpose()?
            .map_or(0, |r| r.number);
        let rows = reply["rows"].as_array().context("invalid task history")?;
        ensure!(
            rows.len() == head.saturating_sub(self.after).min(self.limit) as usize,
            "incomplete task history"
        );
        let mut revisions = Vec::with_capacity(rows.len());
        for (index, row) in rows.iter().enumerate() {
            let r: Revision = serde_json::from_str(
                row["payload"]
                    .as_str()
                    .context("missing revision payload")?,
            )?;
            ensure!(
                r.number == self.after + index as u32 + 1 && row["number"] == r.number,
                "invalid revision sequence"
            );
            revisions.push(r);
        }
        let next = revisions.last().map(|r| r.number).filter(|n| *n < head);
        Ok(
            json!({"original":original,"latest_revision":head,"revisions":revisions,"next_after":next}),
        )
    }
}
