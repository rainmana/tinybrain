//! Source coordinates are attributed metadata. Only a verified local acquisition supplies bytes.
use super::{
    Decision, Edit, Kind, Page, Subject, append, ordered, original, owner_node, split_page,
    subjects,
};
use crate::{artifacts, migration::stream_and_hash, store};
use anyhow::{Context, Result, bail, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use clap::Args;
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    io::{BufRead, BufReader, Read, Seek, SeekFrom},
    path::Path,
};

#[derive(Args, Serialize, Deserialize, PartialEq, Eq)]
struct Coordinates {
    /// Engagement-local repository ID, shared across revisions.
    #[arg(long)]
    repository_id: String,
    /// Immutable display name for the repository.
    #[arg(long)]
    repository_name: String,
    /// Full lowercase Git commit ID, SHA-1 or SHA-256.
    #[arg(long)]
    commit: String,
    /// Relative slash-separated path in that commit. Never opened on disk.
    #[arg(long)]
    path: String,
    /// First line, counted from one.
    #[arg(long)]
    start_line: u32,
    /// Last line, inclusive.
    #[arg(long)]
    end_line: u32,
    /// Optional attributed function or qualified symbol.
    #[arg(long)]
    symbol: Option<String>,
    /// Acquisition of the entire source file in this engagement.
    #[arg(long)]
    source_id: String,
}

#[derive(Args)]
pub(crate) struct Locate {
    finding_id: String,
    /// Stable ID for this exact location at this revision.
    subject_id: String,
    #[command(flatten)]
    coordinates: Coordinates,
    #[command(flatten)]
    decision: Decision,
}

#[derive(Serialize, Deserialize, PartialEq, Eq)]
pub(super) struct Location {
    #[serde(flatten)]
    coordinates: Coordinates,
    source_sha256: String,
    range_sha256: String,
    byte_offset: u64,
    byte_length: u64,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Source {
    subject_id: String,
}

impl Source {
    pub(crate) fn validate(&self) -> Result<()> {
        store::validate_id(&self.subject_id)
    }
}

#[derive(Args, Deserialize, JsonSchema)]
pub(super) struct Filters {
    #[arg(long)]
    repository_id: Option<String>,
    #[arg(long)]
    commit: Option<String>,
    #[arg(long)]
    path: Option<String>,
    #[arg(long)]
    symbol: Option<String>,
}

fn validate_commit(commit: &str) -> Result<()> {
    ensure!(
        matches!(commit.len(), 40 | 64)
            && commit
                .bytes()
                .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
            && commit.bytes().any(|b| b != b'0'),
        "expected a full lowercase Git commit ID"
    );
    Ok(())
}

fn validate_path(path: &str) -> Result<()> {
    store::validate_source(path)?;
    ensure!(
        !path.contains(['\\', ':'])
            && !path.chars().any(char::is_control)
            && path.split('/').all(|s| !matches!(s, "" | "." | "..")),
        "expected a repository-relative path with slash separators"
    );
    Ok(())
}

impl Filters {
    pub(super) fn validate(&self, kind: Option<Kind>) -> Result<()> {
        if let Some(id) = &self.repository_id {
            store::validate_id(id)?;
        }
        if let Some(commit) = &self.commit {
            validate_commit(commit)?;
        }
        if let Some(path) = &self.path {
            validate_path(path)?;
        }
        if let Some(symbol) = &self.symbol {
            store::validate_source(symbol)?;
        }
        ensure!(
            kind.is_none_or(|k| k == Kind::Code) || self.fields().next().is_none(),
            "source filters apply only to code subjects"
        );
        Ok(())
    }

    fn fields(&self) -> impl Iterator<Item = (&'static str, &str)> {
        [
            ("repository_id", &self.repository_id),
            ("commit", &self.commit),
            ("path", &self.path),
            ("symbol", &self.symbol),
        ]
        .into_iter()
        .filter_map(|(key, value)| value.as_deref().map(|v| (key, v)))
    }

