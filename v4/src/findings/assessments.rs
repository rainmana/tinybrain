//! Interpretations attach to a specific decision and keep an independent append-only sequence.
use super::{
    Confidence, Role, default_limit, finding, original, owner_node, validate_author, validate_page,
};
use crate::{artifacts, store};
use anyhow::{Context, Result, ensure};
use clap::{Args, ValueEnum};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};

#[derive(Args, Deserialize, Serialize, PartialEq, Eq, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Create {
    finding_id: String,
    /// Exact lifecycle revision being assessed.
    #[arg(long)]
    revision: u32,
    /// Last assessment sequence seen on that revision. Use zero for the first assessment.
    #[arg(long)]
    base: u32,
    /// Stable lowercase local actor ID. Attribution is self-reported.
    #[arg(long)]
    author: String,
    #[arg(long, value_enum)]
    role: Role,
    #[arg(long, value_enum)]
    stance: Stance,
    #[arg(long, value_enum)]
    confidence: Confidence,
    /// Engagement-local acquisition ID of the cited native original.
    #[arg(long)]
    evidence: String,
    /// How the original supports or contradicts this particular decision.
    #[arg(long)]
    note: String,
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
enum Stance {
    Supports,
    Contradicts,
}

impl Create {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.finding_id)?;
        ensure!(self.revision > 0, "finding revision starts at 1");
        ensure!(self.base < u32::MAX, "assessment sequence exhausted");
        validate_author(&self.author)?;
        store::validate_id(&self.evidence)?;
        store::validate_source(&self.note)
    }
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    finding_id: String,
    /// Exact lifecycle revision being assessed.
    #[arg(long)]
    revision: u32,
    /// Return assessments strictly after this sequence number.
    #[arg(long, default_value_t = 0)]
    #[serde(default)]
    after: u32,
    #[arg(long, default_value_t=default_limit())]
    #[serde(default = "default_limit")]
    limit: u32,
}

impl List {
    pub(super) fn validate(&self) -> Result<()> {
        ensure!(self.revision > 0, "finding revision starts at 1");
        validate_page(&self.finding_id, self.limit)
    }
}

#[derive(Serialize, Deserialize)]
struct Assessment {
    sequence: u32,
    supersedes: Option<u32>,
    recorded_unix_ms: u64,
    evidence_sha256: String,
    #[serde(flatten)]
    input: Create,
}

fn decision(revision: u32) -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("finding"))
        .out(Some("HAS_FINDING_EVENT"))
        .has_label("FindingEventV1")
        .has("revision", i64::from(revision))
}

fn assessments() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("decision"))
        .out(Some("HAS_ASSESSMENT"))
        .has_label("FindingAssessmentV1")
}

async fn window(client: &Client, owner: &str, input: &List) -> Result<(u32, Vec<Assessment>)> {
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as("finding", finding(&input.finding_id))
        .var_as("decision", decision(input.revision))
        .var_as("targets", g().n(NodeRef::var("decision")).count())
        .var_as(
            "head",
            assessments()
                .order_by("sequence", Order::Desc)
                .limit(1)
                .values(vec!["sequence"]),
        )
        .var_as(
            "rows",
            assessments()
                .where_(Predicate::gt("sequence", i64::from(input.after)))
                .order_by("sequence", Order::Asc)
                .limit(input.limit as usize)
                .values(vec!["sequence", "record"]),
        )
        .returning(["targets", "head", "rows"]);
    let result: Value = client.query(QueryRequest::read(query)).send().await?;
    ensure!(
        result["targets"] == 1,
        "finding revision not found or ambiguous"
    );
    let head = read_sequence(&result["head"])?.unwrap_or(0);
    let mut rows = Vec::new();
    for row in result["rows"]
        .as_array()
        .context("invalid assessment rows")?
    {
        let assessment: Assessment =
            serde_json::from_str(row["record"].as_str().context("missing assessment")?)?;
        ensure!(
            row["sequence"] == assessment.sequence
                && u64::from(assessment.sequence) == u64::from(input.after) + rows.len() as u64 + 1
                && assessment.input.base.checked_add(1) == Some(assessment.sequence)
                && assessment.input.finding_id == input.finding_id
                && assessment.input.revision == input.revision,
            "assessment sequence or decision mismatch"
        );
        rows.push(assessment);
    }
    ensure!(
        rows.len() == head.saturating_sub(input.after).min(input.limit) as usize,
        "incomplete assessment history"
    );
    Ok((head, rows))
}

