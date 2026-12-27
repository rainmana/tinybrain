//! Immutable reports over explicitly selected timeline events. The stored
//! document preserves historical output. Verification independently rebuilds it.
pub(crate) mod templates;
use super::{
    Basis, FIELDS, Revision, decode, owner_node, relation, revisions, snapshot, verify_citation,
    visible,
};
use crate::{
    findings::{Role, research::Filters, subjects, validate_author},
    migration::files::is_digest,
    store,
};
use anyhow::{Context, Result, ensure};
use clap::{Args, Subcommand};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    io::Read,
    path::Path,
};

const FORMAT: &str = "tinybrain.timeline.report.v1";
const TEMPLATED_FORMAT: &str = "tinybrain.timeline.report.v2";
const METHOD: &str = "tinybrain.timeline.pairs.v1";
const MAX_EVENTS: usize = 16;

#[derive(Subcommand)]
pub(crate) enum Command {
    /// Save an immutable comparison of two to sixteen events at one timeline sequence.
    Create(Recipe),
    /// List saved reports by ID, optionally filtered by a cited event.
    List(List),
    /// Inspect the saved report without opening original files.
    Show(Show),
    /// Rebuild from pinned revisions, checking originals and the exact export bytes.
    Verify(Verify),
    /// Rebuild and verify before writing the deterministic UTF-8 JSON to stdout.
    Export { report_id: String },
    /// Reproduce and verify a templated report before writing its plain text.
    Render { report_id: String },
}

#[derive(Args, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub(crate) struct Recipe {
    report_id: String,
    #[arg(long)]
    title: String,
    /// Self-reported local actor ID.
    #[arg(long)]
    author: String,
    #[arg(long, value_enum)]
    role: Role,
    /// Sequence from timeline list. Later edits are excluded.
    #[arg(long)]
    as_of: u32,
    /// Repeat for each selected event. Their input order is immaterial.
    #[arg(long = "event", required = true, value_name = "EVENT_ID")]
    event_ids: Vec<String>,
    /// Pin an exact local template revision and include the rendered text.
    #[arg(long, value_name = "TEMPLATE_ID@REVISION")]
    #[serde(default, skip_serializing_if = "Option::is_none")]
    template: Option<templates::Pin>,
}

