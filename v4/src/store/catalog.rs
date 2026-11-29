//! Read-only discovery over the existing Observation and Artifact graph.
use super::{validate_id, validate_source};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    /// Exact, case-sensitive acquisition source.
    #[arg(long, allow_hyphen_values = true)]
    source: Option<String>,
    /// SHA-256 of the original bytes, as 64 hexadecimal digits.
    #[arg(long)]
    sha256: Option<String>,
    /// Return observations with IDs strictly after this ID.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    /// Number of observations per page, from 1 to 100.
    #[arg(long, default_value_t = default_limit())]
    #[serde(default = "default_limit")]
    #[schemars(range(min = 1, max = 100))]
    limit: u32,
}

fn default_limit() -> u32 {
    20
}

impl List {
    pub(super) fn validate(&self) -> Result<()> {
        ensure!((1..=100).contains(&self.limit), "limit must be 1 to 100");
        if let Some(source) = &self.source {
            validate_source(source)?;
        }
        if let Some(digest) = &self.sha256 {
            ensure!(
                digest.len() == 64 && digest.bytes().all(|b| b.is_ascii_hexdigit()),
                "SHA-256 must contain exactly 64 hexadecimal digits"
            );
        }
        if let Some(after) = &self.after {
            validate_id(after)?;
        }
        Ok(())
    }
}

#[derive(Deserialize, Serialize)]
struct Entry {
    #[serde(rename(deserialize = "key", serialize = "observation_id"))]
    id: String,
    source: String,
    // Schema 1 stores acquisition times in Helix as decimal strings.
    #[serde(deserialize_with = "deserialize_millis")]
    ingested_unix_ms: u64,
}

fn deserialize_millis<'de, D: serde::Deserializer<'de>>(d: D) -> Result<u64, D::Error> {
    String::deserialize(d)?
        .parse()
        .map_err(serde::de::Error::custom)
}

#[derive(Deserialize)]
struct Rows {
    observations: Vec<Entry>,
}

#[derive(Serialize)]
pub(super) struct Page<'a> {
    engagement_id: &'a str,
    observations: Vec<Entry>,
    next_after: Option<String>,
}

pub(super) async fn list<'a>(
    client: &Client,
    engagement_id: &'a str,
    page: List,
) -> Result<Page<'a>> {
    let mut observations = match page.sha256 {
        Some(digest) => g()
            .n_with_label_where(
                "Artifact",
                SourcePredicate::eq("sha256", digest.to_ascii_lowercase()),
            )
            .in_(Some("CAPTURED_AS"))
            .has_label("Observation"),
        None => g().n_with_label("Observation"),
    };
    if let Some(source) = page.source {
        observations = observations.has("source", source);
    }
    if let Some(after) = page.after {
        observations = observations.where_(Predicate::gt("key", after));
    }
    let limit = page.limit as usize;
    let query = read_batch()
        .var_as(
            "observations",
            observations
                .order_by("key", Order::Asc)
                .limit(limit + 1)
                .values(vec!["key", "source", "ingested_unix_ms"]),
        )
        .returning(["observations"]);
    let Rows { mut observations } = client.query(QueryRequest::read(query)).send().await?;
    let next_after = if observations.len() > limit {
        observations.truncate(limit);
        Some(
            observations
                .last()
                .context("empty observation page")?
                .id
                .clone(),
        )
    } else {
        None
    };
    Ok(Page {
        engagement_id,
        observations,
        next_after,
    })
}
