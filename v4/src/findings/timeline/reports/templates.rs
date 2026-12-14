//! Portable definitions and local, append-only template revision histories.
mod render;
use super::encode;
use crate::{
    findings::{Role, default_limit, owner_node, subjects, validate_author, validate_page},
    migration::files::is_digest,
    store,
};
use anyhow::{Context, Result, bail, ensure};
use clap::{Args, Subcommand};
use helix_db::{Client, dsl::prelude::*};
use render::Definition;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    io::Read,
    str::FromStr,
    time::{SystemTime, UNIX_EPOCH},
};

const MAX_DEFINITION: usize = 16 * 1024;

#[derive(Subcommand)]
pub(crate) enum Command {
    /// Read a complete JSON definition from stdin. Use base zero for a new template.
    Put(Edit),
    /// List template IDs and their latest revisions.
    List(subjects::Page),
    /// Inspect one revision, its editor and its exact definition.
    Show(Pin),
    /// List edits in revision order.
    History(History),
    /// Write only the portable definition as UTF-8 JSON.
    Export(Pin),
}

#[derive(Args)]
pub(crate) struct Edit {
    template_id: String,
    #[arg(long)]
    base: u32,
    #[arg(long)]
    author: String,
    #[arg(long, value_enum)]
    role: Role,
    /// Reason for this revision.
    #[arg(long)]
    note: String,
    /// Expected lowercase digest of the canonical definition.
    #[arg(long)]
    sha256: Option<String>,
    #[arg(skip)]
    definition: Option<Definition>,
}

#[derive(Args, PartialEq, Eq, Clone, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Pin {
    template_id: String,
    #[arg(long)]
    #[schemars(range(min = 1))]
    revision: u32,
}

impl FromStr for Pin {
    type Err = anyhow::Error;
    fn from_str(s: &str) -> Result<Self> {
        let (id, n) = s.split_once('@').context("expected TEMPLATE_ID@REVISION")?;
        Ok(Self {
            template_id: id.to_owned(),
            revision: n.parse().context("invalid template revision")?,
        })
    }
}