impl Recipe {
    fn validate(&self) -> Result<()> {
        store::validate_id(&self.report_id)?;
        store::validate_source(&self.title)?;
        if let Some(pin) = &self.template {
            pin.validate()?;
        }
        validate_author(&self.author)?;
        ensure!(
            self.as_of > 0,
            "report requires a positive timeline sequence"
        );
        ensure!(
            (2..=MAX_EVENTS).contains(&self.event_ids.len()),
            "select 2 to 16 events"
        );
        let mut seen = BTreeSet::new();
        for id in &self.event_ids {
            store::validate_id(id)?;
            ensure!(seen.insert(id), "duplicate report event");
        }
        Ok(())
    }
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    /// Include reports using any revision of this event, even after withdrawal.
    #[arg(long)]
    event_id: Option<String>,
    /// Only reports pinned to a revision of this template. Omit event_id.
    #[arg(long)]
    template_id: Option<String>,
    #[command(flatten)]
    #[serde(flatten)]
    page: subjects::Page,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Show {
    report_id: String,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Verify {
    report_id: String,
    /// Optional expected lowercase SHA-256 of the exported bytes.
    #[arg(long)]
    sha256: Option<String>,
    /// Compare a previously exported file supplied on stdin.
    #[arg(long, conflicts_with = "sha256")]
    #[serde(skip)]
    stdin: bool,
}

impl Command {
    pub(crate) fn writes(&self) -> bool {
        matches!(self, Self::Create(_))
    }

    // Read a bounded file before taking the engagement lock. External JSON
    // is never parsed or used to choose the report or its inputs.
    pub(crate) fn read_input(&mut self) -> Result<()> {
        if let Self::Verify(input) = self
            && input.stdin
        {
            let mut bytes = Vec::new();
            std::io::stdin()
                .take(store::MAX_INLINE as u64 + 1)
                .read_to_end(&mut bytes)?;
            ensure!(
                bytes.len() <= store::MAX_INLINE,
                "report input exceeds 1 MiB"
            );
            input.sha256 = Some(store::sha256_hex(&bytes));
        }
        Ok(())
    }

    pub(crate) fn validate(&self) -> Result<()> {
        match self {
            Self::Create(input) => input.validate(),
            Self::List(input) => {
                ensure!(
                    input.event_id.is_none() || input.template_id.is_none(),
                    "choose event_id or template_id"
                );
                if let Some(id) = input.event_id.as_ref().or(input.template_id.as_ref()) {
                    store::validate_id(id)?;
                }
                input.page.validate()
            }
            Self::Show(input) => store::validate_id(&input.report_id),
            Self::Verify(input) => {
                ensure!(
                    input.sha256.as_deref().is_none_or(is_digest),
                    "invalid report SHA-256"
                );
                store::validate_id(&input.report_id)
            }
            Self::Export { report_id } | Self::Render { report_id } => {
                store::validate_id(report_id)
            }
        }
    }

    pub(crate) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Vec<u8>> {
        let value = match self {
            Self::Create(mut recipe) => {
                recipe.event_ids.sort();
                let saved = load(client, owner, &recipe.report_id).await?;
                if let Some(previous) = &saved {
                    ensure!(previous.recipe()? == recipe, "report ID conflict");
                }
                // Even a retry must still reproduce the stored bytes.
                let report = generate(root, client, owner, &recipe).await?;
                if let Some(previous) = &saved {
                    previous.check(&report)?;
                } else {
                    save(client, owner, &recipe, &report).await?;
                }
                json!({"format":"tinybrain.report.receipt.v1","engagement_id":owner,
                    "report_id":recipe.report_id,"as_of":recipe.as_of,"created":saved.is_none(),
                    "sha256":report.sha256,"bytes":report.bytes.len()})
            }
            Self::List(input) => list(client, owner, input).await?,
            Self::Show(input) => {
                let report = load(client, owner, &input.report_id)
                    .await?
                    .context("report not found")?;
                json!({"format":"tinybrain.report.saved.v1","engagement_id":owner,
                    "report_id":input.report_id,"sha256":report.sha256,"bytes":report.bytes.len(),
                    "report":report.document})
            }
            Self::Verify(input) => {
                let report = reproduce(root, client, owner, &input.report_id).await?;
                ensure!(
                    input
                        .sha256
                        .as_ref()
                        .is_none_or(|expected| expected == &report.sha256),
                    "report digest mismatch"
                );
                let inputs = &report.document["inputs"];
                let mut reply = json!({"format":"tinybrain.report.verification.v1","engagement_id":owner,
                    "report_id":input.report_id,"method":METHOD,"sha256":report.sha256,
                    "bytes":report.bytes.len(),"matched_external_digest":input.sha256.is_some(),
                    "verified_events":inputs["events"].as_array().context("missing events")?.len(),
                    "verified_originals":inputs["originals"].as_array().context("missing originals")?.len()});
                if let Some(presentation) = report.document.get("presentation") {
                    reply["rendered_sha256"] = presentation["sha256"].clone();
                    reply["template_sha256"] = inputs["template"]["sha256"].clone();
                }
                reply
            }
            Self::Render { report_id } => {
                let report = reproduce(root, client, owner, &report_id).await?;
                let text = report.document["presentation"]["text"]
                    .as_str()
                    .context("report has no template")?;
                return Ok(text.as_bytes().to_vec());
            }
            Self::Export { report_id } => {
                return Ok(reproduce(root, client, owner, &report_id).await?.bytes);
            }
        };
        Ok(serde_json::to_vec(&value)?)
    }
}

// Both report formats use sorted object keys, compact JSON, integer numbers, UTF-8
// and exactly one LF. No build, path, locale or export time enters the digest.
fn encode(value: &mut Value) -> Result<Vec<u8>> {
    value.sort_all_objects();
    let mut bytes = serde_json::to_vec(value)?;
    bytes.push(b'\n');
    ensure!(bytes.len() <= store::MAX_INLINE, "report exceeds 1 MiB");
    Ok(bytes)
}

struct Report {
    document: Value,
    bytes: Vec<u8>,
    sha256: String,
}

impl Report {
    fn new(mut document: Value) -> Result<Self> {
        let bytes = encode(&mut document)?;
        let sha256 = store::sha256_hex(&bytes);
        Ok(Self {
            document,
            bytes,
            sha256,
        })
    }

    fn recipe(&self) -> Result<Recipe> {
        let recipe: Recipe = serde_json::from_value(self.document["selection"].clone())?;
        recipe.validate()?;
        Ok(recipe)
    }

    fn check(&self, regenerated: &Self) -> Result<()> {
        ensure!(
            self.bytes == regenerated.bytes,
            "report reproduction mismatch"
        );
        Ok(())
    }

    async fn rebuild(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        recipe: &Recipe,
    ) -> Result<Self> {
        let regenerated = generate(root, client, owner, recipe).await?;
        self.check(&regenerated)?;
        Ok(regenerated)
    }
}

async fn reproduce(root: &Path, client: &Client, owner: &str, id: &str) -> Result<Report> {
    let saved = load(client, owner, id).await?.context("report not found")?;
    saved.rebuild(root, client, owner, &saved.recipe()?).await
}

pub(in crate::findings) async fn search(
    root: &Path,
    client: &Client,
    owner: &str,
    id: &str,
    filters: &Filters,
) -> Result<Option<Value>> {
    // Match the saved selection, even if its events have since been withdrawn.
    // Open originals only for hits and require the same replay as report verify.
    let saved = load(client, owner, id).await?.context("report not found")?;
    let recipe = saved.recipe()?;
    let mut fields = vec![id, recipe.title.as_str()];
    fields.extend(recipe.event_ids.iter().map(String::as_str));
    if !filters.actor(&recipe.author, recipe.role) || !filters.text(&fields) {
        return Ok(None);
    }
    let verified = saved.rebuild(root, client, owner, &recipe).await?;
    Ok(Some(json!({
        "title":recipe.title, "author":recipe.author, "role":recipe.role,
        "as_of":recipe.as_of, "event_ids":recipe.event_ids,
        "research":{"target":"report","id":id,"sha256":verified.sha256},
    })))
}

pub(in crate::findings) async fn verified_digest(
    root: &Path,
    client: &Client,
    owner: &str,
    id: &str,
) -> Result<String> {
    Ok(reproduce(root, client, owner, id).await?.sha256)
}

async fn select(client: &Client, owner: &str, recipe: &Recipe) -> Result<Vec<Revision>> {
    let as_of = snapshot(client, owner, Some(recipe.as_of)).await?;
    let selected = Predicate::or(
        recipe
            .event_ids
            .iter()
            .map(|id| Predicate::eq("event_id", id.as_str()))
            .collect(),
    );
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "rows",
            visible(revisions(), as_of)
                .where_(selected)
                .order_by("sort_key", Order::Asc)
                .limit(MAX_EVENTS + 1)
                .values(FIELDS.to_vec()),
        )
        .returning(["rows"]);
    let result: Value = client.query(QueryRequest::read(query)).send().await?;
    let events = result["rows"]
        .as_array()
        .context("invalid report selection")?
        .iter()
        .map(decode)
        .collect::<Result<Vec<_>>>()?;
    let mut ids: Vec<_> = events.iter().map(|r| r.entry.event_id.as_str()).collect();
    ids.sort_unstable();
    ensure!(
        ids == recipe.event_ids,
        "each selected event must be active at the requested sequence"
    );
    Ok(events)
}

async fn generate(root: &Path, client: &Client, owner: &str, recipe: &Recipe) -> Result<Report> {
    let events = select(client, owner, recipe).await?;
    let mut originals = BTreeMap::new();
    let mut bounds = Vec::new();
    let (mut observed, mut reported, mut inferred) = (0, 0, 0);
    for event in &events {
        let entry = &event.entry;
        let occurrence = entry.occurrence.as_ref().context("inactive report event")?;
        bounds.push(occurrence.bounds()?);
        match occurrence.basis {
            Basis::Observed => observed += 1,
            Basis::Reported => reported += 1,
            Basis::Inferred => inferred += 1,
        }
        verify_citation(root, client, owner, entry, &mut originals).await?;
    }
    let mut comparisons = Vec::new();
    for (i, left) in events.iter().enumerate() {
        for (j, right) in events.iter().enumerate().skip(i + 1) {
            comparisons.push(
                json!({"left":left.entry.event_id,"right":right.entry.event_id,
                "relation":relation(bounds[i],bounds[j])}),
            );
        }
    }
    let mut inputs =
        json!({"events":events,"originals":originals.into_values().collect::<Vec<_>>()});
    let selection = serde_json::to_value(recipe)?;
    let analysis = json!({"basis_counts":{"observed":observed,"reported":reported,"inferred":inferred},
        "comparisons":comparisons});
    // A report without a template retains the exact v1 schema and encoding.
    let mut document = json!({"format":FORMAT,"engagement_id":owner,"method":METHOD,
        "selection":selection,"analysis":analysis});
    if let Some(pin) = &recipe.template {
        let template = pin.resolve(client, owner).await?;
        document["format"] = json!(TEMPLATED_FORMAT);
        document["presentation"] = template.presentation(&selection, &inputs, &analysis)?;
        inputs["template"] = serde_json::to_value(template)?;
    }
    document["inputs_sha256"] = json!(store::sha256_hex(&encode(&mut inputs)?));
    document["inputs"] = inputs;
    Report::new(document)
}

pub(in crate::findings) fn reports() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("owner"))
        .out(Some("HAS_TIMELINE_REPORT"))
        .has_label("TimelineReportV1")
}

