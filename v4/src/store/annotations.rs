//! Attributed, append-only interpretations scoped through the original observation.
use super::{retrieve, sha256_hex, validate_id};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::time::{SystemTime, UNIX_EPOCH};

pub(crate) const MAX_TEXT: usize = 8192;
pub(crate) const DEFAULT_LIMIT: u32 = 16;
const MAX_PAGE: u32 = 32;

#[derive(
    Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, JsonSchema, clap::ValueEnum,
)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Kind {
    Analyst,
    Ai,
}

#[derive(Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Edit {
    pub observation_id: String,
    pub annotation_id: String,
    /// Revision being edited. Use zero to create a named annotation.
    pub base: u32,
    pub kind: Kind,
    pub author: String,
    pub text: String,
}

#[derive(Deserialize, JsonSchema, clap::Args)]
#[serde(deny_unknown_fields)]
pub(crate) struct History {
    pub observation_id: String,
    pub annotation_id: String,
    /// Return revisions strictly after this number.
    #[serde(default)]
    #[arg(long, default_value_t = 0)]
    pub after: u32,
    #[serde(default = "default_limit")]
    #[arg(long, default_value_t = DEFAULT_LIMIT)]
    pub limit: u32,
}

#[derive(Deserialize, JsonSchema, clap::Args)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    pub observation_id: String,
    /// Return annotation IDs strictly after this ID, in ascending order.
    #[arg(long)]
    pub after: Option<String>,
    #[serde(default = "default_limit")]
    #[arg(long, default_value_t = DEFAULT_LIMIT)]
    pub limit: u32,
}

fn default_limit() -> u32 {
    DEFAULT_LIMIT
}

fn validate_limit(limit: u32) -> Result<()> {
    ensure!(
        (1..=MAX_PAGE).contains(&limit),
        "limit must be 1 to {MAX_PAGE}"
    );
    Ok(())
}

impl Edit {
    pub fn validate(&self) -> Result<()> {
        validate_id(&self.observation_id)?;
        validate_id(&self.annotation_id)?;
        ensure!(self.base < u32::MAX, "revision number exhausted");
        ensure!(
            !self.author.trim().is_empty() && self.author.len() <= 256,
            "author must contain 1 to 256 bytes"
        );
        ensure!(
            !self.text.trim().is_empty() && self.text.len() <= MAX_TEXT,
            "annotation text must contain 1 to {MAX_TEXT} UTF-8 bytes"
        );
        Ok(())
    }
}
impl History {
    pub fn validate(&self) -> Result<()> {
        validate_id(&self.observation_id)?;
        validate_id(&self.annotation_id)?;
        validate_limit(self.limit)
    }
}
impl List {
    pub fn validate(&self) -> Result<()> {
        validate_id(&self.observation_id)?;
        if let Some(after) = &self.after {
            validate_id(after)?;
        }
        validate_limit(self.limit)
    }
}

fn observation(id: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n_with_label_where("Observation", SourcePredicate::eq("key", id))
}
fn linked_annotation(id: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("obs"))
        .out(Some("HAS_ANNOTATION"))
        .has("key", id)
}

#[derive(Serialize, Deserialize)]
struct Revision {
    number: u32,
    kind: Kind,
    author: String,
    text: String,
    recorded_unix_ms: u64,
    previous_sha256: Option<String>,
    sha256: String,
}

struct Scope<'a> {
    engagement: &'a str,
    observation: &'a str,
    annotation: &'a str,
    evidence: String,
}

impl Scope<'_> {
    fn digest(&self, r: &Revision) -> Result<String> {
        Ok(sha256_hex(&serde_json::to_vec(&(
            "tinybrain.annotation.v1",
            self.engagement,
            self.observation,
            self.annotation,
            &self.evidence,
            r.number,
            r.kind,
            &r.author,
            &r.text,
            r.recorded_unix_ms,
            &r.previous_sha256,
        ))?))
    }
}