impl Pin {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.template_id)?;
        ensure!(self.revision > 0, "template revision starts at 1");
        Ok(())
    }

    pub(super) fn node(&self) -> Traversal<OnNodes, ReadOnly> {
        revisions(&self.template_id).has("revision", i64::from(self.revision))
    }

    pub(super) async fn resolve(&self, client: &Client, owner: &str) -> Result<Revision> {
        self.validate()?;
        let (head, mut rows) =
            window(client, owner, &self.template_id, self.revision - 1, 1).await?;
        ensure!(self.revision <= head, "template revision not found");
        rows.pop().context("template revision not found")
    }
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct History {
    template_id: String,
    #[arg(long, default_value_t = 0)]
    #[serde(default)]
    after: u32,
    #[arg(long,default_value_t=default_limit())]
    #[serde(default = "default_limit")]
    #[schemars(range(min = 1, max = 100))]
    limit: u32,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Revision {
    template_id: String,
    revision: u32,
    author: String,
    role: Role,
    note: String,
    recorded_unix_ms: u64,
    sha256: String,
    definition: Definition,
}

impl Revision {
    pub(super) fn matches(&self, pin: &Pin) -> bool {
        self.template_id == pin.template_id && self.revision == pin.revision
    }

    fn summary(&self) -> Value {
        json!({"template_id":self.template_id,"revision":self.revision,"author":self.author,
            "role":self.role,"note":self.note,"recorded_unix_ms":self.recorded_unix_ms,
            "sha256":self.sha256,"name":self.definition.name})
    }

    pub(super) fn presentation(
        &self,
        selection: &Value,
        inputs: &Value,
        analysis: &Value,
    ) -> Result<Value> {
        let text = self.definition.render(selection, inputs, analysis)?;
        Ok(
            json!({"method":"tinybrain.timeline.text.v1","sha256":store::sha256_hex(text.as_bytes()),"text":text}),
        )
    }
}

fn portable(definition: &Definition) -> Result<Vec<u8>> {
    definition.validate()?;
    let bytes = encode(&mut serde_json::to_value(definition)?)?;
    ensure!(
        bytes.len() <= MAX_DEFINITION,
        "canonical template exceeds 16 KiB"
    );
    Ok(bytes)
}

impl Command {
    pub(crate) fn writes(&self) -> bool {
        matches!(self, Self::Put(_))
    }

    pub(crate) fn read_input(&mut self) -> Result<()> {
        if let Self::Put(input) = self {
            let mut bytes = Vec::new();
            std::io::stdin()
                .take(MAX_DEFINITION as u64 + 1)
                .read_to_end(&mut bytes)?;
            ensure!(
                bytes.len() <= MAX_DEFINITION,
                "template input exceeds 16 KiB"
            );
            input.definition =
                Some(serde_json::from_slice(&bytes).context("invalid template JSON")?);
        }
        Ok(())
    }

    pub(crate) fn validate(&self) -> Result<()> {
        match self {
            Self::Put(edit) => {
                store::validate_id(&edit.template_id)?;
                validate_author(&edit.author)?;
                store::validate_source(&edit.note)?;
                ensure!(edit.base < u32::MAX, "invalid template base");
                ensure!(
                    edit.sha256.as_deref().is_none_or(is_digest),
                    "invalid template SHA-256"
                );
                let definition = edit
                    .definition
                    .as_ref()
                    .context("missing template definition")?;
                definition.validate()
            }
            Self::List(page) => page.validate(),
            Self::Show(pin) | Self::Export(pin) => pin.validate(),
            Self::History(input) => validate_page(&input.template_id, input.limit),
        }
    }

    pub(crate) async fn apply(self, client: &Client, owner: &str) -> Result<Vec<u8>> {
        let output = match self {
            Self::Put(edit) => append(client, owner, edit).await?,
            Self::List(page) => list(client, owner, page).await?,
            Self::Show(pin) => {
                let revision = pin.resolve(client, owner).await?;
                json!({"format":"tinybrain.template.saved.v1","engagement_id":owner,"template":revision})
            }
            Self::Export(pin) => return portable(&pin.resolve(client, owner).await?.definition),
            Self::History(input) => {
                let (head, rows) =
                    window(client, owner, &input.template_id, input.after, input.limit).await?;
                ensure!(head > 0, "template not found");
                let next = rows.last().map(|r| r.revision).filter(|n| *n < head);
                let edits: Vec<_> = rows.iter().map(Revision::summary).collect();
                json!({"format":"tinybrain.template.history.v1","engagement_id":owner,
                    "template_id":input.template_id,"latest_revision":head,"revisions":edits,"next_after":next})
            }
        };
        Ok(serde_json::to_vec(&output)?)
    }
}

fn templates() -> Traversal<OnNodes, ReadOnly> {
    g().n(NodeRef::var("owner"))
        .out(Some("HAS_REPORT_TEMPLATE"))
        .has_label("ReportTemplateV1")
}

pub(super) fn revisions(id: &str) -> Traversal<OnNodes, ReadOnly> {
    templates()
        .has("template_id", id)
        .out(Some("HAS_TEMPLATE_REVISION"))
        .has_label("ReportTemplateRevisionV1")
}

pub(super) fn decode(row: &Value) -> Result<Revision> {
    let saved: Revision =
        serde_json::from_str(row["record"].as_str().context("missing template record")?)?;
    ensure!(
        row["revision"] == saved.revision
            && row["template_id"] == saved.template_id
            && store::sha256_hex(&portable(&saved.definition)?) == saved.sha256,
        "template integrity mismatch"
    );
    Ok(saved)
}

pub(super) const FIELDS: [&str; 3] = ["template_id", "revision", "record"];

async fn list(client: &Client, owner: &str, page: subjects::Page) -> Result<Value> {
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "rows",
            subjects::ordered(templates(), "template_id", &page).values(vec![
                "template_id",
                "name",
                "latest_revision",
                "sha256",
            ]),
        )
        .returning(["rows"]);
    let mut result: Value = client.query(QueryRequest::read(query)).send().await?;
    let (rows, next) = subjects::split_page(&mut result, "template_id", page.limit)?;
    Ok(
        json!({"format":"tinybrain.template.list.v1","engagement_id":owner,"templates":rows,"next_after":next}),
    )
}

