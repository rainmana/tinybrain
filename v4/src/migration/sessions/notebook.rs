//! Native and imported sessions share ownership edges and public IDs. Only imported
//! nodes have legacy_fields and contribute to the source migration checkpoint.
use super::session_node;
use crate::migration::session_records::{CONTEXT_SNAPSHOTS, SessionPage, TASK_PROGRESS};
use crate::store;
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Map, Value, json};
use std::cmp::Reverse;
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Create {
    /// Display name of this session.
    #[arg(long)]
    name: String,
    /// Local task category, such as general.
    #[arg(long)]
    task_type: String,
    #[arg(long, default_value = "")]
    #[serde(default)]
    description: String,
    /// Optional JSON object encoded as text, as in the v3 create_session tool.
    #[arg(long)]
    metadata: Option<String>,
    #[arg(long)]
    intelligence_type: Option<String>,
    #[arg(long)]
    classification: Option<String>,
    #[arg(long)]
    threat_level: Option<String>,
    /// Optional retry key scoped to this engagement.
    #[arg(long)]
    request_id: Option<String>,
}

impl Create {
    pub(crate) fn validate(&self) -> Result<()> {
        ensure!(
            !self.name.trim().is_empty() && self.name.len() <= 1024,
            "name must contain 1 to 1024 bytes"
        );
        ensure!(
            !self.task_type.trim().is_empty() && self.task_type.len() <= 256,
            "task_type must contain 1 to 256 bytes"
        );
        ensure!(
            self.description.len() <= 8192,
            "description exceeds 8192 bytes"
        );
        ensure!(
            self.metadata.as_ref().is_none_or(|s| s.len() <= 16384),
            "metadata exceeds 16384 bytes"
        );
        for label in [
            &self.intelligence_type,
            &self.classification,
            &self.threat_level,
        ]
        .into_iter()
        .flatten()
        {
            ensure!(
                label.len() <= 256,
                "session metadata label exceeds 256 bytes"
            );
        }
        if let Some(key) = &self.request_id {
            ensure!(
                !key.trim().is_empty() && key.len() <= 256,
                "request_id must contain 1 to 256 bytes"
            );
        }
        Ok(())
    }

