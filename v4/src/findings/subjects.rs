//! Engagement-owned identities and evidence-backed, revisioned finding associations.
pub(crate) mod code;
use super::{Role, default_limit, finding, original, owner_node, validate_author, validate_page};
use crate::{artifacts, store};
use anyhow::{Context, Result, bail, ensure};
use clap::{Args, ValueEnum};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Page {
    /// Continue strictly after the last returned ID.
    #[arg(long, allow_hyphen_values = true)]
    pub(super) after: Option<String>,
    #[arg(long, default_value_t=default_limit())]
    #[serde(default = "default_limit")]
    #[schemars(range(min = 1, max = 100))]
    pub(super) limit: u32,
}

impl Page {
    pub(super) fn validate(&self) -> Result<()> {
        if let Some(id) = &self.after {
            store::validate_id(id)?;
        }
        ensure!((1..=100).contains(&self.limit), "limit must be 1 to 100");
        Ok(())
    }
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Subjects {
    #[arg(long, value_enum)]
    kind: Option<Kind>,
    #[command(flatten)]
    #[serde(flatten)]
    filters: code::Filters,
    #[command(flatten)]
    #[serde(flatten)]
    page: Page,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Links {
    /// Supply exactly one endpoint.
    #[arg(long)]
    finding_id: Option<String>,
    #[arg(long)]
    subject_id: Option<String>,
    #[arg(long)]
    #[serde(default)]
    include_withdrawn: bool,
    #[command(flatten)]
    #[serde(flatten)]
    page: Page,
}

impl Links {
    pub(super) fn validate(&self) -> Result<()> {
        self.page.validate()?;
        match (&self.finding_id, &self.subject_id) {
            (Some(id), None) | (None, Some(id)) => store::validate_id(id),
            _ => bail!("supply exactly one of finding_id or subject_id"),
        }
    }
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct History {
    finding_id: String,
    subject_id: String,
    /// Return link revisions strictly after this number.
    #[arg(long, default_value_t = 0)]
    #[serde(default)]
    after: u32,
    #[arg(long,default_value_t=default_limit())]
    #[serde(default = "default_limit")]
    limit: u32,
}

impl History {
    pub(super) fn validate(&self) -> Result<()> {
        validate_page(&self.finding_id, self.limit)?;
        store::validate_id(&self.subject_id)
    }
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
enum Kind {
    Asset,
    Component,
    Code,
}

impl Kind {
    fn label(self) -> &'static str {
        match self {
            Self::Asset => "asset",
            Self::Component => "component",
            Self::Code => "code",
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
enum Basis {
    Observed,
    Asserted,
    Inferred,
}

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
enum State {
    Active,
    Withdrawn,
}

#[derive(Args, Serialize, Deserialize, PartialEq, Eq)]
struct Subject {
    /// Stable ID for this asset or this particular component version.
    subject_id: String,
    #[arg(long, value_enum)]
    kind: Kind,
    #[arg(long)]
    name: String,
    /// Optional component version. A different version needs a different ID.
    #[arg(long)]
    version: Option<String>,
    #[arg(skip)]
    #[serde(skip_serializing_if = "Option::is_none")]
    location: Option<Box<code::Location>>,
}

#[derive(Args, Serialize, Deserialize, PartialEq, Eq)]
pub(crate) struct Edit {
    finding_id: String,
    #[command(flatten)]
    #[serde(flatten)]
    subject: Subject,
    #[command(flatten)]
    #[serde(flatten)]
    decision: Decision,
}

#[derive(Args, Serialize, Deserialize, PartialEq, Eq)]
struct Decision {
    /// Latest link revision for this pair. Zero creates the first link.
    #[arg(long, default_value_t = 0)]
    base: u32,
    #[arg(long, value_enum, default_value = "active")]
    state: State,
    #[arg(long)]
    author: String,
    #[arg(long, value_enum, default_value = "human")]
    role: Role,
    #[arg(long, value_enum)]
    basis: Basis,
    /// Native acquisition supporting this link decision.
    #[arg(long)]
    evidence: String,
    #[arg(long)]
    note: Option<String>,
}

impl Edit {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.finding_id)?;
        store::validate_id(&self.subject.subject_id)?;
        store::validate_source(&self.subject.name)?;
        if let Some(version) = &self.subject.version {
            ensure!(
                self.subject.kind == Kind::Component,
                "version applies only to a component"
            );
            store::validate_source(version)?;
        }
        ensure!(
            self.subject.kind != Kind::Code,
            "use finding locate for code subjects"
        );
        self.decision.validate()
    }
}

impl Decision {
    fn validate(&self) -> Result<()> {
        validate_author(&self.author)?;
        store::validate_id(&self.evidence)?;
        if let Some(note) = &self.note {
            store::validate_source(note)?;
        }
        ensure!(self.base < u32::MAX, "link revisions exhausted");
        ensure!(
            self.base > 0 || self.state == State::Active,
            "first link must be active"
        );
        Ok(())
    }
}

#[derive(Serialize, Deserialize)]
struct Revision {
    revision: u32,
    recorded_unix_ms: u64,
    evidence_sha256: String,
    #[serde(flatten)]
    edit: Edit,
}

fn subjects() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("owner"))
        .out(Some("HAS_SUBJECT"))
        .has_label("FindingSubjectV1")
}

fn from_finding() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("finding"))
        .out(Some("HAS_SUBJECT_LINK"))
        .has_label("FindingSubjectLinkV1")
}