async fn load(client: &Client, owner: &str, id: &str) -> Result<Option<Report>> {
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as("report", reports().has("report_id", id).limit(2))
        .var_as(
            "rows",
            g().n(NodeRef::var("report"))
                .values(vec!["record", "sha256"]),
        )
        .var_as(
            "pins",
            g().n(NodeRef::var("report"))
                .out(Some("PINS_TIMELINE_REVISION"))
                .has_label("TimelineRevisionV1")
                .order_by("sort_key", Order::Asc)
                .limit(MAX_EVENTS + 1)
                .values(FIELDS.to_vec()),
        )
        .var_as(
            "template",
            g().n(NodeRef::var("report"))
                .out(Some("PINS_REPORT_TEMPLATE"))
                .has_label("ReportTemplateRevisionV1")
                .limit(2)
                .values(templates::FIELDS.to_vec()),
        )
        .returning(["rows", "pins", "template"]);
    let result: Value = client.query(QueryRequest::read(query)).send().await?;
    let rows = result["rows"].as_array().context("invalid report lookup")?;
    let [row] = rows.as_slice() else {
        ensure!(rows.is_empty(), "duplicate report ID");
        return Ok(None);
    };
    let record = row["record"].as_str().context("missing report")?;
    let report = Report::new(serde_json::from_str(record)?)?;
    ensure!(
        record.as_bytes() == report.bytes
            && row["sha256"] == report.sha256
            && report.document["engagement_id"] == owner
            && report.document["selection"]["report_id"] == id,
        "stored report integrity mismatch"
    );
    ensure!(
        report.document["method"] == METHOD,
        "unsupported report method"
    );
    let linked = result["template"]
        .as_array()
        .context("invalid report template links")?;
    let doc = &report.document;
    match (
        doc["format"].as_str(),
        report.recipe()?.template,
        linked.as_slice(),
    ) {
        (Some(FORMAT), None, []) => {
            ensure!(
                doc["inputs"].get("template").is_none() && doc.get("presentation").is_none(),
                "unexpected report template"
            );
        }
        (Some(TEMPLATED_FORMAT), Some(pin), [row]) => {
            let saved = templates::decode(row)?;
            let presentation = &doc["presentation"];
            let text = presentation["text"]
                .as_str()
                .context("missing rendered report")?;
            ensure!(
                doc["inputs"]["template"] == json!(saved)
                    && saved.matches(&pin)
                    && presentation["method"] == "tinybrain.timeline.text.v1"
                    && presentation["sha256"] == store::sha256_hex(text.as_bytes()),
                "report template integrity mismatch"
            );
        }
        _ => anyhow::bail!("unsupported report format or template link mismatch"),
    }
    let pins = result["pins"]
        .as_array()
        .context("missing report links")?
        .iter()
        .map(decode)
        .collect::<Result<Vec<_>>>()?;
    ensure!(
        report.document["inputs"]["events"] == json!(pins),
        "report revision link mismatch"
    );
    Ok(Some(report))
}

