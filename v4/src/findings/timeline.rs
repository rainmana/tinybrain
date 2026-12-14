//! Evidence-backed occurrence times. Sequence orders local edits even if the
//! system clock moves backwards. Only the derived visibility index is mutable.
pub(crate) mod reports;
use super::{
    Reference, Role, default_limit, finding, original, owner_node, page, validate_author,
    validate_page,
};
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
    time::{SystemTime, UNIX_EPOCH},
};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

#[derive(Subcommand)]
pub(crate) enum Command {
    /// Add a point or interval. Set --base to the last revision for a correction.
    Record {
        #[command(flatten)]
        change: Change,
        #[command(flatten)]
        occurrence: Occurrence,
    },
    /// Remove an event from later views while preserving earlier views and citations.
    Withdraw(Change),
    /// Read a snapshot ordered by occurrence time, then event ID.
    List(List),
    /// Show one event's edits, including withdrawals.
    History(History),
    /// Compare the left event to the right event in one snapshot.
    Compare(Compare),
    /// Check one revision's citation against the original file.
    Verify(Verify),
}

#[derive(Args)]
pub(crate) struct Change {
    event_id: String,
    /// Current event revision. Zero creates a new event.
    #[arg(long, default_value_t = 0)]
    base: u32,
    #[arg(long)]
    author: String,
    #[arg(long, value_enum)]
    role: Role,
    /// What happened, or why this revision corrects or withdraws the event.
    #[arg(long)]
    note: String,
    /// Cite an acquired original directly.
    #[arg(
        long,
        required_unless_present = "decision",
        conflicts_with = "decision"
    )]
    evidence: Option<String>,
    /// Cite the original of an exact finding decision.
    #[arg(long, value_name = "FINDING_ID@REVISION")]
    decision: Option<Reference>,
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
enum Basis {
    Observed,
    Reported,
    Inferred,
}

