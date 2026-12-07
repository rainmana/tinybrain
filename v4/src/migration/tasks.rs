//! Native tasks in sessions that already exist in the selected Helix engagement.
use super::{session_children::SessionChildren, session_records::TASK_PROGRESS, sessions};
mod progress;
use crate::store;
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
pub(super) use progress::Revision;
pub(crate) use progress::{History, Update};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

pub(super) const PREFIX: &str = "task_v4_";
pub(super) const GRAPH: SessionChildren = SessionChildren {
    label: "NativeTaskProgress",
    edge: "HAS_TASK_PROGRESS",
    properties: &["task_fields"],
};

#[derive(Clone, Copy, Deserialize, Serialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub(super) enum Status {
    Pending,
    InProgress,
    Completed,
    Failed,
    Blocked,
}

#[derive(Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Create {
    session_id: String,
    task_name: String,
    stage: String,
    status: Status,
    #[serde(default)]
    #[schemars(range(min = 0, max = 100))]
    progress_percentage: u8,
    #[serde(default)]
    notes: String,
    /// Optional client retry key scoped to this session. Omit it to create a new task on every call.
    request_id: Option<String>,
}

impl Create {
    pub(crate) fn validate(&self) -> Result<()> {
        ensure!(
            !self.session_id.is_empty() && self.session_id.len() <= store::MAX_INLINE,
            "invalid session ID"
        );
        ensure!(
            !self.task_name.trim().is_empty() && self.task_name.len() <= 1024,
            "task_name must contain 1 to 1024 bytes"
        );
        ensure!(
            !self.stage.trim().is_empty() && self.stage.len() <= 256,
            "stage must contain 1 to 256 bytes"
        );
        ensure!(
            self.progress_percentage <= 100,
            "progress_percentage must be 0 to 100"
        );
        ensure!(self.notes.len() <= 8192, "notes exceed 8192 bytes");
        if let Some(key) = &self.request_id {
            ensure!(
                !key.trim().is_empty() && key.len() <= 256,
                "request_id must contain 1 to 256 bytes"
            );
        }
        Ok(())
    }

    pub(crate) async fn create(self, client: &Client, engagement: &str) -> Result<Value> {
        sessions::show(client, engagement, &self.session_id).await?;
        let suffix = match self.request_id {
            Some(key) => {
                store::sha256_hex(&serde_json::to_vec(&(engagement, &self.session_id, key))?)
            }
            None => uuid::Uuid::new_v4().to_string(),
        };
        let id = format!("{PREFIX}{suffix}");
        let key = store::sha256_hex(id.as_bytes());
        let mut fields = json!({"id":id, "session_id":self.session_id, "task_name":self.task_name,
            "stage":self.stage, "status":self.status, "progress_percentage":self.progress_percentage, "notes":self.notes});
        let existing = TASK_PROGRESS.original(client, engagement, &id).await?;
        if let Some(record) = existing {
            ensure!(
                record["origin"] == "native"
                    && fields
                        .as_object()
                        .unwrap()
                        .iter()
                        .all(|(k, v)| record["task"][k] == *v),
                "task ID or retry key already used for different task data"
            );
            return Ok(record);
        }

        let now = OffsetDateTime::now_utc().format(&Rfc3339)?;
        fields["created_at"] = json!(now);
        fields["updated_at"] = json!(now);
        fields["started_at"] = json!(matches!(self.status, Status::InProgress).then_some(&now));
        fields["completed_at"] = json!(matches!(self.status, Status::Completed).then_some(&now));
        store::create_index(client, IndexSpec::node_unique_equality(GRAPH.label, "key")).await?;
        let payload = serde_json::to_string(&fields)?;
        let write = GRAPH
            .add(
                write_batch(),
                0,
                &self.session_id,
                vec![("key", &key), ("task_fields", &payload)],
            )
            .returning(["edge0"]);
        let receipt: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(
            receipt["edge0"] == 1,
            "failed to link the native task to its session"
        );
        TASK_PROGRESS
            .lookup(client, engagement, &id)
            .await?
            .context("native task missing after commit")
    }
}