async fn save(client: &Client, owner: &str, recipe: &Recipe, report: &Report) -> Result<()> {
    let events = report.document["inputs"]["events"]
        .as_array()
        .context("missing report events")?;
    let pins = events
        .iter()
        .map(|r| {
            Ok(Predicate::eq(
                "sequence",
                r["sequence"].as_i64().context("missing event sequence")?,
            ))
        })
        .collect::<Result<Vec<_>>>()?;
    let props: Vec<(&str, PropertyValue)> = vec![
        ("report_id", recipe.report_id.as_str().into()),
        ("title", recipe.title.as_str().into()),
        ("author", recipe.author.as_str().into()),
        ("as_of", i64::from(recipe.as_of).into()),
        ("event_count", (events.len() as i64).into()),
        ("sha256", report.sha256.as_str().into()),
        ("record", std::str::from_utf8(&report.bytes)?.into()),
    ];
    let batch = write_batch()
        .var_as("owner", owner_node(owner))
        .var_as("events", revisions().where_(Predicate::or(pins)))
        .var_as("report", g().add_n("TimelineReportV1", props))
        .var_as(
            "owned",
            g().n(NodeRef::var("owner"))
                .add_e(
                    "HAS_TIMELINE_REPORT",
                    NodeRef::var("report"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        )
        .var_as(
            "pinned",
            g().n(NodeRef::var("report"))
                .add_e(
                    "PINS_TIMELINE_REVISION",
                    NodeRef::var("events"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        );
    let batch = if let Some(pin) = &recipe.template {
        batch
            .var_as("template", pin.node())
            .var_as(
                "templated",
                g().n(NodeRef::var("report"))
                    .add_e(
                        "PINS_REPORT_TEMPLATE",
                        NodeRef::var("template"),
                        Vec::<(&str, &str)>::new(),
                    )
                    .count(),
            )
            .returning(["owned", "pinned", "templated"])
    } else {
        batch.returning(["owned", "pinned"])
    };
    let result: Value = client.query(QueryRequest::write(batch)).send().await?;
    ensure!(
        result["owned"] == 1
            && result["pinned"] == events.len()
            && (recipe.template.is_none() || result["templated"] == 1),
        "unexpected report link count"
    );
    Ok(())
}

async fn list(client: &Client, owner: &str, input: List) -> Result<Value> {
    let nodes = match input.event_id {
        Some(id) => revisions()
            .has("event_id", id)
            .in_(Some("PINS_TIMELINE_REVISION"))
            .has_label("TimelineReportV1"),
        None => match input.template_id {
            Some(id) => templates::revisions(&id)
                .in_(Some("PINS_REPORT_TEMPLATE"))
                .has_label("TimelineReportV1"),
            None => reports(),
        },
    };
    let batch = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "rows",
            subjects::ordered(nodes, "report_id", &input.page).values(vec![
                "report_id",
                "title",
                "author",
                "as_of",
                "event_count",
                "sha256",
            ]),
        )
        .returning(["rows"]);
    let mut result: Value = client.query(QueryRequest::read(batch)).send().await?;
    let (rows, next) = subjects::split_page(&mut result, "report_id", input.page.limit)?;
    Ok(
        json!({"format":"tinybrain.report.list.v1","engagement_id":owner,"reports":rows,"next_after":next}),
    )
}
