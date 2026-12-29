//! A caller keeps the receipt outside the notebook. Hash the resolved capture,
//! not the retry input or the current state of any mutable record.
use super::{CONTEXT_SNAPSHOTS, PREFIX, Verify, sessions, store, validate_research};
use crate::{
    findings::links::digest_document,
    migration::{files::is_digest, tasks::History},
};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::path::Path;

const FORMAT: &str = "tinybrain.handoff.v1";

pub(in crate::migration) fn receipt(engagement: &str, snapshot: &Value) -> Result<Value> {
    let sha256 = digest_document(json!({
        "format": FORMAT, "engagement_id": engagement, "snapshot": snapshot
    }))?;
    Ok(json!({
        "engagement_id": engagement, "session_id": snapshot["session_id"],
        "snapshot_id": snapshot["id"], "sha256": sha256
    }))
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Recall {
    #[arg(long)]
    engagement_id: String,
    #[arg(long, allow_hyphen_values = true)]
    session_id: String,
    #[arg(long)]
    snapshot_id: String,
    /// Digest from the independently saved handoff, not the snapshot input digest.
    #[arg(long)]
    sha256: String,
}

impl Recall {
    pub(crate) fn validate(&self) -> Result<()> {
        uuid::Uuid::parse_str(&self.engagement_id).context("invalid engagement identity")?;
        ensure!(
            !self.session_id.is_empty() && self.session_id.len() <= store::MAX_INLINE,
            "invalid handoff session ID"
        );
        ensure!(
            self.snapshot_id
                .strip_prefix(PREFIX)
                .is_some_and(|s| { is_digest(s) || uuid::Uuid::parse_str(s).is_ok() }),
            "expected a native snapshot ID"
        );
        ensure!(is_digest(&self.sha256), "invalid handoff SHA-256");
        Ok(())
    }

    pub(crate) async fn apply(
        self,
        root: &Path,
        client: &Client,
        engagement: &str,
    ) -> Result<Value> {
        ensure!(
            engagement == self.engagement_id,
            "handoff engagement mismatch"
        );
        let record = CONTEXT_SNAPSHOTS
            .lookup(client, engagement, &self.snapshot_id)
            .await?
            .context("handoff snapshot not found")?;
        ensure!(
            record["origin"] == "native"
                && record["session_id"] == self.session_id
                && record["handoff"]["sha256"] == self.sha256,
            "handoff receipt mismatch"
        );
        sessions::show(client, engagement, &self.session_id).await?;
        let snapshot = &record["snapshot"];
        let mut evidence = Vec::new();
        for item in snapshot["evidence"]
            .as_array()
            .context("invalid snapshot evidence")?
        {
            evidence.push(verify_evidence(client, item).await?);
        }
        let mut tasks = Vec::new();
        for task in snapshot["tasks"]
            .as_array()
            .context("invalid snapshot tasks")?
        {
            tasks.push(recall_task(client, engagement, &self.session_id, task).await?);
        }
        let mut research = Vec::new();
        if let Some(pins) = snapshot.get("research") {
            let pins: Vec<Verify> = serde_json::from_value(pins.clone())?;
            validate_research(&pins)?;
            for pin in pins {
                research.push(Box::pin(pin.recall(root, client, engagement)).await?);
            }
        }
        let changed = tasks
            .iter()
            .chain(&research)
            .any(|row| row["changed"] == true);
        Ok(json!({
            "format": FORMAT, "verified": true, "handoff": record["handoff"],
            "snapshot": snapshot, "changed": changed, "tasks": tasks,
            "research": research, "evidence": evidence, "untrusted_content": true
        }))
    }
}

async fn verify_evidence(client: &Client, item: &Value) -> Result<Value> {
    let id = item["observation_id"]
        .as_str()
        .context("missing observation ID")?;
    store::validate_id(id)?;
    let original = store::retrieve(client, id)
        .await?
        .context("missing handoff evidence")?;
    ensure!(
        item["sha256"] == original.sha256,
        "handoff evidence mismatch"
    );
    Ok(
        json!({"observation_id":id, "sha256":original.sha256, "source":original.source,
        "bytes":original.bytes.len(), "ingested_unix_ms":original.ingested_unix_ms}),
    )
}

// Revision zero lives on the immutable original. Subsequent revisions have
// their own evidence, which must still resolve even after the task advances.
async fn progress<'a>(client: &Client, history: &'a Value, revision: u32) -> Result<&'a Value> {
    if revision == 0 {
        let original = &history["original"];
        return Ok(original.get("task").unwrap_or(&original["legacy_fields"]));
    }
    let row = &history["revisions"][0];
    ensure!(row["number"] == revision, "missing task revision");
    if !row["evidence"].is_null() {
        verify_evidence(client, &row["evidence"]).await?;
    }
    Ok(&row["progress"])
}

async fn recall_task(
    client: &Client,
    engagement: &str,
    session: &str,
    task: &Value,
) -> Result<Value> {
    let id = task["task_id"].as_str().context("missing task ID")?;
    let revision: u32 = serde_json::from_value(task["revision"].clone())?;
    let history = History::at(id, revision).read(client, engagement).await?;
    let head: u32 = serde_json::from_value(history["latest_revision"].clone())?;
    let original = &history["original"];
    ensure!(
        original["session_id"] == session
            && original["source_sha256"] == task["source_sha256"]
            && head >= revision,
        "handoff task identity or revision mismatch"
    );
    let captured = progress(client, &history, revision).await?;
    ensure!(
        captured["stage"] == task["stage"] && captured["status"] == task["status"],
        "handoff task progress mismatch"
    );
    let latest;
    let current = if head == revision {
        captured
    } else {
        latest = History::at(id, head).read(client, engagement).await?;
        progress(client, &latest, head).await?
    };
    Ok(
        json!({"task_id":id, "captured_revision":revision, "current_revision":head,
        "stage": current["stage"], "status": current["status"], "changed":head != revision}),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn receipt_binds_owner_and_resolved_content_independent_of_key_order() -> Result<()> {
        let snapshot = json!({"id":"s","session_id":"a","tasks":[{"revision":1}],
            "context_data":{"b":2,"a":1},"omissions":[]});
        let original = receipt("one", &snapshot)?;
        let reordered = json!({"session_id":"a","id":"s","context_data":{"a":1,"b":2},
            "tasks":[{"revision":1}],"omissions":[]});
        assert_eq!(original, receipt("one", &reordered)?);
        assert_ne!(original["sha256"], receipt("two", &snapshot)?["sha256"]);
        for field in ["id", "session_id", "tasks", "context_data", "omissions"] {
            let mut edited = snapshot.clone();
            edited[field] = Value::Null;
            assert_ne!(original["sha256"], receipt("one", &edited)?["sha256"]);
        }
        Ok(())
    }
}
