//! Evidence-linked decisions made by named participants in a local engagement.
pub(crate) mod assessments;
pub(crate) mod hypotheses;
pub(crate) mod links;
pub(crate) mod research;
pub(crate) mod search;
pub(crate) mod subjects;
pub(crate) mod timeline;
use crate::{artifacts, store};
use anyhow::{Context, Result, ensure};
use clap::{Args, Subcommand, ValueEnum};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    path::Path,
    str::FromStr,
    time::{SystemTime, UNIX_EPOCH},
};
pub(crate) use timeline::reports::{self, templates};

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
struct Reference {
    finding_id: String,
    /// Exact lifecycle revision, starting at one.
    #[schemars(range(min = 1))]
    revision: u32,
}

impl FromStr for Reference {
    type Err = anyhow::Error;
    fn from_str(s: &str) -> Result<Self> {
        let (finding_id, revision) = s.split_once('@').context("expected FINDING_ID@REVISION")?;
        Ok(Self {
            finding_id: finding_id.to_owned(),
            revision: revision.parse().context("invalid finding revision")?,
        })
    }
}

impl Reference {
    // Resolve one immutable decision and recheck its evidence. Several
    // decisions in one verification can share a verified acquisition.
    async fn verify(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        originals: &mut BTreeMap<String, String>,
    ) -> Result<Event> {
        let after = self
            .revision
            .checked_sub(1)
            .context("invalid finding revision")?;
        let (_, mut rows) = page(client, owner, &self.finding_id, after, 1).await?;
        let event = rows.pop().with_context(|| {
            format!(
                "finding revision not found: {}@{}",
                self.finding_id, self.revision
            )
        })?;
        event
            .verify_original(root, client, owner, originals)
            .await?;
        Ok(event)
    }
}

impl Event {
    async fn verify_original(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        originals: &mut BTreeMap<String, String>,
    ) -> Result<()> {
        let id = &self.entry.evidence_id;
        if !originals.contains_key(id) {
            let (original, _) = artifacts::open_verified(root, client, owner, id).await?;
            originals.insert(
                id.clone(),
                original["sha256"]
                    .as_str()
                    .context("missing acquisition digest")?
                    .to_owned(),
            );
        }
        ensure!(
            originals[id] == self.entry.evidence_sha256,
            "finding evidence digest mismatch"
        );
        Ok(())
    }
}