#[derive(Args, PartialEq, Eq, Deserialize, Serialize)]
pub(crate) struct Occurrence {
    /// RFC 3339 start or point, with known offset and at most millisecond precision.
    #[arg(long)]
    at: String,
    /// Exclusive RFC 3339 end. Omit to record a single millisecond.
    #[arg(long)]
    end: Option<String>,
    #[arg(long, value_enum)]
    basis: Basis,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    /// Inclusive RFC 3339 lower bound. Include intervals crossing this instant.
    #[arg(long)]
    from: Option<String>,
    /// Exclusive RFC 3339 upper bound.
    #[arg(long)]
    until: Option<String>,
    /// Only events citing a decision of this finding in the selected snapshot.
    #[arg(long)]
    finding_id: Option<String>,
    /// Timeline sequence to reconstruct. Defaults to the cursor's snapshot or latest.
    #[arg(long)]
    as_of: Option<u32>,
    /// Use the previous next_after with the same filters.
    #[arg(long)]
    after: Option<String>,
    #[arg(long, default_value_t=default_limit())]
    #[serde(default = "default_limit")]
    #[schemars(range(min = 1, max = 100))]
    limit: u32,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct History {
    event_id: String,
    #[arg(long, default_value_t = 0)]
    #[serde(default)]
    after: u32,
    #[arg(long, default_value_t=default_limit())]
    #[serde(default = "default_limit")]
    #[schemars(range(min = 1, max = 100))]
    limit: u32,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Compare {
    /// Left event ID.
    left: String,
    /// Right event ID.
    right: String,
    /// Timeline sequence to reconstruct. Defaults to latest.
    #[arg(long)]
    as_of: Option<u32>,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Verify {
    event_id: String,
    #[arg(long)]
    #[schemars(range(min = 1))]
    revision: u32,
}

// Reject precision loss, unknown offsets and leap-second coercion. Retain
// the supplied offset in the record and use signed UTC milliseconds for queries.
fn millis(text: &str) -> Result<i64> {
    ensure!(
        text.len() <= 29
            && text
                .as_bytes()
                .get(10)
                .is_some_and(|b| matches!(b, b'T' | b't'))
            && text.get(17..19) != Some("60")
            && !text.ends_with("-00:00")
            && text.split_once('.').is_none_or(|(_, s)| s
                .bytes()
                .take_while(u8::is_ascii_digit)
                .count()
                <= 3),
        "expected RFC 3339 with known offset and at most millisecond precision"
    );
    let t = OffsetDateTime::parse(text, &Rfc3339).context("invalid RFC 3339 timestamp")?;
    Ok(t.unix_timestamp_nanos().div_euclid(1_000_000).try_into()?)
}

impl Occurrence {
    fn bounds(&self) -> Result<(i64, i64)> {
        let start = millis(&self.at)?;
        let end = self
            .end
            .as_deref()
            .map(millis)
            .transpose()?
            .unwrap_or(start + 1);
        ensure!(start < end, "end must follow the event start");
        Ok((start, end))
    }
}

#[derive(Serialize, Deserialize, PartialEq, Eq)]
struct Entry {
    event_id: String,
    author: String,
    role: Role,
    note: String,
    // A withdrawal has no occurrence of its own.
    occurrence: Option<Occurrence>,
    decision: Option<Reference>,
    evidence_id: String,
    evidence_sha256: String,
}

#[derive(Serialize, Deserialize)]
struct Revision {
    revision: u32,
    sequence: u32,
    recorded_unix_ms: u64,
    #[serde(flatten)]
    entry: Entry,
}

impl Change {
    fn validate(&self) -> Result<()> {
        store::validate_id(&self.event_id)?;
        validate_author(&self.author)?;
        store::validate_source(&self.note)?;
        ensure!(self.base < u32::MAX, "invalid timeline base");
        if let Some(target) = &self.decision {
            store::validate_id(&target.finding_id)?;
            ensure!(target.revision > 0, "finding revision starts at 1");
        } else {
            store::validate_id(self.evidence.as_deref().context("missing evidence")?)?;
        }
        Ok(())
    }
}

impl Command {
    pub(crate) fn writes(&self) -> bool {
        matches!(self, Self::Record { .. } | Self::Withdraw(_))
    }

    pub(crate) fn validate(&self) -> Result<()> {
        match self {
            Self::Record { change, occurrence } => {
                occurrence.bounds()?;
                change.validate()
            }
            Self::Withdraw(change) => {
                ensure!(change.base > 0, "withdrawal requires a positive base");
                change.validate()
            }
            Self::List(input) => {
                ensure!((1..=100).contains(&input.limit), "limit must be 1 to 100");
                if let Some(id) = &input.finding_id {
                    store::validate_id(id)?;
                }
                input.bounds()?;
                Ok(())
            }
            Self::History(input) => validate_page(&input.event_id, input.limit),
            Self::Compare(input) => {
                store::validate_id(&input.left)?;
                store::validate_id(&input.right)
            }
            Self::Verify(input) => {
                ensure!(input.revision > 0, "event revision starts at 1");
                store::validate_id(&input.event_id)
            }
        }
    }

    pub(crate) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        match self {
            Self::Record { change, occurrence } => {
                append(root, client, owner, change, Some(occurrence)).await
            }
            Self::Withdraw(change) => append(root, client, owner, change, None).await,
            Self::List(input) => list(client, owner, input).await,
            Self::History(input) => {
                let (head, rows) =
                    window(client, owner, &input.event_id, input.after, input.limit).await?;
                ensure!(head > 0, "timeline event not found");
                let next = rows.last().map(|r| r.revision).filter(|s| *s < head);
                Ok(
                    json!({"format":"tinybrain.timeline.history.v1","engagement_id":owner,
                    "event_id":input.event_id,"latest_revision":head,"revisions":rows,"next_after":next}),
                )
            }
            Self::Compare(input) => compare(client, owner, input).await,
            Self::Verify(input) => {
                let (_, mut rows) =
                    window(client, owner, &input.event_id, input.revision - 1, 1).await?;
                let row = rows.pop().context("timeline revision not found")?;
                let entry = &row.entry;
                verify_citation(root, client, owner, entry, &mut BTreeMap::new()).await?;
                Ok(
                    json!({"format":"tinybrain.timeline.verification.v1","engagement_id":owner,
                    "event_id":input.event_id,"revision":row.revision,"sequence":row.sequence,
                    "decision":entry.decision,"evidence_id":entry.evidence_id,"evidence_sha256":entry.evidence_sha256}),
                )
            }
        }
    }
}

async fn verify_citation(
    root: &Path,
    client: &Client,
    owner: &str,
    entry: &Entry,
    originals: &mut BTreeMap<String, Value>,
) -> Result<()> {
    let (id, digest) = resolve(
        root,
        client,
        owner,
        entry.decision.as_ref(),
        Some(&entry.evidence_id),
        originals,
    )
    .await?;
    ensure!(
        id == entry.evidence_id && digest == entry.evidence_sha256,
        "timeline citation mismatch"
    );
    Ok(())
}

async fn resolve(
    root: &Path,
    client: &Client,
    owner: &str,
    target: Option<&Reference>,
    evidence: Option<&str>,
    originals: &mut BTreeMap<String, Value>,
) -> Result<(String, String)> {
    let (id, expected) = if let Some(target) = target {
        let after = target
            .revision
            .checked_sub(1)
            .context("invalid finding revision")?;
        let (_, mut rows) = page(client, owner, &target.finding_id, after, 1).await?;
        let entry = rows.pop().context("finding revision not found")?.entry;
        (entry.evidence_id, Some(entry.evidence_sha256))
    } else {
        (evidence.context("missing original")?.to_owned(), None)
    };
    if !originals.contains_key(&id) {
        let (metadata, _) = artifacts::open_verified(root, client, owner, &id).await?;
        originals.insert(id.clone(), metadata);
    }
    let digest = originals[&id]["sha256"]
        .as_str()
        .context("missing acquisition digest")?;
    ensure!(
        expected.is_none_or(|saved| saved == digest),
        "finding evidence digest mismatch"
    );
    Ok((id, digest.to_owned()))
}

fn revisions() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("owner"))
        .out(Some("HAS_TIMELINE_REVISION"))
        .has_label("TimelineRevisionV1")
}