// Use a stable endpoint ID as the cursor. The extra row distinguishes the last full page.
pub(super) fn ordered(
    nodes: Traversal<OnNodes, ReadOnly>,
    key: &str,
    page: &Page,
) -> Traversal<OnNodes, ReadOnly> {
    let nodes = match &page.after {
        Some(after) => nodes.where_(Predicate::gt(key, after.clone())),
        None => nodes,
    };
    nodes
        .order_by(key, Order::Asc)
        .limit(page.limit as usize + 1)
}

pub(super) fn split_page(
    result: &mut Value,
    key: &str,
    limit: u32,
) -> Result<(Vec<Value>, Option<String>)> {
    let mut rows: Vec<Value> = serde_json::from_value(result["rows"].take())?;
    let next = if rows.len() > limit as usize {
        rows.pop();
        Some(
            rows.last().context("empty page")?[key]
                .as_str()
                .context("missing cursor")?
                .to_owned(),
        )
    } else {
        None
    };
    Ok((rows, next))
}

pub(super) async fn findings(client: &Client, owner: &str, page: Page) -> Result<Value> {
    let (findings, next) = finding_heads(client, owner, page).await?;
    Ok(json!({"engagement_id":owner,"findings":findings,"next_after":next}))
}

#[derive(Serialize, Deserialize)]
pub(super) struct Head {
    #[serde(rename(deserialize = "key"))]
    pub finding_id: String,
    #[serde(rename(deserialize = "revision"))]
    pub latest_revision: u32,
}

pub(super) async fn finding_heads(
    client: &Client,
    owner: &str,
    page: Page,
) -> Result<(Vec<Head>, Option<String>)> {
    let nodes = g()
        .n(NodeRef::var("owner"))
        .out(Some("HAS_FINDING"))
        .has_label("FindingV1");
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "rows",
            ordered(nodes, "key", &page).values(vec!["key", "revision"]),
        )
        .returning(["rows"]);
    let mut result: Value = client.query(QueryRequest::read(query)).send().await?;
    let (rows, next) = split_page(&mut result, "key", page.limit)?;
    let heads = rows
        .into_iter()
        .map(serde_json::from_value)
        .collect::<Result<_, _>>()?;
    Ok((heads, next))
}

impl Subjects {
    pub(super) fn validate(&self) -> Result<()> {
        self.page.validate()?;
        self.filters.validate(self.kind)
    }
}

pub(super) async fn list(client: &Client, owner: &str, input: Subjects) -> Result<Value> {
    let mut nodes = input.filters.apply(subjects());
    if let Some(kind) = input.kind {
        nodes = nodes.has("kind", kind.label());
    }
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "rows",
            ordered(nodes, "key", &input.page).values(vec!["key", "record"]),
        )
        .returning(["rows"]);
    let mut result: Value = client.query(QueryRequest::read(query)).send().await?;
    let (rows, next) = split_page(&mut result, "key", input.page.limit)?;
    let mut entries = Vec::new();
    for row in rows {
        let subject: Subject =
            serde_json::from_str(row["record"].as_str().context("missing subject")?)?;
        ensure!(
            row["key"] == subject.subject_id,
            "subject identity mismatch"
        );
        entries.push(subject);
    }
    Ok(json!({"engagement_id":owner,"subjects":entries,"next_after":next}))
}

