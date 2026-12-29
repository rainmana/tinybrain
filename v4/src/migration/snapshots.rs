//! Immutable, session-owned handoffs with selected task revisions and verified evidence.
use super::{
    session_children::SessionChildren,
    session_records::{CONTEXT_SNAPSHOTS, TASK_PROGRESS},
    sessions,
};
use crate::{findings::research::Verify, store};
use std::path::Path;

mod handoff;
use anyhow::{Context, Result, ensure};
pub(crate) use handoff::Recall;
pub(super) use handoff::receipt;
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Map, Value, json};
use std::collections::HashSet;
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

pub(super) const PREFIX: &str = "snapshot_v4_";
pub(super) const GRAPH: SessionChildren = SessionChildren {
    label: "NativeContextSnapshot",
    edge: "HAS_CONTEXT_SNAPSHOT",
    properties: &["snapshot_fields"],
};

#[derive(Clone, Deserialize, JsonSchema)]
#[serde(untagged)]
enum ContextData {
    Object(Map<String, Value>),
    Encoded(String),
}

fn parse_context(input: &str) -> Result<ContextData, String> {
    serde_json::from_str(input)
        .map(ContextData::Object)
        .map_err(|e| e.to_string())
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Create {
    /// Reject a different notebook before opening a writer.
    #[arg(long)]
    pub(crate) expect_engagement_id: Option<String>,
    /// Exact research references from search_research. Repeat with one JSON object per flag.
    #[arg(long, value_parser = parse_research)]
    #[serde(default)]
    #[schemars(length(max = 16))]
    research: Vec<Verify>,
    #[arg(long)]
    session_id: String,
    #[arg(long)]
    name: String,
    #[arg(long, default_value = "")]
    #[serde(default)]
    description: String,
    /// A JSON object of notes to freeze, or its JSON text.
    #[arg(long, value_parser = parse_context)]
    context_data: Option<ContextData>,
    /// Selected observations in this engagement. Their original bytes are verified at capture.
    #[arg(long = "observation-id")]
    #[serde(default)]
    observation_ids: Vec<String>,
    /// Selected tasks in this session. Each reference records its revision, stage and status.
    #[arg(long = "task-id")]
    #[serde(default)]
    task_ids: Vec<String>,
    /// Material intentionally left out and why. An empty list means no omissions were declared.
    #[arg(long = "omission")]
    #[serde(default)]
    omissions: Vec<String>,
    /// Retry key scoped to this session. Identical retries return the original capture.
    #[arg(long)]
    request_id: Option<String>,
}

fn parse_research(input: &str) -> Result<Verify, String> {
    serde_json::from_str(input).map_err(|e| e.to_string())
}

fn validate_research(pins: &[Verify]) -> Result<()> {
    ensure!(pins.len() <= 16, "choose at most 16 research references");
    for (index, pin) in pins.iter().enumerate() {
        pin.validate()?;
        ensure!(!pins[..index].contains(pin), "duplicate research reference");
    }
    Ok(())
}

impl Create {
    pub(crate) fn validate(&self) -> Result<()> {
        validate_research(&self.research)?;
        ensure!(
            !self.session_id.is_empty() && self.session_id.len() <= store::MAX_INLINE,
            "invalid session ID"
        );
        ensure!(
            !self.name.trim().is_empty() && self.name.len() <= 1024,
            "name must contain 1 to 1024 bytes"
        );
        ensure!(
            self.description.len() <= 8192,
            "description exceeds 8192 bytes"
        );
        for ids in [&self.observation_ids, &self.task_ids] {
            ensure!(
                ids.len() <= 32 && ids.iter().collect::<HashSet<_>>().len() == ids.len(),
                "choose at most 32 distinct IDs per reference type"
            );
        }
        for id in &self.observation_ids {
            store::validate_id(id)?;
        }
        ensure!(
            self.task_ids
                .iter()
                .all(|s| !s.is_empty() && s.len() <= store::MAX_INLINE),
            "invalid task ID"
        );
        ensure!(
            self.omissions.len() <= 32
                && self
                    .omissions
                    .iter()
                    .all(|s| !s.trim().is_empty() && s.len() <= 1024),
            "supply at most 32 omission notes of 1 to 1024 bytes"
        );
        if let Some(key) = &self.request_id {
            ensure!(
                !key.trim().is_empty() && key.len() <= 256,
                "request_id must contain 1 to 256 bytes"
            );
        }
        Ok(())
    }

    pub(crate) async fn create(
        self,
        root: &Path,
        client: &Client,
        engagement: &str,
    ) -> Result<Value> {
        let context = match self.context_data {
            Some(ContextData::Object(data)) => data,
            Some(ContextData::Encoded(text)) if !text.is_empty() => {
                serde_json::from_str(&text).context("context_data must encode a JSON object")?
            }
            _ => Map::new(),
        };
        let mut inputs = json!({"session_id": self.session_id, "name": self.name, "description": self.description,
            "context_data": context, "observation_ids": self.observation_ids, "task_ids": self.task_ids, "omissions": self.omissions});
        // Preserve the original retry digest for snapshots made before research pins.
        if !self.research.is_empty() {
            inputs["research"] = json!(self.research);
        }
        let encoded = serde_json::to_vec(&inputs)?;
        ensure!(encoded.len() <= 65536, "snapshot input exceeds 65536 bytes");
        sessions::show(client, engagement, &self.session_id).await?;
        for pin in &self.research {
            Box::pin(pin.check(root, client, engagement)).await?;
        }
        let suffix = match self.request_id {
            Some(key) => {
                store::sha256_hex(&serde_json::to_vec(&(engagement, &self.session_id, key))?)
            }
            None => uuid::Uuid::new_v4().to_string(),
        };
        let id = format!("{PREFIX}{suffix}");
        let input_digest = store::sha256_hex(&encoded);
        if let Some(existing) = CONTEXT_SNAPSHOTS.lookup(client, engagement, &id).await? {
            ensure!(
                existing["origin"] == "native"
                    && existing["snapshot"]["input_sha256"] == input_digest,
                "snapshot ID or retry key already used for different data"
            );
            return Ok(existing);
        }
        let mut evidence = Vec::new();
        for obs in &self.observation_ids {
            evidence.push(json!({"observation_id": obs, "sha256": store::observation_digest(client, obs).await?}));
        }
        let mut tasks = Vec::new();
        for task_id in &self.task_ids {
            let record = TASK_PROGRESS
                .lookup(client, engagement, task_id)
                .await?
                .context("selected task not found")?;
            ensure!(
                record["session_id"] == self.session_id,
                "selected task belongs to a different session"
            );
            let task = record.get("task").unwrap_or(&record["legacy_fields"]);
            tasks.push(json!({"task_id": task_id, "revision": record["revision"].as_u64().unwrap_or(0),
                "status": task["status"], "stage": task["stage"], "source_sha256": record["source_sha256"]}));
        }
        let mut snapshot = json!({"id": id, "session_id": self.session_id, "name": self.name, "description": self.description,
            "context_data": context, "tasks": tasks, "evidence": evidence, "omissions": self.omissions,
            "input_sha256": input_digest, "created_at": OffsetDateTime::now_utc().format(&Rfc3339)?});
        if !self.research.is_empty() {
            snapshot["research"] = json!(self.research);
        }
        let fields = serde_json::to_string(&snapshot)?;
        ensure!(
            fields.len() <= 131072,
            "snapshot record exceeds 131072 bytes"
        );
        let key = store::sha256_hex(id.as_bytes());
        store::create_index(client, IndexSpec::node_unique_equality(GRAPH.label, "key")).await?;
        let mut write = GRAPH.add(
            write_batch(),
            0,
            &self.session_id,
            vec![("key", &key), ("snapshot_fields", &fields)],
        );
        let mut links = vec!["edge0".to_owned()];
        for (i, obs) in self.observation_ids.iter().enumerate() {
            let link = format!("evidence{i}");
            let target = format!("observation{i}");
            write = write
                .var_as(
                    &target,
                    g().n_with_label_where("Observation", SourcePredicate::eq("key", obs.as_str())),
                )
                .var_as(
                    &link,
                    g().n(NodeRef::var("n0"))
                        .add_e(
                            "SUPPORTED_BY",
                            NodeRef::var(&target),
                            Vec::<(&str, &str)>::new(),
                        )
                        .count(),
                );
            links.push(link);
        }
        let saved: Value = client
            .query(QueryRequest::write(write.returning(links.clone())))
            .send()
            .await?;
        ensure!(
            links.iter().all(|key| saved[key] == 1),
            "snapshot link count mismatch"
        );
        CONTEXT_SNAPSHOTS
            .lookup(client, engagement, &id)
            .await?
            .context("snapshot missing after commit")
    }
}