    pub(super) fn apply(
        &self,
        nodes: Traversal<OnNodes, ReadOnly>,
    ) -> Traversal<OnNodes, ReadOnly> {
        self.fields()
            .fold(nodes, |q, (key, value)| q.has(key, value))
    }
}

impl Locate {
    pub(crate) fn validate(&self) -> Result<()> {
        store::validate_id(&self.finding_id)?;
        store::validate_id(&self.subject_id)?;
        self.coordinates.validate()?;
        self.decision.validate()
    }
}

impl Coordinates {
    fn validate(&self) -> Result<()> {
        store::validate_id(&self.repository_id)?;
        store::validate_source(&self.repository_name)?;
        validate_commit(&self.commit)?;
        validate_path(&self.path)?;
        if let Some(symbol) = &self.symbol {
            store::validate_source(symbol)?;
        }
        store::validate_id(&self.source_id)?;
        ensure!(
            self.start_line > 0 && self.end_line >= self.start_line,
            "expected a positive inclusive line range"
        );
        Ok(())
    }

    // Count LF delimiters without buffering entire lines. The last LF does not
    // invent an extra empty line. Preserve the exact bytes including CRLF.
    async fn resolve(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<(Location, Vec<u8>)> {
        let (receipt, file) =
            artifacts::open_verified(root, client, owner, &self.source_id).await?;
        let mut reader = BufReader::new(file);
        let mut byte_offset = 0;
        let mut byte_length = 0;
        for line in 1..=self.end_line {
            let n = reader.skip_until(b'\n')? as u64;
            ensure!(n > 0, "line range exceeds source");
            if line < self.start_line {
                byte_offset += n;
            } else {
                byte_length += n;
                ensure!(
                    byte_length <= store::MAX_INLINE as u64,
                    "source range exceeds 1 MiB"
                );
            }
        }
        reader.seek(SeekFrom::Start(byte_offset))?;
        let mut bytes = Vec::with_capacity(byte_length as usize);
        let (n, range_sha256) = stream_and_hash(reader.take(byte_length), &mut bytes)?;
        ensure!(n == byte_length, "source range incomplete");
        let source_sha256 = receipt["sha256"]
            .as_str()
            .context("missing source digest")?
            .to_owned();
        Ok((
            Location {
                coordinates: self,
                source_sha256,
                range_sha256,
                byte_offset,
                byte_length,
            },
            bytes,
        ))
    }
}

pub(crate) async fn locate(
    root: &Path,
    client: &Client,
    owner: &str,
    input: Locate,
) -> Result<Value> {
    let (location, _) = input.coordinates.resolve(root, client, owner).await?;
    let coords = &location.coordinates;
    let subject = Subject {
        subject_id: input.subject_id,
        kind: Kind::Code,
        name: coords.symbol.as_ref().unwrap_or(&coords.path).clone(),
        version: None,
        location: Some(Box::new(location)),
    };
    append(
        root,
        client,
        owner,
        Edit {
            finding_id: input.finding_id,
            subject,
            decision: input.decision,
        },
    )
    .await
}

pub(crate) async fn source(
    root: &Path,
    client: &Client,
    owner: &str,
    input: Source,
) -> Result<Value> {
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "rows",
            subjects()
                .has("key", input.subject_id.as_str())
                .has("kind", "code")
                .limit(2)
                .values(vec!["record"]),
        )
        .returning(["rows"]);
    let result: Value = client.query(QueryRequest::read(query)).send().await?;
    let [row] = result["rows"]
        .as_array()
        .context("invalid code query")?
        .as_slice()
    else {
        bail!("code subject not found")
    };
    let subject: Subject =
        serde_json::from_str(row["record"].as_str().context("missing subject")?)?;
    ensure!(
        subject.subject_id == input.subject_id && subject.kind == Kind::Code,
        "code subject identity mismatch"
    );
    let location = subject.location.context("missing code location")?;
    location.coordinates.validate()?;
    let (verified, bytes) = location.coordinates.resolve(root, client, owner).await?;
    ensure!(
        verified.source_sha256 == location.source_sha256
            && verified.range_sha256 == location.range_sha256
            && verified.byte_offset == location.byte_offset
            && verified.byte_length == location.byte_length,
        "source range integrity mismatch"
    );
    Ok(
        json!({"format":"tinybrain.finding.source.v1","engagement_id":owner,"subject_id":input.subject_id,"location":verified,"content_base64":STANDARD.encode(bytes)}),
    )
}

fn repos() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("owner"))
        .out(Some("HAS_REPOSITORY"))
        .has_label("RepositoryV1")
}