async fn scope<'a>(
    client: &Client,
    engagement: &'a str,
    observation: &'a str,
    annotation: &'a str,
) -> Result<Scope<'a>> {
    let original = retrieve(client, observation)
        .await?
        .context("observation not found")?;
    Ok(Scope {
        engagement,
        observation,
        annotation,
        evidence: original.sha256,
    })
}

// The writer calls this under the same exclusive engagement lock as the commit.
// Schema-1 observations created before annotations have no HAS_ANNOTATION edges.
async fn window(
    client: &Client,
    scope: &Scope<'_>,
    after: u32,
    limit: u32,
) -> Result<(Option<u32>, Vec<Revision>)> {
    let batch = read_batch()
        .var_as("obs", observation(scope.observation))
        .var_as("ann", linked_annotation(scope.annotation))
        .var_as(
            "head",
            g().n(NodeRef::var("ann")).values(vec!["latest_revision"]),
        )
        .var_as(
            "rows",
            g().n(NodeRef::var("ann"))
                .out(Some("HAS_REVISION"))
                .where_(Predicate::gt("number", i64::from(after)))
                .order_by("number", Order::Asc)
                .limit(limit as usize)
                .values(vec![
                    "number",
                    "kind",
                    "author",
                    "text",
                    "recorded_unix_ms",
                    "previous_sha256",
                    "sha256",
                ]),
        )
        .returning(["head", "rows"]);
    let reply: Value = client.query(QueryRequest::read(batch)).send().await?;
    let heads = reply["head"]
        .as_array()
        .context("invalid annotation header")?;
    let head: Option<u32> = match heads.as_slice() {
        [] => None,
        [one] => Some(serde_json::from_value(one["latest_revision"].clone())?),
        _ => anyhow::bail!("duplicate annotation headers"),
    };
    ensure!(head != Some(0), "invalid annotation head");
    let rows: Vec<Revision> = serde_json::from_value(reply["rows"].clone())?;
    let expected = head.unwrap_or(0).saturating_sub(after).min(limit);
    ensure!(
        rows.len() == expected as usize,
        "annotation history is incomplete"
    );
    for (i, row) in rows.iter().enumerate() {
        ensure!(
            row.number == after + i as u32 + 1 && row.sha256 == scope.digest(row)?,
            "annotation revision integrity check failed"
        );
        ensure!(
            (row.number == 1) == row.previous_sha256.is_none(),
            "invalid revision predecessor"
        );
        if i > 0 {
            ensure!(
                row.previous_sha256.as_ref() == Some(&rows[i - 1].sha256),
                "broken annotation revision chain"
            );
        }
    }
    Ok((head, rows))
}