#[derive(Args)]
pub(crate) struct Decision {
    id: String,
    /// Current finding revision. An exact retry at the same base returns the saved event.
    #[arg(long)]
    base: u32,
    /// Stable local actor identifier (lowercase ASCII).
    #[arg(long)]
    author: String,
    #[arg(long, value_enum, default_value = "human")]
    role: Role,
    /// Attributed reason for this decision.
    #[arg(long)]
    note: String,
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Outcome {
    Passed,
    Failed,
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Role {
    Human,
    Model,
    Software,
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Confidence {
    Low,
    Medium,
    High,
}

#[derive(Subcommand)]
pub(crate) enum Command {
    /// List all finding IDs and their current lifecycle revisions.
    List(subjects::Page),
    /// Search finding summaries and check opening and latest decision evidence.
    Search(search::Search),
    /// Verify one immutable decision and its original, optionally against a saved digest.
    Verify(search::Verify),
    /// Link a finding to lines in a verified original at a pinned repository revision.
    Locate(Box<subjects::code::Locate>),
    /// List engagement-local repository identities in ID order.
    Repositories(subjects::Page),
    /// Recheck and read the original bytes of a code subject's line range.
    Source(subjects::code::Source),
    /// List registered assets, software components and code locations by subject ID.
    Subjects(subjects::Subjects),
    /// Link a finding to a subject, or revise a previous association.
    Link(subjects::Edit),
    /// Follow the current links from a finding or a subject.
    Links(subjects::Links),
    /// Read all revisions of a finding's link to one subject.
    LinkHistory(subjects::History),
    /// Create a finding citing an acquired original.
    Open {
        id: String,
        #[arg(long)]
        asset: String,
        #[arg(long)]
        title: String,
        #[arg(long)]
        author: String,
        #[arg(long, value_enum, default_value = "human")]
        role: Role,
        #[arg(long, value_enum)]
        confidence: Confidence,
        #[arg(long)]
        location: Option<String>,
        #[arg(long)]
        evidence: String,
    },
    /// Record remediation and cite the change record.
    Remediate {
        #[command(flatten)]
        decision: Decision,
        #[arg(long)]
        evidence: String,
    },
    /// Record an independent retest and its newly acquired evidence.
    Retest {
        #[command(flatten)]
        decision: Decision,
        #[arg(long)]
        evidence: String,
        #[arg(long, value_enum)]
        outcome: Outcome,
    },
    /// Record a reviewer's closure decision on a passing retest.
    Close {
        #[command(flatten)]
        decision: Decision,
    },
    /// Append an attributed interpretation of one immutable decision.
    Assess(assessments::Create),
    /// List supporting and contradicting assessments of a decision in sequence order.
    Assessments(assessments::List),
    /// Read immutable decision events, oldest first.
    History(History),
}

fn default_limit() -> u32 {
    20
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct History {
    finding_id: String,
    #[arg(long, default_value_t = 0)]
    #[serde(default)]
    after: u32,
    #[arg(long, default_value_t=default_limit())]
    #[serde(default = "default_limit")]
    limit: u32,
}

fn validate_page(id: &str, limit: u32) -> Result<()> {
    store::validate_id(id)?;
    ensure!((1..=100).contains(&limit), "limit must be 1 to 100");
    Ok(())
}

pub(crate) fn validate_author(author: &str) -> Result<()> {
    store::validate_id(author)?;
    ensure!(
        !author.bytes().any(|b| b.is_ascii_uppercase()),
        "use a lowercase actor ID"
    );
    Ok(())
}

impl Command {
    pub(crate) fn writes(&self) -> bool {
        !matches!(
            self,
            Self::History(_)
                | Self::Assessments(_)
                | Self::List(_)
                | Self::Search(_)
                | Self::Verify(_)
                | Self::Repositories(_)
                | Self::Source(_)
                | Self::Subjects(_)
                | Self::Links(_)
                | Self::LinkHistory(_)
        )
    }
    pub(crate) fn validate(&self) -> Result<()> {
        match self {
            Self::List(input) | Self::Repositories(input) => input.validate(),
            Self::Search(input) => input.validate(),
            Self::Verify(input) => input.validate(),
            Self::Source(input) => input.validate(),
            Self::Locate(input) => input.validate(),
            Self::Subjects(input) => input.validate(),
            Self::Link(input) => input.validate(),
            Self::Links(input) => input.validate(),
            Self::LinkHistory(input) => input.validate(),
            Self::History(input) => validate_page(&input.finding_id, input.limit),
            Self::Assess(input) => input.validate(),
            Self::Assessments(input) => input.validate(),
            Self::Open { id, .. } => store::validate_id(id),
            Self::Remediate { decision, .. }
            | Self::Retest { decision, .. }
            | Self::Close { decision } => store::validate_id(&decision.id),
        }
    }
}

#[derive(PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case", tag = "action")]
enum Action {
    Open {
        asset: String,
        title: String,
        confidence: Confidence,
        location: Option<String>,
    },
    Remediate,
    Retest {
        outcome: Outcome,
    },
    Close,
}

#[derive(PartialEq, Eq, Serialize, Deserialize)]
struct Entry {
    #[serde(flatten)]
    action: Action,
    author: String,
    role: Role,
    note: String,
    evidence_id: String,
    evidence_sha256: String,
}
#[derive(Serialize, Deserialize)]
struct Event {
    revision: u32,
    recorded_unix_ms: u64,
    #[serde(flatten)]
    entry: Entry,
}

fn owner_node(owner: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
}

fn finding_nodes() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("owner"))
        .out(Some("HAS_FINDING"))
        .has_label("FindingV1")
}

fn finding(id: &str) -> Traversal<OnNodes, ReadOnly> {
    finding_nodes().has("key", id)
}

async fn page(
    client: &Client,
    owner: &str,
    id: &str,
    after: u32,
    limit: u32,
) -> Result<(u32, Vec<Event>)> {
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as("finding", finding(id))
        .var_as(
            "head",
            g().n(NodeRef::var("finding")).values(vec!["revision"]),
        )
        .var_as(
            "events",
            g().n(NodeRef::var("finding"))
                .out(Some("HAS_FINDING_EVENT"))
                .where_(Predicate::gt("revision", i64::from(after)))
                .order_by("revision", Order::Asc)
                .limit(limit as usize)
                .values(vec!["revision", "record"]),
        )
        .returning(["head", "events"]);
    let rows: Value = client.query(QueryRequest::read(query)).send().await?;
    let head: u32 = match rows["head"]
        .as_array()
        .context("invalid finding header")?
        .as_slice()
    {
        [] => 0,
        [one] => serde_json::from_value(one["revision"].clone())?,
        _ => anyhow::bail!("duplicate finding"),
    };
    let mut events = Vec::new();
    for row in rows["events"]
        .as_array()
        .context("invalid finding history")?
    {
        let event: Event =
            serde_json::from_str(row["record"].as_str().context("missing finding event")?)?;
        ensure!(
            row["revision"] == event.revision
                && u64::from(event.revision) == u64::from(after) + events.len() as u64 + 1,
            "finding event out of sequence"
        );
        events.push(event);
    }
    ensure!(
        events.len() == head.saturating_sub(after).min(limit) as usize,
        "incomplete finding history"
    );
    Ok((head, events))
}

fn original(id: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("owner"))
        .out(Some("HAS_ORIGINAL"))
        .has_label("NativeArtifactV1")
        .has("key", id)
}

async fn save(client: &Client, owner: &str, id: &str, event: &Event) -> Result<()> {
    let revision = i64::from(event.revision);
    let props: Vec<(&str, PropertyValue)> = vec![
        ("revision", revision.into()),
        ("record", serde_json::to_string(event)?.into()),
    ];
    let query = write_batch()
        .var_as("owner", owner_node(owner))
        .var_as("original", original(&event.entry.evidence_id));
    let query = if revision == 1 {
        query
            .var_as(
                "finding",
                g().add_n(
                    "FindingV1",
                    vec![
                        ("key", PropertyValue::from(id)),
                        ("revision", revision.into()),
                    ],
                ),
            )
            .var_as(
                "ownership",
                g().n(NodeRef::var("owner")).add_e(
                    "HAS_FINDING",
                    NodeRef::var("finding"),
                    Vec::<(&str, &str)>::new(),
                ),
            )
    } else {
        query.var_as("finding", finding(id).set_property("revision", revision))
    };
    let query = query
        .var_as("event", g().add_n("FindingEventV1", props))
        .var_as(
            "linked",
            g().n(NodeRef::var("finding"))
                .add_e(
                    "HAS_FINDING_EVENT",
                    NodeRef::var("event"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        )
        .var_as(
            "cited",
            g().n(NodeRef::var("event"))
                .add_e(
                    "CITES_ORIGINAL",
                    NodeRef::var("original"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        )
        .returning(["linked", "cited"]);
    let result: Value = client.query(QueryRequest::write(query)).send().await?;
    ensure!(
        result == json!({"linked":1,"cited":1}),
        "unexpected finding or evidence link count"
    );
    Ok(())
}

fn validate_transition(action: &Action, decision: &Decision, preceding: &[Event]) -> Result<()> {
    let latest = &preceding
        .last()
        .context("finding has no prior decision")?
        .entry;
    match action {
        Action::Open { .. } => anyhow::bail!("finding already exists"),
        Action::Remediate => ensure!(
            matches!(
                latest.action,
                Action::Open { .. }
                    | Action::Retest {
                        outcome: Outcome::Failed
                    }
            ),
            "remediation requires an open finding or a failed retest"
        ),
        Action::Retest { .. } => {
            ensure!(
                matches!(latest.action, Action::Remediate),
                "retest requires remediation"
            );
            ensure!(
                decision.author != latest.author,
                "retester must differ from remediator"
            );
        }
        Action::Close => {
            ensure!(
                matches!(
                    latest.action,
                    Action::Retest {
                        outcome: Outcome::Passed
                    }
                ),
                "closure requires a passing retest"
            );
            ensure!(
                decision.role == Role::Human,
                "closure requires a human reviewer"
            );
            let [remediation, _] = preceding else {
                anyhow::bail!("missing remediation before retest")
            };
            ensure!(
                matches!(remediation.entry.action, Action::Remediate),
                "invalid remediation history"
            );
            ensure!(
                decision.author != latest.author && decision.author != remediation.entry.author,
                "reviewer must differ from remediator and retester"
            );
        }
    }
    Ok(())
}

pub(crate) async fn apply(
    root: &Path,
    client: &Client,
    owner: &str,
    cmd: Command,
) -> Result<Value> {
    let (decision, action, citation) = match cmd {
        Command::List(input) => return subjects::findings(client, owner, input).await,
        Command::Search(input) => return input.apply(root, client, owner).await,
        Command::Verify(input) => return input.apply(root, client, owner).await,
        Command::Repositories(input) => {
            return subjects::code::repositories(client, owner, input).await;
        }
        Command::Source(input) => return subjects::code::source(root, client, owner, input).await,
        Command::Locate(input) => return subjects::code::locate(root, client, owner, *input).await,
        Command::Subjects(input) => return subjects::list(client, owner, input).await,
        Command::Link(input) => return subjects::append(root, client, owner, input).await,
        Command::Links(input) => return subjects::links(client, owner, input).await,
        Command::LinkHistory(input) => return subjects::history(client, owner, input).await,
        Command::Open {
            id,
            asset,
            title,
            confidence,
            location,
            role,
            author,
            evidence,
        } => {
            if let Some(location) = &location {
                store::validate_source(location)?;
            }
            store::validate_source(&asset)?;
            store::validate_source(&title)?;
            (
                Decision {
                    id,
                    author,
                    role,
                    base: 0,
                    note: String::new(),
                },
                Action::Open {
                    asset,
                    title,
                    confidence,
                    location,
                },
                Some(evidence),
            )
        }
        Command::Remediate { decision, evidence } => (decision, Action::Remediate, Some(evidence)),
        Command::Retest {
            decision,
            evidence,
            outcome,
        } => (decision, Action::Retest { outcome }, Some(evidence)),
        Command::Close { decision } => (decision, Action::Close, None),
        Command::Assess(input) => return assessments::append(root, client, owner, input).await,
        Command::Assessments(input) => return assessments::list(client, owner, input).await,
        Command::History(History {
            finding_id: id,
            after,
            limit,
        }) => {
            let (head, events) = page(client, owner, &id, after, limit).await?;
            ensure!(head > 0, "finding not found");
            let next = events.last().map(|e| e.revision).filter(|r| *r < head);
            return Ok(
                json!({"format":"tinybrain.finding.history.v1","engagement_id":owner,"finding_id":id,"latest_revision":head,"events":events,"next_after":next}),
            );
        }
    };
    let id = &decision.id;
    validate_author(&decision.author)?;
    if !matches!(action, Action::Open { .. }) {
        store::validate_source(&decision.note)?;
    }
    let base = decision.base;
    let revision = base.checked_add(1).context("finding revisions exhausted")?;
    let (head, window) = page(client, owner, id, base.saturating_sub(2), 3).await?;
    ensure!(base <= head, "finding revision conflict");
    let preceding = &window[..window.partition_point(|e| e.revision <= base)];
    if base == 0 {
        ensure!(
            matches!(action, Action::Open { .. }),
            "open the finding before recording a decision"
        );
    }
    let evidence = match citation {
        Some(id) => id,
        None => preceding
            .last()
            .context("closure requires a passing retest")?
            .entry
            .evidence_id
            .clone(),
    };
    let (original, _) = artifacts::open_verified(root, client, owner, &evidence).await?;
    if base > 0 {
        validate_transition(&action, &decision, preceding)?;
        if matches!(action, Action::Retest { .. }) {
            let query = read_batch()
                .var_as("owner", owner_node(owner))
                .var_as("finding", finding(id))
                .var_as(
                    "prior",
                    g().n(NodeRef::var("finding"))
                        .out(Some("HAS_FINDING_EVENT"))
                        .where_(Predicate::lt("revision", i64::from(revision)))
                        .out(Some("CITES_ORIGINAL"))
                        .has("key", evidence.as_str())
                        .limit(1)
                        .count(),
                )
                .returning(["prior"]);
            let prior: Value = client.query(QueryRequest::read(query)).send().await?;
            ensure!(
                prior["prior"] == 0,
                "retest requires a distinct acquisition"
            );
        }
        if matches!(action, Action::Close) {
            ensure!(
                preceding
                    .last()
                    .is_some_and(|event| original["sha256"] == event.entry.evidence_sha256),
                "retest citation digest changed"
            );
        }
    }
    let entry = Entry {
        action,
        author: decision.author,
        role: decision.role,
        note: decision.note,
        evidence_id: evidence,
        evidence_sha256: original["sha256"]
            .as_str()
            .context("invalid cached digest")?
            .to_owned(),
    };
    let receipt = |event: &Event, created: bool| json!({"format":"tinybrain.finding.event.v1","engagement_id":owner,"finding_id":id,"event":event,"created":created});
    if head > base {
        let old = window
            .iter()
            .find(|e| e.revision == revision)
            .context("missing committed decision")?;
        ensure!(old.entry == entry, "finding revision conflict");
        return Ok(receipt(old, false));
    }
    let event = Event {
        revision,
        recorded_unix_ms: SystemTime::now()
            .duration_since(UNIX_EPOCH)?
            .as_millis()
            .try_into()?,
        entry,
    };
    save(client, owner, id, &event).await?;
    Ok(receipt(&event, true))
}
