//! An immutable claim and competing reviews of exact finding decisions.
//! A review never writes to a finding or changes the status of a claim.
use super::{
    Confidence, Reference, Role, default_limit, finding, links, owner_node, research, subjects,
    validate_author, validate_page,
};
use crate::store;
use anyhow::{Context, Result, bail, ensure};
use clap::{Args, Subcommand, ValueEnum};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};

#[derive(Subcommand)]
pub(crate) enum Command {
    /// Register a new claim and its first attributed review.
    Propose {
        hypothesis_id: String,
        /// The claim remains fixed for the entire review history.
        #[arg(long)]
        claim: String,
        #[command(flatten)]
        opinion: Opinion,
        #[command(flatten)]
        references: References,
    },
    /// Add an opinion without overwriting other reviewers or changing the claim.
    Review(ReviewInput),
    /// List hypotheses by ID, optionally from the perspective of a cited finding.
    List(List),
    /// Read the claim and attributed reviews in sequence order.
    History(History),
    /// Recheck one review's finding decisions and original file digests.
    Verify(Verify),
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
enum Stance {
    Supports,
    Contradicts,
    Uncertain,
}

#[derive(Args, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
pub(crate) struct Opinion {
    /// Lowercase local actor ID. Attribution is self-reported.
    #[arg(long)]
    author: String,
    #[arg(long, value_enum)]
    role: Role,
    /// Overall judgment of this claim, independent of individual citation directions.
    #[arg(long, value_enum)]
    stance: Stance,
    #[arg(long, value_enum)]
    confidence: Confidence,
    /// Explain the interpretation and any uncertainty.
    #[arg(long)]
    note: String,
}

#[derive(Args, Deserialize, JsonSchema)]
pub(crate) struct References {
    /// Decisions supporting the claim. Repeat to cite additional decisions.
    #[arg(long, value_name = "FINDING_ID@REVISION")]
    #[serde(default)]
    supports: Vec<Reference>,
    /// Decisions contradicting the claim. Repeat to cite additional decisions.
    #[arg(long, value_name = "FINDING_ID@REVISION")]
    #[serde(default)]
    contradicts: Vec<Reference>,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct ReviewInput {
    hypothesis_id: String,
    /// Last review sequence seen, including the initial proposal.
    #[arg(long)]
    #[schemars(range(min = 1))]
    base: u32,
    #[command(flatten)]
    #[serde(flatten)]
    opinion: Opinion,
    #[command(flatten)]
    #[serde(flatten)]
    references: References,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    /// Include a claim if any review cites this finding.
    #[arg(long)]
    finding_id: Option<String>,
    #[command(flatten)]
    #[serde(flatten)]
    page: subjects::Page,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct History {
    hypothesis_id: String,
    #[arg(long, default_value_t = 0)]
    #[serde(default)]
    after: u32,
    #[arg(long, default_value_t = default_limit())]
    #[serde(default = "default_limit")]
    #[schemars(range(min = 1, max = 100))]
    limit: u32,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Verify {
    hypothesis_id: String,
    #[arg(long)]
    #[schemars(range(min = 1))]
    sequence: u32,
}

impl References {
    fn validate(&self, id: &str, opinion: &Opinion) -> Result<()> {
        store::validate_id(id)?;
        validate_author(&opinion.author)?;
        store::validate_source(&opinion.note)?;
        ensure!(
            (1..=16).contains(&(self.supports.len() + self.contradicts.len())),
            "cite 1 to 16 finding decisions"
        );
        let mut seen = BTreeSet::new();
        for target in self.supports.iter().chain(&self.contradicts) {
            store::validate_id(&target.finding_id)?;
            ensure!(target.revision > 0, "finding revision starts at 1");
            ensure!(
                seen.insert(target),
                "each finding decision may appear only once per review"
            );
        }
        Ok(())
    }
}

impl Command {
    pub(crate) fn writes(&self) -> bool {
        matches!(self, Self::Propose { .. } | Self::Review(_))
    }

    pub(crate) fn validate(&self) -> Result<()> {
        match self {
            Self::Propose {
                hypothesis_id,
                claim,
                opinion,
                references,
            } => {
                store::validate_source(claim)?;
                references.validate(hypothesis_id, opinion)
            }
            Self::Review(review) => {
                ensure!(
                    review.base > 0 && review.base < u32::MAX,
                    "invalid hypothesis review base"
                );
                review
                    .references
                    .validate(&review.hypothesis_id, &review.opinion)
            }
            Self::List(input) => {
                if let Some(id) = &input.finding_id {
                    store::validate_id(id)?;
                }
                input.page.validate()
            }
            Self::History(input) => validate_page(&input.hypothesis_id, input.limit),
            Self::Verify(input) => {
                ensure!(input.sequence > 0, "review sequence starts at 1");
                store::validate_id(&input.hypothesis_id)
            }
        }
    }

    pub(crate) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        match self {
            Self::Propose {
                hypothesis_id,
                claim,
                opinion,
                references,
            } => {
                append(
                    root,
                    client,
                    owner,
                    Some(claim),
                    ReviewInput {
                        hypothesis_id,
                        base: 0,
                        opinion,
                        references,
                    },
                )
                .await
            }
            Self::Review(review) => append(root, client, owner, None, review).await,
            Self::List(input) => list(client, owner, input).await,
            Self::History(input) => {
                let (claim, head, rows) = window(
                    client,
                    owner,
                    &input.hypothesis_id,
                    Window::History {
                        after: input.after,
                        limit: input.limit,
                    },
                )
                .await?;
                let claim = claim.context("hypothesis not found")?;
                let next = rows.last().map(|r| r.sequence).filter(|s| *s < head);
                Ok(
                    json!({"format":"tinybrain.hypothesis.history.v1","engagement_id":owner,
                    "hypothesis_id":input.hypothesis_id,"claim":claim,"latest_sequence":head,
                    "reviews":rows,"next_after":next}),
                )
            }
            Self::Verify(input) => {
                let mut originals = BTreeMap::new();
                let (_, row) = verified_review(
                    root,
                    client,
                    owner,
                    &input.hypothesis_id,
                    input.sequence,
                    &mut originals,
                )
                .await?;
                Ok(
                    json!({"format":"tinybrain.hypothesis.verification.v1","engagement_id":owner,
                    "hypothesis_id":input.hypothesis_id,"sequence":row.sequence,
                    "verified_originals":originals.len(),"verified_citations":row.citations}),
                )
            }
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
enum Direction {
    Supports,
    Contradicts,
}

#[derive(PartialEq, Eq, Serialize, Deserialize)]
struct Citation {
    #[serde(flatten)]
    target: Reference,
    direction: Direction,
    evidence_id: String,
    evidence_sha256: String,
}

#[derive(Serialize, Deserialize)]
pub(super) struct Review {
    hypothesis_id: String,
    sequence: u32,
    supersedes: Option<u32>,
    recorded_unix_ms: u64,
    #[serde(flatten)]
    opinion: Opinion,
    citations: Vec<Citation>,
}

impl Review {
    // A decision and its interpretation are separate. Distinct revisions
    // may even cite the same original, so never join on the file digest.
    pub(super) fn compare(&self, other: &Self) -> Result<(&'static str, Vec<Value>)> {
        let relation = match (self.opinion.stance, other.opinion.stance) {
            (a, b) if a == b => "unchanged",
            (Stance::Uncertain, _) | (_, Stance::Uncertain) => "uncertainty_changed",
            _ => "opposed",
        };
        let mut pairs = BTreeMap::new();
        for (side, review) in [self, other].into_iter().enumerate() {
            for citation in &review.citations {
                let pair = pairs.entry(&citation.target).or_insert([None, None]);
                ensure!(
                    pair[side].replace(citation).is_none(),
                    "duplicate hypothesis citation"
                );
            }
        }
        let mut rows = Vec::new();
        for (target, [before, after]) in pairs {
            let citation = before.or(after).context("missing hypothesis citation")?;
            let before = before.map(|c| c.direction);
            let after = after.map(|c| c.direction);
            let change = match (before, after) {
                (None, _) => "added",
                (_, None) => "removed",
                (Some(a), Some(b)) if a != b => "reversed",
                _ => "unchanged",
            };
            rows.push(json!({
                "finding_id":target.finding_id, "revision":target.revision,
                "evidence_id":citation.evidence_id, "evidence_sha256":citation.evidence_sha256,
                "before":before, "after":after, "change":change
            }));
        }
        Ok((relation, rows))
    }

    async fn verify_citations(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        originals: &mut BTreeMap<String, String>,
    ) -> Result<()> {
        for citation in &self.citations {
            let verified = resolve(
                root,
                client,
                owner,
                citation.target.clone(),
                citation.direction,
                originals,
            )
            .await?;
            ensure!(verified == *citation, "hypothesis citation mismatch");
        }
        Ok(())
    }

    fn references(&self, direction: Direction) -> Vec<&Reference> {
        self.citations
            .iter()
            .filter(|citation| citation.direction == direction)
            .map(|citation| &citation.target)
            .collect()
    }
}

pub(super) async fn search(
    root: &Path,
    client: &Client,
    owner: &str,
    id: &str,
    filters: &research::Filters,
) -> Result<Option<Value>> {
    let (claim, _, mut rows) = window(client, owner, id, Window::Latest).await?;
    let claim = claim.context("hypothesis not found")?;
    let review = rows.pop().context("hypothesis review not found")?;
    // The latest opinion is attributed to its reviewer. The author on the
    // hypothesis node is the original proposer and may be a different actor.
    let opinion = &review.opinion;
    if !filters.actor(&opinion.author, opinion.role) || !filters.text(&[id, &claim, &opinion.note])
    {
        return Ok(None);
    }
    review
        .verify_citations(root, client, owner, &mut BTreeMap::new())
        .await?;
    let digest = links::hypothesis_digest(owner, id, &claim, &review)?;
    Ok(Some(json!({
        "claim":claim, "author":opinion.author, "role":opinion.role,
        "sequence":review.sequence, "recorded_unix_ms":review.recorded_unix_ms,
        "stance":opinion.stance, "confidence":opinion.confidence,
        "supports":review.references(Direction::Supports),
        "contradicts":review.references(Direction::Contradicts),
        "research":{"target":"hypothesis","id":id,"revision":review.sequence,"sha256":digest},
    })))
}

pub(super) async fn latest_sequence(client: &Client, owner: &str, id: &str) -> Result<u32> {
    let (_, head, _) = window(client, owner, id, Window::Latest).await?;
    Ok(head)
}

pub(super) async fn verified_review(
    root: &Path,
    client: &Client,
    owner: &str,
    id: &str,
    sequence: u32,
    originals: &mut BTreeMap<String, String>,
) -> Result<(String, Review)> {
    let after = sequence
        .checked_sub(1)
        .context("review sequence starts at 1")?;
    let (claim, _, mut rows) =
        window(client, owner, id, Window::History { after, limit: 1 }).await?;
    let row = rows.pop().context("hypothesis review not found")?;
    row.verify_citations(root, client, owner, originals).await?;
    Ok((claim.context("hypothesis not found")?, row))
}

async fn resolve(
    root: &Path,
    client: &Client,
    owner: &str,
    target: Reference,
    direction: Direction,
    originals: &mut BTreeMap<String, String>,
) -> Result<Citation> {
    let entry = target.verify(root, client, owner, originals).await?.entry;
    Ok(Citation {
        target,
        direction,
        evidence_id: entry.evidence_id,
        evidence_sha256: entry.evidence_sha256,
    })
}

pub(in crate::findings) fn hypotheses() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("owner"))
        .out(Some("HAS_HYPOTHESIS"))
        .has_label("HypothesisV1")
}

fn reviews() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("hypothesis"))
        .out(Some("HAS_HYPOTHESIS_REVIEW"))
        .has_label("HypothesisReviewV1")
}

async fn list(client: &Client, owner: &str, input: List) -> Result<Value> {
    let query = read_batch().var_as("owner", owner_node(owner));
    let nodes = match &input.finding_id {
        Some(id) => finding(id)
            .out(Some("HAS_FINDING_EVENT"))
            .has_label("FindingEventV1")
            .in_(Some("CITES_DECISION"))
            .has_label("HypothesisReviewV1")
            .in_(Some("HAS_HYPOTHESIS_REVIEW"))
            .has_label("HypothesisV1")
            .dedup(),
        None => hypotheses(),
    };
    let query = query
        .var_as(
            "rows",
            subjects::ordered(nodes, "hypothesis_id", &input.page).values(vec![
                "hypothesis_id",
                "claim",
                "author",
                "role",
                "sequence",
            ]),
        )
        .returning(["rows"]);
    let mut result: Value = client.query(QueryRequest::read(query)).send().await?;
    let (rows, next) = subjects::split_page(&mut result, "hypothesis_id", input.page.limit)?;
    Ok(
        json!({"format":"tinybrain.hypothesis.list.v1","engagement_id":owner,"hypotheses":rows,"next_after":next}),
    )
}

enum Window {
    History { after: u32, limit: u32 },
    Latest,
}

async fn window(
    client: &Client,
    owner: &str,
    id: &str,
    selection: Window,
) -> Result<(Option<String>, u32, Vec<Review>)> {
    let (selected, limit) = match selection {
        Window::History { after, limit } => (
            reviews()
                .where_(Predicate::gt("sequence", i64::from(after)))
                .order_by("sequence", Order::Asc),
            limit,
        ),
        Window::Latest => (reviews().order_by("sequence", Order::Desc), 1),
    };
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as("hypothesis", hypotheses().has("hypothesis_id", id))
        .var_as(
            "head",
            g().n(NodeRef::var("hypothesis"))
                .values(vec!["claim", "sequence"]),
        )
        .var_as(
            "rows",
            selected
                .limit(limit as usize)
                .values(vec!["sequence", "record"]),
        )
        .returning(["head", "rows"]);
    let result: Value = client.query(QueryRequest::read(query)).send().await?;
    let (claim, head): (Option<String>, u32) = match result["head"]
        .as_array()
        .context("invalid hypothesis header")?
        .as_slice()
    {
        [] => (None, 0),
        [one] => (
            Some(one["claim"].as_str().context("missing claim")?.to_owned()),
            serde_json::from_value(one["sequence"].clone())?,
        ),
        _ => bail!("duplicate hypothesis ID"),
    };
    let after = match selection {
        Window::History { after, .. } => after,
        Window::Latest => head.saturating_sub(1),
    };
    let mut rows = Vec::new();
    for row in result["rows"]
        .as_array()
        .context("invalid hypothesis history")?
    {
        let review: Review = serde_json::from_str(
            row["record"]
                .as_str()
                .context("missing hypothesis review")?,
        )?;
        ensure!(
            review.hypothesis_id == id
                && row["sequence"] == review.sequence
                && u64::from(review.sequence) == u64::from(after) + rows.len() as u64 + 1
                && (1..=16).contains(&review.citations.len()),
            "invalid hypothesis review"
        );
        rows.push(review);
    }
    ensure!(
        rows.len() == head.saturating_sub(after).min(limit) as usize,
        "incomplete hypothesis history"
    );
    Ok((claim, head, rows))
}

async fn append(
    root: &Path,
    client: &Client,
    owner: &str,
    proposal: Option<String>,
    input: ReviewInput,
) -> Result<Value> {
    let ReviewInput {
        hypothesis_id,
        base,
        opinion,
        mut references,
    } = input;
    let id = hypothesis_id.as_str();
    let (stored, head, mut prior) = window(
        client,
        owner,
        id,
        Window::History {
            after: base,
            limit: 1,
        },
    )
    .await?;
    let claim = match (stored, proposal) {
        (None, Some(claim)) => claim,
        (None, None) => bail!("hypothesis not found"),
        (Some(stored), Some(claim)) => {
            ensure!(stored == claim, "hypothesis claim conflict");
            stored
        }
        (Some(stored), None) => stored,
    };
    ensure!(base <= head, "hypothesis review sequence conflict");
    // Citation order is immaterial. Verify all inputs under the engagement
    // writer lock before opening a graph write, including on exact retries.
    references.supports.sort();
    references.contradicts.sort();
    let mut citations = Vec::new();
    let mut originals = BTreeMap::new();
    for (refs, direction) in [
        (references.supports, Direction::Supports),
        (references.contradicts, Direction::Contradicts),
    ] {
        for target in refs {
            citations.push(resolve(root, client, owner, target, direction, &mut originals).await?);
        }
    }
    let receipt = |row: &Review, created: bool| {
        json!({"format":"tinybrain.hypothesis.review.v1","engagement_id":owner,
        "claim":claim,"hypothesis_id":id,"review":row,"created":created})
    };
    if let Some(previous) = prior.pop() {
        ensure!(
            previous.opinion == opinion && previous.citations == citations,
            "hypothesis review sequence conflict"
        );
        return Ok(receipt(&previous, false));
    }
    let role = opinion.role.to_possible_value().context("missing role")?;
    let supersedes = if head == 0 {
        None
    } else {
        let query = read_batch()
            .var_as("owner", owner_node(owner))
            .var_as("hypothesis", hypotheses().has("hypothesis_id", id))
            .var_as(
                "prior",
                reviews()
                    .has("author", opinion.author.as_str())
                    .has("role", role.get_name())
                    .order_by("sequence", Order::Desc)
                    .limit(1)
                    .values(vec!["sequence"]),
            )
            .returning(["prior"]);
        let result: Value = client.query(QueryRequest::read(query)).send().await?;
        result["prior"]
            .as_array()
            .context("invalid reviewer history")?
            .first()
            .map(|row| serde_json::from_value(row["sequence"].clone()))
            .transpose()?
    };
    let review = Review {
        hypothesis_id: id.to_owned(),
        sequence: head + 1,
        supersedes,
        recorded_unix_ms: SystemTime::now()
            .duration_since(UNIX_EPOCH)?
            .as_millis()
            .try_into()?,
        opinion,
        citations,
    };
    save(client, owner, &claim, &review, role.get_name()).await?;
    Ok(receipt(&review, true))
}

async fn save(
    client: &Client,
    owner: &str,
    claim: &str,
    review: &Review,
    role: &str,
) -> Result<()> {
    let sequence = i64::from(review.sequence);
    let id = review.hypothesis_id.as_str();
    let mut batch = write_batch().var_as("owner", owner_node(owner));
    batch = if sequence == 1 {
        let props: Vec<(&str, PropertyValue)> = vec![
            ("hypothesis_id", id.into()),
            ("claim", claim.into()),
            ("author", review.opinion.author.as_str().into()),
            ("role", role.into()),
            ("sequence", sequence.into()),
        ];
        batch
            .var_as("hypothesis", g().add_n("HypothesisV1", props))
            .var_as(
                "owned",
                g().n(NodeRef::var("owner")).add_e(
                    "HAS_HYPOTHESIS",
                    NodeRef::var("hypothesis"),
                    Vec::<(&str, &str)>::new(),
                ),
            )
    } else {
        batch.var_as(
            "hypothesis",
            hypotheses()
                .has("hypothesis_id", id)
                .set_property("sequence", sequence),
        )
    };
    let props: Vec<(&str, PropertyValue)> = vec![
        ("author", review.opinion.author.as_str().into()),
        ("role", role.into()),
        ("sequence", sequence.into()),
        ("record", serde_json::to_string(review)?.into()),
    ];
    batch = batch
        .var_as("review", g().add_n("HypothesisReviewV1", props))
        .var_as(
            "linked",
            g().n(NodeRef::var("hypothesis"))
                .add_e(
                    "HAS_HYPOTHESIS_REVIEW",
                    NodeRef::var("review"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        );
    let mut counts = vec!["linked".to_owned()];
    for (i, citation) in review.citations.iter().enumerate() {
        let target = &citation.target;
        let event = format!("event_{i}");
        let cited = format!("cited_{i}");
        let direction = match citation.direction {
            Direction::Supports => "supports",
            Direction::Contradicts => "contradicts",
        };
        batch = batch
            .var_as(
                &event,
                finding(&target.finding_id)
                    .out(Some("HAS_FINDING_EVENT"))
                    .has_label("FindingEventV1")
                    .has("revision", i64::from(target.revision)),
            )
            .var_as(
                &cited,
                g().n(NodeRef::var("review"))
                    .add_e(
                        "CITES_DECISION",
                        NodeRef::var(&event),
                        vec![("direction", direction)],
                    )
                    .count(),
            );
        counts.push(cited);
    }
    let result: Value = client
        .query(QueryRequest::write(batch.returning(counts.clone())))
        .send()
        .await?;
    ensure!(
        counts.iter().all(|name| result[name] == 1),
        "unexpected review or decision link count"
    );
    Ok(())
}