    pub(crate) async fn create(self, client: &Client, engagement: &str) -> Result<Value> {
        let mut metadata: Map<String, Value> = self
            .metadata
            .as_deref()
            .filter(|s| !s.is_empty())
            .map(serde_json::from_str)
            .transpose()
            .context("metadata must encode a JSON object")?
            .unwrap_or_default();
        for (key, value) in [
            ("intelligence_type", self.intelligence_type),
            ("classification", self.classification),
            ("threat_level", self.threat_level),
        ] {
            if let Some(value) = value.filter(|s| !s.is_empty()) {
                metadata.insert(key.to_owned(), json!(value));
            }
        }
        let suffix = match self.request_id {
            Some(key) => store::sha256_hex(&serde_json::to_vec(&(engagement, key))?),
            None => uuid::Uuid::new_v4().to_string(),
        };
        let id = format!("session_v4_{suffix}");
        let mut fields = json!({"id":id,"name":self.name,"task_type":self.task_type,"description":self.description,"metadata":metadata});
        if let Some(existing) = lookup(client, engagement, &id).await? {
            ensure!(
                existing["origin"] == "native"
                    && fields
                        .as_object()
                        .unwrap()
                        .iter()
                        .all(|(k, v)| existing["session"][k] == *v),
                "session ID or retry key already used for different session data"
            );
            return Ok(existing);
        }
        let now = OffsetDateTime::now_utc().format(&Rfc3339)?;
        fields["status"] = json!("active");
        fields["created_at"] = json!(now);
        fields["updated_at"] = json!(now);
        // Alpha engagements created without an import may not yet have this index.
        store::create_index(client, IndexSpec::node_unique_equality("Session", "key")).await?;
        let key = store::sha256_hex(id.as_bytes());
        let payload = serde_json::to_string(&fields)?;
        let write = write_batch()
            .var_as(
                "session",
                g().add_n(
                    "Session",
                    vec![("key", key.as_str()), ("native_fields", payload.as_str())],
                ),
            )
            .var_as(
                "owned",
                g().n_with_label_where(
                    "TinybrainEngagement",
                    SourcePredicate::eq("id", engagement),
                )
                .add_e(
                    "HAS_SESSION",
                    NodeRef::var("session"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
            )
            .returning(["owned"]);
        let result: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(result["owned"] == 1, "unexpected session ownership count");
        super::show(client, engagement, &id).await
    }
}

const SESSION_PROPERTIES: [&str; 3] = ["key", "native_fields", "legacy_fields"];

fn decode(row: &Value) -> Result<(bool, Value)> {
    let (native, text) = match (row["native_fields"].as_str(), row["legacy_fields"].as_str()) {
        (Some(text), None) => (true, text),
        (None, Some(text)) => (false, text),
        _ => anyhow::bail!("invalid stored session fields"),
    };
    let fields: Value = serde_json::from_str(text)?;
    let id = fields["id"].as_str().context("missing session ID")?;
    ensure!(
        row["key"] == store::sha256_hex(id.as_bytes()),
        "stored session ID mismatch"
    );
    Ok((native, fields))
}

pub(super) async fn lookup(client: &Client, engagement: &str, id: &str) -> Result<Option<Value>> {
    let query = read_batch()
        .var_as("session", session_node(id))
        .var_as(
            "data",
            g().n(NodeRef::var("session"))
                .values(SESSION_PROPERTIES.to_vec()),
        )
        .var_as(
            "owner",
            g().n(NodeRef::var("session"))
                .in_(Some("HAS_SESSION"))
                .has_label("TinybrainEngagement")
                .values(vec!["id", "session_import_v1"]),
        )
        .returning(["data", "owner"]);
    let result: Value = client.query(QueryRequest::read(query)).send().await?;
    let rows = result["data"]
        .as_array()
        .context("invalid session response")?;
    if rows.is_empty() {
        return Ok(None);
    }
    let [row] = rows.as_slice() else {
        anyhow::bail!("ambiguous session ID")
    };
    let [owner]: [Value; 1] =
        serde_json::from_value(result["owner"].clone()).context("invalid session ownership")?;
    ensure!(owner["id"] == engagement, "session ownership mismatch");
    let (native, fields) = decode(row)?;
    ensure!(fields["id"] == id, "session ID mismatch");
    Ok(Some(if native {
        json!({"engagement_id":engagement,"session_id":id,"origin":"native","session":fields})
    } else {
        let source = owner["session_import_v1"]
            .as_str()
            .context("missing session import digest")?;
        json!({"engagement_id":engagement,"session_id":id,"source_sha256":source,"legacy_fields":fields})
    }))
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    #[arg(long)]
    task_type: Option<String>,
    #[arg(long)]
    status: Option<String>,
    #[arg(long,default_value_t=default_limit())]
    #[serde(default = "default_limit")]
    #[schemars(range(min = 1, max = 100))]
    limit: u32,
    #[arg(long, default_value_t = 0)]
    #[serde(default)]
    offset: u32,
}
fn default_limit() -> u32 {
    50
}

impl List {
    pub(crate) fn validate(&self) -> Result<()> {
        ensure!((1..=100).contains(&self.limit), "limit must be 1 to 100");
        Ok(())
    }

    pub(crate) async fn list(self, client: &Client, engagement: &str) -> Result<Value> {
        let read = read_batch()
            .var_as(
                "ids",
                g().n_with_label_where(
                    "TinybrainEngagement",
                    SourcePredicate::eq("id", engagement),
                )
                .out(Some("HAS_SESSION"))
                .has_label("Session")
                .id(),
            )
            .returning(["ids"]);
        #[derive(Deserialize)]
        struct Children {
            ids: Vec<u64>,
        }
        let children: Children = client.query(QueryRequest::read(read)).send().await?;
        let mut order = Vec::new();
        // Historical session filters and timestamps are inside their original payloads.
        // Keep only sort keys after decoding each batch, then load the selected page.
        for batch in children.ids.chunks(16) {
            let query = read_batch()
                .var_as(
                    "rows",
                    g().n(NodeRef::ids(batch.iter().copied()))
                        .values(SESSION_PROPERTIES.to_vec()),
                )
                .returning(["rows"]);
            #[derive(Deserialize)]
            struct Rows {
                rows: Vec<Value>,
            }
            let rows: Rows = client.query(QueryRequest::read(query)).send().await?;
            ensure!(rows.rows.len() == batch.len(), "missing session row");
            for row in rows.rows {
                let (_, fields) = decode(&row)?;
                if self
                    .task_type
                    .as_deref()
                    .is_some_and(|v| !v.is_empty() && fields["task_type"] != v)
                    || self
                        .status
                        .as_deref()
                        .is_some_and(|v| !v.is_empty() && fields["status"] != v)
                {
                    continue;
                }
                let created = fields
                    .get("created_at")
                    .or_else(|| fields.get("created"))
                    .and_then(Value::as_str);
                order.push((
                    Reverse(created.map(str::to_owned)),
                    fields["id"]
                        .as_str()
                        .context("missing session ID")?
                        .to_owned(),
                ));
            }
        }
        order.sort_unstable();
        let start = (self.offset as usize).min(order.len());
        let end = (start + self.limit as usize).min(order.len());
        let mut sessions = Vec::with_capacity(end - start);
        for (_, id) in &order[start..end] {
            sessions.push(super::show(client, engagement, id).await?);
        }
        Ok(
            json!({"engagement_id":engagement,"sessions":sessions,"next_offset":(end<order.len()).then_some(end)}),
        )
    }
}

pub(crate) async fn resume(client: &Client, engagement: &str, id: &str) -> Result<Value> {
    let session = super::show(client, engagement, id).await?;
    let tasks = TASK_PROGRESS
        .list_for_session(client, engagement, SessionPage::first(id), None, &session)
        .await?;
    let snapshots = CONTEXT_SNAPSHOTS
        .list_for_session(client, engagement, SessionPage::first(id), None, &session)
        .await?;
    Ok(json!({"session":session,"tasks":tasks,"snapshots":snapshots}))
}