pub(super) async fn append(client: &Client, engagement: &str, edit: Edit) -> Result<Value> {
    let sc = scope(
        client,
        engagement,
        &edit.observation_id,
        &edit.annotation_id,
    )
    .await?;
    let (head, rows) = window(client, &sc, edit.base.saturating_sub(1), 2).await?;
    let number = edit.base + 1;
    let receipt = |r: &Revision, created| {
        json!({"engagement_id":engagement,
        "observation_id":sc.observation,"annotation_id":sc.annotation,"evidence_sha256":sc.evidence,
        "number":r.number,"sha256":r.sha256,"created":created})
    };
    if let Some(existing) = rows.iter().find(|r| r.number == number) {
        ensure!(
            existing.kind == edit.kind
                && existing.author == edit.author
                && existing.text == edit.text,
            "revision conflict: that revision already has different content or attribution"
        );
        return Ok(receipt(existing, false));
    }
    ensure!(
        edit.base == head.unwrap_or(0),
        "revision conflict: current revision is {}",
        head.unwrap_or(0)
    );
    let mut revision = Revision {
        number,
        kind: edit.kind,
        author: edit.author,
        text: edit.text,
        recorded_unix_ms: SystemTime::now()
            .duration_since(UNIX_EPOCH)?
            .as_millis()
            .try_into()?,
        previous_sha256: rows.last().map(|r| r.sha256.clone()),
        sha256: String::new(),
    };
    revision.sha256 = sc.digest(&revision)?;
    let revision_props: Vec<(&str, PropertyValue)> = vec![
        ("number", i64::from(number).into()),
        (
            "kind",
            match revision.kind {
                Kind::Analyst => "analyst",
                Kind::Ai => "ai",
            }
            .into(),
        ),
        ("author", revision.author.as_str().into()),
        ("text", revision.text.as_str().into()),
        (
            "recorded_unix_ms",
            i64::try_from(revision.recorded_unix_ms)?.into(),
        ),
        ("sha256", revision.sha256.as_str().into()),
        (
            "previous_sha256",
            revision
                .previous_sha256
                .as_deref()
                .map(PropertyValue::from)
                .unwrap_or(PropertyValue::Null),
        ),
    ];
    let batch = write_batch().var_as("obs", observation(sc.observation));
    let batch = if head.is_some() {
        batch.var_as(
            "ann",
            linked_annotation(sc.annotation).set_property("latest_revision", i64::from(number)),
        )
    } else {
        batch
            .var_as(
                "ann",
                g().add_n(
                    "Annotation",
                    vec![
                        ("key", PropertyValue::from(sc.annotation)),
                        ("latest_revision", i64::from(number).into()),
                    ],
                ),
            )
            .var_as(
                "attachment",
                g().n(NodeRef::var("obs")).add_e(
                    "HAS_ANNOTATION",
                    NodeRef::var("ann"),
                    Vec::<(&str, &str)>::new(),
                ),
            )
    };
    let write = batch
        .var_as("revision", g().add_n("AnnotationRevision", revision_props))
        .var_as(
            "links",
            g().n(NodeRef::var("ann"))
                .add_e(
                    "HAS_REVISION",
                    NodeRef::var("revision"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        )
        .returning(["links"]);
    let saved: Value = client.query(QueryRequest::write(write)).send().await?;
    ensure!(
        saved == json!({"links":1}),
        "unexpected annotation write result; retry using the same base"
    );
    Ok(receipt(&revision, true))
}

pub(super) async fn history(client: &Client, engagement: &str, page: History) -> Result<Value> {
    let sc = scope(
        client,
        engagement,
        &page.observation_id,
        &page.annotation_id,
    )
    .await?;
    // Include the cursor revision to verify the hash link across page boundaries.
    let overlap = u32::from(page.after > 0);
    let (head, mut revisions) =
        window(client, &sc, page.after - overlap, page.limit + overlap).await?;
    if overlap != 0 && !revisions.is_empty() {
        revisions.remove(0);
    }
    let head = head.context("annotation not found")?;
    let next = revisions.last().map(|r| r.number).filter(|n| *n < head);
    Ok(
        json!({"engagement_id":engagement,"observation_id":sc.observation,"annotation_id":sc.annotation,
              "evidence_sha256":sc.evidence,"latest_revision":head,"revisions":revisions,"next_after":next}),
    )
}

pub(super) async fn list(client: &Client, engagement: &str, page: List) -> Result<Value> {
    let original = retrieve(client, &page.observation_id)
        .await?
        .context("observation not found")?;
    let mut notes = g().n(NodeRef::var("obs")).out(Some("HAS_ANNOTATION"));
    if let Some(after) = page.after {
        notes = notes.where_(Predicate::gt("key", after));
    }
    let batch = read_batch()
        .var_as("obs", observation(&page.observation_id))
        .var_as(
            "items",
            notes
                .order_by("key", Order::Asc)
                .limit(page.limit as usize + 1)
                .values(vec!["key", "latest_revision"]),
        )
        .returning(["items"]);
    let mut reply: Value = client.query(QueryRequest::read(batch)).send().await?;
    let items = reply["items"]
        .as_array_mut()
        .context("invalid annotation list")?;
    let next = if items.len() > page.limit as usize {
        items.truncate(page.limit as usize);
        Some(
            items.last().context("missing annotation")?["key"]
                .as_str()
                .context("invalid annotation ID")?,
        )
    } else {
        None
    };
    Ok(
        json!({"engagement_id":engagement,"observation_id":page.observation_id,"evidence_sha256":original.sha256,
              "annotations":items,"next_after":next}),
    )
}