async fn window(
    client: &Client,
    owner: &str,
    id: &str,
    after: u32,
    limit: u32,
) -> Result<(u32, Vec<Revision>)> {
    let query = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "head",
            templates()
                .has("template_id", id)
                .limit(2)
                .values(vec!["latest_revision"]),
        )
        .var_as(
            "rows",
            revisions(id)
                .where_(Predicate::gt("revision", i64::from(after)))
                .order_by("revision", Order::Asc)
                .limit(limit as usize)
                .values(FIELDS.to_vec()),
        )
        .returning(["head", "rows"]);
    let result: Value = client.query(QueryRequest::read(query)).send().await?;
    let head: u32 = match result["head"]
        .as_array()
        .context("invalid template header")?
        .as_slice()
    {
        [] => 0,
        [one] => serde_json::from_value(one["latest_revision"].clone())?,
        _ => bail!("duplicate template ID"),
    };
    let mut rows = Vec::new();
    for row in result["rows"]
        .as_array()
        .context("invalid template history")?
    {
        let revision = decode(row)?;
        ensure!(
            revision.template_id == id
                && u64::from(revision.revision) == u64::from(after) + rows.len() as u64 + 1,
            "template revision out of sequence"
        );
        rows.push(revision);
    }
    ensure!(
        rows.len() == head.saturating_sub(after).min(limit) as usize,
        "incomplete template history"
    );
    Ok((head, rows))
}

async fn append(client: &Client, owner: &str, edit: Edit) -> Result<Value> {
    let definition = edit.definition.context("missing template definition")?;
    let digest = store::sha256_hex(&portable(&definition)?);
    ensure!(
        edit.sha256.is_none_or(|expected| expected == digest),
        "template digest mismatch"
    );
    let (head, mut prior) = window(client, owner, &edit.template_id, edit.base, 1).await?;
    ensure!(edit.base <= head, "template revision conflict");
    let receipt = |row: &Revision, created: bool| {
        json!({"format":"tinybrain.template.receipt.v1","engagement_id":owner,
        "created":created,"template":row.summary()})
    };
    if let Some(saved) = prior.pop() {
        ensure!(
            saved.definition == definition
                && saved.author == edit.author
                && saved.note == edit.note
                && saved.role == edit.role,
            "template revision conflict"
        );
        return Ok(receipt(&saved, false));
    }
    let row = Revision {
        template_id: edit.template_id,
        revision: head + 1,
        author: edit.author,
        role: edit.role,
        note: edit.note,
        recorded_unix_ms: SystemTime::now()
            .duration_since(UNIX_EPOCH)?
            .as_millis()
            .try_into()?,
        sha256: digest,
        definition,
    };
    save(client, owner, &row).await?;
    Ok(receipt(&row, true))
}

async fn save(client: &Client, owner: &str, row: &Revision) -> Result<()> {
    let id = row.template_id.as_str();
    let revision = i64::from(row.revision);
    let mut batch = write_batch().var_as("owner", owner_node(owner));
    if revision == 1 {
        let props: Vec<(&str, PropertyValue)> = vec![
            ("template_id", id.into()),
            ("name", row.definition.name.as_str().into()),
            ("latest_revision", revision.into()),
            ("sha256", row.sha256.as_str().into()),
        ];
        batch = batch
            .var_as("template", g().add_n("ReportTemplateV1", props))
            .var_as(
                "owned",
                g().n(NodeRef::var("owner")).add_e(
                    "HAS_REPORT_TEMPLATE",
                    NodeRef::var("template"),
                    Vec::<(&str, &str)>::new(),
                ),
            );
    } else {
        batch = batch.var_as(
            "template",
            templates()
                .has("template_id", id)
                .set_property("latest_revision", revision)
                .set_property("name", row.definition.name.as_str())
                .set_property("sha256", row.sha256.as_str()),
        );
    }
    let props: Vec<(&str, PropertyValue)> = vec![
        ("template_id", id.into()),
        ("revision", revision.into()),
        ("record", serde_json::to_string(row)?.into()),
    ];
    let batch = batch
        .var_as("revision", g().add_n("ReportTemplateRevisionV1", props))
        .var_as(
            "linked",
            g().n(NodeRef::var("template"))
                .add_e(
                    "HAS_TEMPLATE_REVISION",
                    NodeRef::var("revision"),
                    Vec::<(&str, &str)>::new(),
                )
                .count(),
        )
        .returning(["linked"]);
    let result: Value = client.query(QueryRequest::write(batch)).send().await?;
    ensure!(result["linked"] == 1, "unexpected template link count");
    Ok(())
}