fn read_sequence(rows: &Value) -> Result<Option<u32>> {
    match rows
        .as_array()
        .context("invalid assessment sequence")?
        .as_slice()
    {
        [] => Ok(None),
        [row] => Ok(Some(serde_json::from_value(row["sequence"].clone())?)),
        _ => anyhow::bail!("ambiguous assessment sequence"),
    }
}

pub(super) async fn list(client: &Client, owner: &str, input: List) -> Result<Value> {
    let (head, rows) = window(client, owner, &input).await?;
    let next = rows.last().map(|r| r.sequence).filter(|r| *r < head);
    Ok(
        json!({"format":"tinybrain.finding.assessments.v1","engagement_id":owner,
        "finding_id":input.finding_id,"revision":input.revision,"latest_sequence":head,"assessments":rows,"next_after":next}),
    )
}

pub(super) async fn append(
    root: &Path,
    client: &Client,
    owner: &str,
    input: Create,
) -> Result<Value> {
    let page = List {
        finding_id: input.finding_id.clone(),
        revision: input.revision,
        after: input.base,
        limit: 1,
    };
    let (head, rows) = window(client, owner, &page).await?;
    ensure!(
        input.base <= head,
        "assessment base is ahead of the stored sequence"
    );
    // Both the byte verification and graph commit run under the exclusive engagement lock.
    let (source, _) = artifacts::open_verified(root, client, owner, &input.evidence).await?;
    let digest = source["sha256"]
        .as_str()
        .context("missing acquisition digest")?;
    let receipt = |row: &Assessment, created| json!({"format":"tinybrain.finding.assessment.v1","engagement_id":owner,"assessment":row,"created":created});
    if let Some(previous) = rows.first() {
        ensure!(
            previous.input == input && previous.evidence_sha256 == digest,
            "assessment revision conflict"
        );
        return Ok(receipt(previous, false));
    }

    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as("finding", finding(&input.finding_id))
        .var_as("decision", decision(input.revision))
        .var_as(
            "prior",
            assessments()
                .has("author", input.author.as_str())
                .order_by("sequence", Order::Desc)
                .limit(1)
                .values(vec!["sequence"]),
        )
        .returning(["prior"]);
    let result: Value = client.query(QueryRequest::read(query)).send().await?;
    let assessment = Assessment {
        sequence: input.base + 1,
        supersedes: read_sequence(&result["prior"])?,
        recorded_unix_ms: SystemTime::now()
            .duration_since(UNIX_EPOCH)?
            .as_millis()
            .try_into()?,
        evidence_sha256: digest.to_owned(),
        input,
    };
    let props: Vec<(&str, PropertyValue)> = vec![
        ("author", assessment.input.author.as_str().into()),
        ("sequence", i64::from(assessment.sequence).into()),
        ("record", serde_json::to_string(&assessment)?.into()),
    ];
    let write = write_batch()
        .var_as("owner", owner_node(owner))
        .var_as("finding", finding(&assessment.input.finding_id))
        .var_as("decision", decision(assessment.input.revision))
        .var_as("original", original(&assessment.input.evidence))
        .var_as("assessment", g().add_n("FindingAssessmentV1", props))
        .var_as(
            "linked",
            g().n(NodeRef::var("decision"))
                .add_e(
                    "HAS_ASSESSMENT",
                    NodeRef::var("assessment"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        )
        .var_as(
            "cited",
            g().n(NodeRef::var("assessment"))
                .add_e(
                    "CITES_ORIGINAL",
                    NodeRef::var("original"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        )
        .returning(["linked", "cited"]);
    let saved: Value = client.query(QueryRequest::write(write)).send().await?;
    ensure!(
        saved == json!({"linked":1,"cited":1}),
        "unexpected assessment or citation link count"
    );
    Ok(receipt(&assessment, true))
}