pub(super) async fn links(client: &Client, owner: &str, input: Links) -> Result<Value> {
    let query = read_batch().var_as("owner", owner_node(owner));
    let (query, mut nodes, key) = if let Some(id) = &input.finding_id {
        (
            query
                .var_as("finding", finding(id))
                .var_as("targets", g().n(NodeRef::var("finding")).count()),
            from_finding(),
            "subject_id",
        )
    } else {
        let id = input.subject_id.as_deref().context("missing subject ID")?;
        let nodes = g()
            .n(NodeRef::var("subject"))
            .in_(Some("FOR_SUBJECT"))
            .has_label("FindingSubjectLinkV1");
        (
            query
                .var_as("subject", subjects().has("key", id))
                .var_as("targets", g().n(NodeRef::var("subject")).count()),
            nodes,
            "finding_id",
        )
    };
    if !input.include_withdrawn {
        nodes = nodes.has("active", true);
    }
    let query = query
        .var_as(
            "rows",
            ordered(nodes, key, &input.page).values(vec![
                "finding_id",
                "subject_id",
                "revision",
                "record",
            ]),
        )
        .returning(["targets", "rows"]);
    let mut result: Value = client.query(QueryRequest::read(query)).send().await?;
    ensure!(result["targets"] == 1, "finding or subject not found");
    let (rows, next) = split_page(&mut result, key, input.page.limit)?;
    let mut links = Vec::new();
    for row in rows {
        let revision = decode(&row)?;
        ensure!(
            row["finding_id"] == revision.edit.finding_id
                && row["subject_id"] == revision.edit.subject.subject_id,
            "link endpoint mismatch"
        );
        links.push(revision);
    }
    Ok(
        json!({"format":"tinybrain.finding.links.v1","engagement_id":owner,"links":links,"next_after":next}),
    )
}

fn decode(row: &Value) -> Result<Revision> {
    let revision: Revision =
        serde_json::from_str(row["record"].as_str().context("missing link record")?)?;
    ensure!(
        row["revision"] == revision.revision
            && revision.edit.decision.base.checked_add(1) == Some(revision.revision),
        "invalid link revision"
    );
    Ok(revision)
}

async fn window(
    client: &Client,
    owner: &str,
    page: &History,
) -> Result<(Option<Subject>, u32, Vec<Revision>)> {
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as("finding", finding(&page.finding_id))
        .var_as("targets", g().n(NodeRef::var("finding")).count())
        .var_as(
            "subject",
            subjects()
                .has("key", page.subject_id.as_str())
                .limit(2)
                .values(vec!["record"]),
        )
        .var_as(
            "link",
            from_finding().has("subject_id", page.subject_id.as_str()),
        )
        .var_as("head", g().n(NodeRef::var("link")).values(vec!["revision"]))
        .var_as(
            "rows",
            g().n(NodeRef::var("link"))
                .out(Some("HAS_LINK_REVISION"))
                .where_(Predicate::gt("revision", i64::from(page.after)))
                .order_by("revision", Order::Asc)
                .limit(page.limit as usize)
                .values(vec!["revision", "record"]),
        )
        .returning(["targets", "subject", "head", "rows"]);
    let result: Value = client.query(QueryRequest::read(query)).send().await?;
    ensure!(result["targets"] == 1, "finding not found");
    let subject = match result["subject"]
        .as_array()
        .context("invalid subject query")?
        .as_slice()
    {
        [] => None,
        [one] => Some(serde_json::from_str(
            one["record"].as_str().context("missing subject")?,
        )?),
        _ => bail!("duplicate subject ID"),
    };
    let head: u32 = match result["head"]
        .as_array()
        .context("invalid link header")?
        .as_slice()
    {
        [] => 0,
        [one] => serde_json::from_value(one["revision"].clone())?,
        _ => bail!("duplicate finding link"),
    };
    ensure!(head == 0 || subject.is_some(), "missing linked subject");
    let mut rows = Vec::new();
    for row in result["rows"].as_array().context("invalid link history")? {
        let revision = decode(row)?;
        ensure!(
            revision.edit.finding_id == page.finding_id
                && Some(&revision.edit.subject) == subject.as_ref()
                && u64::from(revision.revision) == u64::from(page.after) + rows.len() as u64 + 1,
            "link history mismatch"
        );
        rows.push(revision);
    }
    ensure!(
        rows.len() == head.saturating_sub(page.after).min(page.limit) as usize,
        "incomplete link history"
    );
    Ok((subject, head, rows))
}

pub(super) async fn history(client: &Client, owner: &str, page: History) -> Result<Value> {
    let (_, head, rows) = window(client, owner, &page).await?;
    ensure!(head > 0, "finding link not found");
    let next = rows.last().map(|r| r.revision).filter(|n| *n < head);
    Ok(
        json!({"format":"tinybrain.finding.link-history.v1","engagement_id":owner,
        "finding_id":page.finding_id,"subject_id":page.subject_id,"latest_revision":head,"revisions":rows,"next_after":next}),
    )
}