pub(crate) async fn repositories(client: &Client, owner: &str, page: Page) -> Result<Value> {
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "rows",
            ordered(repos(), "repository_id", &page)
                .values(vec!["repository_id", "repository_name"]),
        )
        .returning(["rows"]);
    let mut result: Value = client.query(QueryRequest::read(query)).send().await?;
    let (entries, next) = split_page(&mut result, "repository_id", page.limit)?;
    Ok(json!({"engagement_id":owner,"repositories":entries,"next_after":next}))
}

impl Location {
    pub(super) fn index_fields(&self) -> Vec<(&'static str, &str)> {
        let c = &self.coordinates;
        let mut fields = vec![
            ("repository_id", c.repository_id.as_str()),
            ("commit", c.commit.as_str()),
            ("path", c.path.as_str()),
        ];
        if let Some(symbol) = &c.symbol {
            fields.push(("symbol", symbol.as_str()));
        }
        fields
    }

    // Called under the same engagement writer lock as the link append.
    pub(super) async fn check_repository(&self, client: &Client, owner: &str) -> Result<bool> {
        let c = &self.coordinates;
        let query = read_batch()
            .var_as("owner", owner_node(owner))
            .var_as(
                "rows",
                repos()
                    .has("repository_id", c.repository_id.as_str())
                    .limit(2)
                    .values(vec!["repository_name"]),
            )
            .returning(["rows"]);
        let result: Value = client.query(QueryRequest::read(query)).send().await?;
        match result["rows"]
            .as_array()
            .context("invalid repository query")?
            .as_slice()
        {
            [] => Ok(true),
            [row] => {
                ensure!(
                    row["repository_name"] == c.repository_name,
                    "repository ID already has a different name"
                );
                Ok(false)
            }
            _ => bail!("duplicate repository ID"),
        }
    }

    pub(super) fn connect(&self, batch: WriteBatch, new_repository: bool) -> WriteBatch {
        let c = &self.coordinates;
        let batch = if new_repository {
            batch
                .var_as(
                    "repository",
                    g().add_n(
                        "RepositoryV1",
                        vec![
                            ("repository_id", c.repository_id.as_str()),
                            ("repository_name", c.repository_name.as_str()),
                        ],
                    ),
                )
                .var_as(
                    "registered",
                    g().n(NodeRef::var("owner")).add_e(
                        "HAS_REPOSITORY",
                        NodeRef::var("repository"),
                        Vec::<(&str, &str)>::new(),
                    ),
                )
        } else {
            batch.var_as(
                "repository",
                repos().has("repository_id", c.repository_id.as_str()),
            )
        };
        batch
            .var_as("source", original(&c.source_id))
            .var_as(
                "located",
                g().n(NodeRef::var("repository")).add_e(
                    "HAS_LOCATION",
                    NodeRef::var("subject"),
                    Vec::<(&str, &str)>::new(),
                ),
            )
            .var_as(
                "anchored",
                g().n(NodeRef::var("subject")).add_e(
                    "FROM_SOURCE",
                    NodeRef::var("source"),
                    Vec::<(&str, &str)>::new(),
                ),
            )
    }
}