async fn latest(client: &Client, owner: &str) -> Result<u32> {
    let batch = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "head",
            revisions()
                .order_by("sequence", Order::Desc)
                .limit(1)
                .values(vec!["sequence"]),
        )
        .returning(["head"]);
    let rows: Value = client.query(QueryRequest::read(batch)).send().await?;
    Ok(rows["head"]
        .as_array()
        .context("invalid timeline header")?
        .first()
        .map(|r| serde_json::from_value(r["sequence"].clone()))
        .transpose()?
        .unwrap_or(0))
}

fn decode(row: &Value) -> Result<Revision> {
    let value: Revision = serde_json::from_str(
        row["record"]
            .as_str()
            .context("missing timeline revision")?,
    )?;
    ensure!(
        row["sequence"] == value.sequence
            && row["revision"] == value.revision
            && row["event_id"] == value.entry.event_id,
        "invalid timeline revision"
    );
    Ok(value)
}

const FIELDS: [&str; 4] = ["sequence", "revision", "event_id", "record"];

async fn window(
    client: &Client,
    owner: &str,
    id: &str,
    after: u32,
    limit: u32,
) -> Result<(u32, Vec<Revision>)> {
    let batch = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as("event", revisions().has("event_id", id))
        .var_as(
            "head",
            g().n(NodeRef::var("event"))
                .order_by("revision", Order::Desc)
                .limit(1)
                .values(vec!["revision"]),
        )
        .var_as(
            "rows",
            g().n(NodeRef::var("event"))
                .where_(Predicate::gt("revision", i64::from(after)))
                .order_by("revision", Order::Asc)
                .limit(limit as usize)
                .values(FIELDS.to_vec()),
        )
        .returning(["head", "rows"]);
    let result: Value = client.query(QueryRequest::read(batch)).send().await?;
    let head: u32 = result["head"]
        .as_array()
        .context("invalid timeline header")?
        .first()
        .map(|r| serde_json::from_value(r["revision"].clone()))
        .transpose()?
        .unwrap_or(0);
    let mut rows = Vec::new();
    for row in result["rows"]
        .as_array()
        .context("invalid timeline history")?
    {
        let item = decode(row)?;
        ensure!(
            item.entry.event_id == id
                && u64::from(item.revision) == u64::from(after) + rows.len() as u64 + 1,
            "timeline revision out of sequence"
        );
        rows.push(item);
    }
    ensure!(
        rows.len() == head.saturating_sub(after).min(limit) as usize,
        "incomplete timeline history"
    );
    Ok((head, rows))
}

async fn append(
    root: &Path,
    client: &Client,
    owner: &str,
    change: Change,
    occurrence: Option<Occurrence>,
) -> Result<Value> {
    let Change {
        event_id,
        base,
        author,
        role,
        note,
        evidence,
        decision,
    } = change;
    // Include the base for withdrawal validation and its successor for retry detection.
    let after = base.saturating_sub(1);
    let (head, mut rows) = window(client, owner, &event_id, after, base - after + 1).await?;
    ensure!(base <= head, "timeline revision conflict");
    if occurrence.is_none() {
        ensure!(
            rows.first().is_some_and(|r| r.entry.occurrence.is_some()),
            "event already withdrawn"
        );
    }
    let (evidence_id, evidence_sha256) = resolve(
        root,
        client,
        owner,
        decision.as_ref(),
        evidence.as_deref(),
        &mut BTreeMap::new(),
    )
    .await?;
    let entry = Entry {
        event_id,
        author,
        role,
        note,
        occurrence,
        decision,
        evidence_id,
        evidence_sha256,
    };
    let receipt = |row: &Revision, created: bool| {
        json!({"format":"tinybrain.timeline.revision.v1",
        "engagement_id":owner,"event":row,"created":created})
    };
    if head > base {
        let prior = rows.pop().context("missing timeline revision")?;
        ensure!(prior.entry == entry, "timeline revision conflict");
        return Ok(receipt(&prior, false));
    }
    // The engagement lock covers lookup, file verification and the write batch.
    let sequence = latest(client, owner)
        .await?
        .checked_add(1)
        .context("timeline sequence exhausted")?;
    let row = Revision {
        revision: base + 1,
        sequence,
        entry,
        recorded_unix_ms: SystemTime::now()
            .duration_since(UNIX_EPOCH)?
            .as_millis()
            .try_into()?,
    };
    save(client, owner, &row).await?;
    Ok(receipt(&row, true))
}