pub(super) async fn append(root: &Path, client: &Client, owner: &str, edit: Edit) -> Result<Value> {
    let page = History {
        finding_id: edit.finding_id.clone(),
        subject_id: edit.subject.subject_id.clone(),
        after: edit.decision.base,
        limit: 1,
    };
    let (subject, head, rows) = window(client, owner, &page).await?;
    ensure!(
        subject.as_ref().is_none_or(|s| *s == edit.subject),
        "subject ID already has different identity fields"
    );
    ensure!(edit.decision.base <= head, "link revision conflict");
    let (receipt, _) =
        artifacts::open_verified(root, client, owner, &edit.decision.evidence).await?;
    let digest = receipt["sha256"]
        .as_str()
        .context("missing original digest")?;
    let response = |revision: &Revision, created: bool| json!({"format":"tinybrain.finding.link.v1","engagement_id":owner,"link":revision,"created":created});
    if let Some(old) = rows.first() {
        ensure!(
            old.edit == edit && old.evidence_sha256 == digest,
            "link revision conflict"
        );
        return Ok(response(old, false));
    }
    let revision = Revision {
        revision: head + 1,
        recorded_unix_ms: SystemTime::now()
            .duration_since(UNIX_EPOCH)?
            .as_millis()
            .try_into()?,
        evidence_sha256: digest.to_owned(),
        edit,
    };
    let new_repository = match &revision.edit.subject.location {
        Some(location) => location.check_repository(client, owner).await?,
        None => false,
    };
    save(client, owner, &revision, subject.is_none(), new_repository).await?;
    Ok(response(&revision, true))
}

async fn save(
    client: &Client,
    owner: &str,
    row: &Revision,
    new_subject: bool,
    new_repository: bool,
) -> Result<()> {
    let edit = &row.edit;
    let subject = &edit.subject;
    let record = serde_json::to_string(row)?;
    let number = i64::from(row.revision);
    let active = edit.decision.state == State::Active;
    let batch = write_batch()
        .var_as("owner", owner_node(owner))
        .var_as("finding", finding(&edit.finding_id))
        .var_as("original", original(&edit.decision.evidence));
    let batch = if new_subject {
        let identity = serde_json::to_string(subject)?;
        let mut fields = vec![
            ("key", subject.subject_id.as_str()),
            ("kind", subject.kind.label()),
            ("record", identity.as_str()),
        ];
        if let Some(location) = &subject.location {
            fields.extend(location.index_fields());
        }
        let batch = batch
            .var_as("subject", g().add_n("FindingSubjectV1", fields))
            .var_as(
                "owned",
                g().n(NodeRef::var("owner")).add_e(
                    "HAS_SUBJECT",
                    NodeRef::var("subject"),
                    Vec::<(&str, &str)>::new(),
                ),
            );
        match &subject.location {
            Some(location) => location.connect(batch, new_repository),
            None => batch,
        }
    } else {
        batch.var_as(
            "subject",
            subjects().has("key", subject.subject_id.as_str()),
        )
    };
    let batch = if edit.decision.base == 0 {
        let props: Vec<(&str, PropertyValue)> = vec![
            ("finding_id", edit.finding_id.as_str().into()),
            ("subject_id", subject.subject_id.as_str().into()),
            ("active", active.into()),
            ("revision", number.into()),
            ("record", record.as_str().into()),
        ];
        batch
            .var_as("link", g().add_n("FindingSubjectLinkV1", props))
            .var_as(
                "attached",
                g().n(NodeRef::var("finding")).add_e(
                    "HAS_SUBJECT_LINK",
                    NodeRef::var("link"),
                    Vec::<(&str, &str)>::new(),
                ),
            )
            .var_as(
                "target",
                g().n(NodeRef::var("link")).add_e(
                    "FOR_SUBJECT",
                    NodeRef::var("subject"),
                    Vec::<(&str, &str)>::new(),
                ),
            )
    } else {
        batch.var_as(
            "link",
            from_finding()
                .has("subject_id", subject.subject_id.as_str())
                .set_property("revision", number)
                .set_property("active", active)
                .set_property("record", record.as_str()),
        )
    };
    let props: Vec<(&str, PropertyValue)> = vec![
        ("revision", number.into()),
        ("record", record.as_str().into()),
    ];
    let batch = batch
        .var_as("event", g().add_n("FindingLinkRevisionV1", props))
        .var_as(
            "saved",
            g().n(NodeRef::var("link"))
                .add_e(
                    "HAS_LINK_REVISION",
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
        .returning(["saved", "cited"]);
    let result: Value = client.query(QueryRequest::write(batch)).send().await?;
    ensure!(
        result == json!({"saved":1,"cited":1}),
        "unexpected link revision or citation count"
    );
    Ok(())
}