// Bias signed milliseconds into unsigned order. Fixed-width hex sorts
// chronologically including pre-epoch dates. IDs break ties deterministically.
fn sort_key(at: i64, id: &str) -> String {
    format!("{:016x}:{id}", (at as u64) ^ (1 << 63))
}

async fn save(client: &Client, owner: &str, row: &Revision) -> Result<()> {
    let entry = &row.entry;
    let id = entry.event_id.as_str();
    let sequence = i64::from(row.sequence);
    let revision = i64::from(row.revision);
    let mut props: Vec<(&str, PropertyValue)> = vec![
        ("event_id", id.into()),
        ("revision", revision.into()),
        ("sequence", sequence.into()),
        ("valid_until", i64::MAX.into()),
        ("active", entry.occurrence.is_some().into()),
        ("record", serde_json::to_string(row)?.into()),
    ];
    if let Some(occurrence) = &entry.occurrence {
        let (start, end) = occurrence.bounds()?;
        props.extend([
            ("start_ms", start.into()),
            ("end_ms", end.into()),
            ("sort_key", sort_key(start, id).into()),
        ]);
    }
    let mut batch = write_batch()
        .var_as("owner", owner_node(owner))
        .var_as("original", original(&entry.evidence_id));
    let mut counts = vec!["linked", "cited"];
    if revision > 1 {
        batch = batch.var_as(
            "closed",
            revisions()
                .has("event_id", id)
                .has("revision", revision - 1)
                .set_property("valid_until", sequence)
                .count(),
        );
        counts.push("closed");
    }
    batch = batch
        .var_as("row", g().add_n("TimelineRevisionV1", props))
        .var_as(
            "linked",
            g().n(NodeRef::var("owner"))
                .add_e(
                    "HAS_TIMELINE_REVISION",
                    NodeRef::var("row"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        )
        .var_as(
            "cited",
            g().n(NodeRef::var("row"))
                .add_e(
                    "CITES_ORIGINAL",
                    NodeRef::var("original"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        );
    if let Some(target) = &entry.decision {
        batch = batch
            .var_as(
                "decision",
                finding(&target.finding_id)
                    .out(Some("HAS_FINDING_EVENT"))
                    .has_label("FindingEventV1")
                    .has("revision", i64::from(target.revision)),
            )
            .var_as(
                "described",
                g().n(NodeRef::var("row"))
                    .add_e(
                        "DESCRIBES_DECISION",
                        NodeRef::var("decision"),
                        Vec::<(&str, &str)>::new(),
                    )
                    .count(),
            );
        counts.push("described");
    }
    let result: Value = client
        .query(QueryRequest::write(batch.returning(counts.clone())))
        .send()
        .await?;
    ensure!(
        counts.iter().all(|name| result[*name] == 1),
        "unexpected timeline link count"
    );
    Ok(())
}

fn visible(nodes: Traversal<OnNodes, ReadOnly>, as_of: u32) -> Traversal<OnNodes, ReadOnly> {
    nodes
        .has("active", true)
        .where_(Predicate::lte("sequence", i64::from(as_of)))
        .where_(Predicate::gt("valid_until", i64::from(as_of)))
}

async fn snapshot(client: &Client, owner: &str, requested: Option<u32>) -> Result<u32> {
    let head = latest(client, owner).await?;
    let as_of = requested.unwrap_or(head);
    ensure!(as_of <= head, "timeline sequence is in the future");
    Ok(as_of)
}

impl List {
    fn bounds(&self) -> Result<(i64, i64)> {
        let start = self
            .from
            .as_deref()
            .map(millis)
            .transpose()?
            .unwrap_or(i64::MIN);
        let end = self
            .until
            .as_deref()
            .map(millis)
            .transpose()?
            .unwrap_or(i64::MAX);
        ensure!(start < end, "until must follow from");
        Ok((start, end))
    }

    // Bind continuation to the same engagement, filters and snapshot. This is
    // a consistency check, never an authorization mechanism.
    fn cursor(&self, owner: &str, as_of: u32, key: &str) -> Result<String> {
        let data = serde_json::to_vec(&(owner, self.bounds()?, &self.finding_id, as_of, key))?;
        Ok(format!("{as_of}:{}:{key}", store::sha256_hex(&data)))
    }

    fn position(&self, owner: &str) -> Result<(Option<u32>, Option<&str>)> {
        let Some(cursor) = &self.after else {
            return Ok((self.as_of, None));
        };
        let mut parts = cursor.splitn(3, ':');
        let seq = parts
            .next()
            .context("invalid timeline cursor")?
            .parse::<u32>()
            .context("invalid timeline cursor")?;
        let key = parts.nth(1).context("invalid timeline cursor")?;
        ensure!(
            key.len() <= 145
                && self.as_of.is_none_or(|n| n == seq)
                && self.cursor(owner, seq, key)? == *cursor,
            "invalid timeline cursor or changed filters"
        );
        Ok((Some(seq), Some(key)))
    }
}

async fn list(client: &Client, owner: &str, input: List) -> Result<Value> {
    let (requested, after) = input.position(owner)?;
    let as_of = snapshot(client, owner, requested).await?;
    let (from, until) = input.bounds()?;
    let nodes = match &input.finding_id {
        Some(id) => finding(id)
            .out(Some("HAS_FINDING_EVENT"))
            .has_label("FindingEventV1")
            .in_(Some("DESCRIBES_DECISION"))
            .has_label("TimelineRevisionV1"),
        None => revisions(),
    };
    let mut nodes = visible(nodes, as_of)
        .where_(Predicate::lt("start_ms", until))
        .where_(Predicate::gt("end_ms", from));
    if let Some(key) = after {
        nodes = nodes.where_(Predicate::gt("sort_key", key));
    }
    let batch = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "rows",
            nodes
                .order_by("sort_key", Order::Asc)
                .limit(input.limit as usize + 1)
                .values(FIELDS.to_vec()),
        )
        .returning(["rows"]);
    let result: Value = client.query(QueryRequest::read(batch)).send().await?;
    let rows = result["rows"].as_array().context("invalid timeline page")?;
    let events = rows
        .iter()
        .take(input.limit as usize)
        .map(decode)
        .collect::<Result<Vec<_>>>()?;
    let next = if rows.len() > events.len() {
        let entry = &events.last().context("empty timeline page")?.entry;
        let (at, _) = entry
            .occurrence
            .as_ref()
            .context("inactive event")?
            .bounds()?;
        Some(input.cursor(owner, as_of, &sort_key(at, &entry.event_id))?)
    } else {
        None
    };
    Ok(
        json!({"format":"tinybrain.timeline.list.v1","engagement_id":owner,"as_of":as_of,
        "events":events,"next_after":next}),
    )
}

async fn compare(client: &Client, owner: &str, input: Compare) -> Result<Value> {
    let as_of = snapshot(client, owner, input.as_of).await?;
    let select = |id: &str| {
        visible(revisions().has("event_id", id), as_of)
            .limit(2)
            .values(FIELDS.to_vec())
    };
    let batch = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as("left", select(&input.left))
        .var_as("right", select(&input.right))
        .returning(["left", "right"]);
    let result: Value = client.query(QueryRequest::read(batch)).send().await?;
    let read = |name: &str| -> Result<_> {
        let rows = result[name].as_array().context("invalid timeline result")?;
        ensure!(
            rows.len() == 1,
            "expected one active event on the {name} at sequence {as_of}"
        );
        let row = decode(&rows[0])?;
        let bounds = row
            .entry
            .occurrence
            .as_ref()
            .context("inactive event")?
            .bounds()?;
        Ok((row, bounds))
    };
    let (left, (a, b)) = read("left")?;
    let (right, (c, d)) = read("right")?;
    let relation = relation((a, b), (c, d));
    Ok(
        json!({"format":"tinybrain.timeline.comparison.v1","engagement_id":owner,"as_of":as_of,
        "left":left,"right":right,"relation":relation}),
    )
}

fn relation((a, b): (i64, i64), (c, d): (i64, i64)) -> &'static str {
    if b <= c {
        "before"
    } else if d <= a {
        "after"
    } else if (a, b) == (c, d) {
        "same_interval"
    } else if a <= c && b >= d {
        "contains"
    } else if c <= a && d >= b {
        "during"
    } else {
        "overlaps"
    }
}
