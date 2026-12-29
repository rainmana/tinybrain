//! Search one live engagement. A cursor selects the next scan window, while
//! each saved research object verifies one immutable record after later edits.
use super::{
    Role, finding_nodes, hypotheses, links, owner_node, reports, search, subjects, validate_author,
};
use crate::{migration::files::is_digest, store};
use anyhow::{Context, Result, ensure};
use clap::{Args, Subcommand, ValueEnum};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{collections::BTreeMap, path::Path};

pub(crate) mod compare;
pub(crate) mod saved;
pub(crate) mod sources;

const FORMAT: &str = "tinybrain.research.search.v1";

#[derive(Subcommand)]
pub(crate) enum Command {
    /// Search live summaries and check their evidence before returning a page.
    Search(Search),
    /// Recheck a saved research reference, even after later reviews.
    Verify(Verify),
    /// Compare two exact revisions of a finding or hypothesis. Includes private notes.
    Compare(compare::Compare),
    /// Attach a source record and attributed note to an exact decision.
    CiteSource(sources::Cite),
    /// List verified source citations for one decision, omitting notes.
    Sources(sources::List),
    /// Verify a citation including its private note and optionally compare a local edition.
    CheckSource(sources::Check),
    /// Find decisions citing changed or absent records in a selected source update.
    SourceImpact(sources::Impact),
    /// Capture every matching reference under a new, immutable name.
    SaveSearch(saved::Save),
    /// List saved names, filters and counts without opening their evidence.
    ListSearches(subjects::Page),
    /// Verify and page through the references captured at save time.
    ShowSearch(saved::Read),
    /// Compare the complete saved set with the current engagement.
    DiffSearch(saved::Read),
}

impl Command {
    pub(crate) fn writes(&self) -> bool {
        matches!(self, Self::SaveSearch(_) | Self::CiteSource(_))
    }

    pub(crate) fn validate(&self) -> Result<()> {
        match self {
            Self::Search(input) => input.validate(),
            Self::Verify(input) => input.validate(),
            Self::Compare(input) => input.validate(),
            Self::CheckSource(input) => input.validate(),
            Self::SourceImpact(input) => input.validate(),
            Self::Sources(input) => input.validate(),
            Self::CiteSource(input) => input.validate(),
            Self::SaveSearch(input) => input.validate(),
            Self::ListSearches(input) => input.validate(),
            Self::ShowSearch(input) | Self::DiffSearch(input) => input.validate(),
        }
    }

    pub(crate) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        match self {
            Self::Search(input) => input.apply(root, client, owner).await,
            Self::Verify(input) => input.apply(root, client, owner).await,
            Self::Compare(input) => Box::pin(input.apply(root, client, owner)).await,
            Self::CheckSource(input) => Box::pin(input.apply(root, client, owner)).await,
            Self::SourceImpact(input) => Box::pin(input.apply(root, client, owner)).await,
            Self::Sources(input) => Box::pin(input.apply(root, client, owner)).await,
            Self::CiteSource(input) => Box::pin(input.apply(root, client, owner)).await,
            Self::SaveSearch(input) => Box::pin(input.save(root, client, owner)).await,
            Self::ListSearches(input) => saved::list(client, owner, input).await,
            Self::ShowSearch(input) => Box::pin(input.show(root, client, owner)).await,
            Self::DiffSearch(input) => Box::pin(input.diff(root, client, owner)).await,
        }
    }
}

#[derive(
    Clone, Copy, PartialEq, Eq, PartialOrd, Ord, ValueEnum, Serialize, Deserialize, JsonSchema,
)]
#[serde(rename_all = "lowercase")]
enum DecisionTarget {
    Finding,
    Hypothesis,
}

// Only findings and hypothesis reviews have decisions with numbered revisions.
#[derive(Clone, PartialEq, Eq, PartialOrd, Ord, Args, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
struct DecisionRef {
    #[arg(long, value_enum)]
    target: DecisionTarget,
    #[arg(long, allow_hyphen_values = true)]
    id: String,
    /// Finding revision or hypothesis review sequence.
    #[arg(long)]
    #[schemars(range(min = 1))]
    revision: u32,
    /// Exact research SHA-256 returned by search or compare.
    #[arg(long)]
    sha256: String,
}

impl DecisionRef {
    fn request(&self) -> links::Request {
        links::Request {
            target: match self.target {
                DecisionTarget::Finding => links::Target::Finding,
                DecisionTarget::Hypothesis => links::Target::Hypothesis,
            },
            id: self.id.clone(),
            revision: Some(self.revision),
        }
    }

    fn validate(&self) -> Result<()> {
        ensure!(is_digest(&self.sha256), "invalid research SHA-256");
        self.request().validate()
    }

    async fn check(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        originals: &mut BTreeMap<String, String>,
    ) -> Result<()> {
        ensure!(
            Box::pin(
                self.request()
                    .digest_with_originals(root, client, owner, originals)
            )
            .await?
                == self.sha256,
            "research digest mismatch"
        );
        Ok(())
    }
}

// A continuation is valid only while the complete result identity matches.
fn window(
    scope: &str,
    len: usize,
    after: Option<&str>,
    limit: usize,
) -> Result<(std::ops::Range<usize>, Option<String>)> {
    let token = |n: usize| {
        format!(
            "{n}:{}",
            store::sha256_hex(format!("{scope}:{n}").as_bytes())
        )
    };
    let start = if let Some(cursor) = after {
        let error = "invalid research cursor";
        let (index, _) = cursor.split_once(':').context(error)?;
        let offset = index.parse::<usize>().context(error)?;
        ensure!(
            offset > 0 && offset < len && token(offset) == cursor,
            "research cursor does not match, restart the comparison"
        );
        offset
    } else {
        0
    };
    let end = (start + limit).min(len);
    Ok((start..end, (end < len).then(|| token(end))))
}

// This order is part of the v1 cursor contract. IDs are unique within a
// kind, not across the notebook.
#[derive(
    Clone, Copy, PartialEq, Eq, PartialOrd, Ord, ValueEnum, Serialize, Deserialize, JsonSchema,
)]
#[serde(rename_all = "lowercase")]
enum Kind {
    Finding,
    Hypothesis,
    Report,
    Observation,
}

impl Kind {
    fn nodes(self) -> (Traversal<OnNodes, ReadOnly>, &'static str) {
        match self {
            Self::Finding => (finding_nodes(), "key"),
            Self::Hypothesis => (hypotheses::hypotheses(), "hypothesis_id"),
            Self::Report => (reports::reports(), "report_id"),
            // Inline observations predate owner edges. The locked database
            // has exactly one validated engagement, as in observation list.
            Self::Observation => (g().n_with_label("Observation"), "key"),
        }
    }
}

#[derive(Clone, Default, PartialEq, Eq, Args, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
struct Query {
    /// One record type. By default scan findings, hypotheses, reports and observations in that order.
    #[arg(long, value_enum)]
    kind: Option<Kind>,
    /// Lowercase literal substring of ID or searchable text. No pattern syntax.
    #[arg(long, allow_hyphen_values = true)]
    text: Option<String>,
    /// Exact latest decision or review author, or report author. Excludes observations.
    #[arg(long, allow_hyphen_values = true)]
    author: Option<String>,
    /// Self-reported role of that author. Excludes observations.
    #[arg(long, value_enum)]
    role: Option<Role>,
}

#[derive(Default, Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Search {
    #[command(flatten)]
    #[serde(flatten)]
    query: Query,
    /// Continue with the same filters, even on an empty page.
    #[arg(long)]
    after: Option<String>,
    /// Number of candidate records to check (1–20, default 10).
    #[arg(long)]
    #[schemars(range(min = 1, max = 20))]
    limit: Option<u32>,
}

pub(super) struct Filters {
    text: Option<String>,
    author: Option<String>,
    role: Option<Role>,
}

impl Filters {
    pub(super) fn actor(&self, author: &str, role: Role) -> bool {
        self.author.as_deref().is_none_or(|a| a == author) && self.role.is_none_or(|r| r == role)
    }

    pub(super) fn text(&self, fields: &[&str]) -> bool {
        self.text.as_ref().is_none_or(|needle| {
            fields
                .iter()
                .any(|field| field.to_lowercase().contains(needle))
        })
    }
}

impl Query {
    fn validate(&self) -> Result<()> {
        if let Some(text) = &self.text {
            store::validate_source(text)?;
        }
        if let Some(author) = &self.author {
            validate_author(author)?;
        }
        Ok(())
    }
}

impl Search {
    fn validate(&self) -> Result<()> {
        self.query.validate()?;
        ensure!(
            self.limit.is_none_or(|n| (1..=20).contains(&n)),
            "research search limit must be 1 to 20"
        );
        ensure!(
            self.after.as_ref().is_none_or(|a| a.len() <= 210),
            "invalid research search cursor"
        );
        Ok(())
    }

    fn includes(&self, kind: Kind) -> bool {
        self.query.kind.is_none_or(|selected| kind == selected)
            && (kind != Kind::Observation
                || (self.query.author.is_none() && self.query.role.is_none()))
    }

    fn token(&self, owner: &str, kind: Kind, id: &str) -> Result<String> {
        let bytes = serde_json::to_vec(&(
            FORMAT,
            owner,
            kind,
            id,
            self.query.kind,
            &self.query.text,
            &self.query.author,
            self.query.role,
        ))?;
        let name = kind.to_possible_value().context("missing research kind")?;
        Ok(format!(
            "{}:{id}:{}",
            name.get_name(),
            store::sha256_hex(&bytes)
        ))
    }

    fn cursor(&self, owner: &str) -> Result<Option<(Kind, &str)>> {
        let Some(after) = self.after.as_deref() else {
            return Ok(None);
        };
        let invalid = "invalid research search cursor";
        let (name, rest) = after.split_once(':').context(invalid)?;
        let kind = Kind::from_str(name, false).map_err(|_| anyhow::anyhow!(invalid))?;
        let (id, _) = rest.split_once(':').context(invalid)?;
        store::validate_id(id)?;
        ensure!(
            self.includes(kind) && self.token(owner, kind, id)? == after,
            "research search cursor does not match this engagement and selection"
        );
        Ok(Some((kind, id)))
    }

    // Read one extra ID across kind boundaries, without reading its evidence.
    // A full page ending on the last ID of a kind can still have a successor.
    async fn candidates(
        &self,
        client: &Client,
        owner: &str,
    ) -> Result<(Vec<(Kind, String)>, Option<String>)> {
        let start = self.cursor(owner)?;
        let limit = self.limit.unwrap_or(10);
        let mut ids = Vec::new();
        for &kind in Kind::value_variants() {
            if !self.includes(kind) || start.is_some_and(|(first, _)| kind < first) {
                continue;
            }
            let page = subjects::Page {
                after: start
                    .filter(|(first, _)| *first == kind)
                    .map(|(_, id)| id.to_owned()),
                limit: limit - ids.len() as u32,
            };
            let (nodes, key) = kind.nodes();
            let query = read_batch()
                .var_as("owner", owner_node(owner))
                .var_as(
                    "rows",
                    subjects::ordered(nodes, key, &page).values(vec![key]),
                )
                .returning(["rows"]);
            #[derive(Deserialize)]
            struct Rows {
                rows: Vec<Value>,
            }
            let Rows { rows } = client.query(QueryRequest::read(query)).send().await?;
            for row in rows {
                if ids.len() == limit as usize {
                    let (last, id): &(Kind, String) = ids.last().context("empty research page")?;
                    let token = self.token(owner, *last, id)?;
                    return Ok((ids, Some(token)));
                }
                let id = row[key].as_str().context("missing research record ID")?;
                store::validate_id(id)?;
                ids.push((kind, id.to_owned()));
            }
        }
        Ok((ids, None))
    }

    async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let (scanned, results, next_after) = self.page(root, client, owner).await?;
        Ok(
            json!({"format":FORMAT,"engagement_id":owner,"scanned":scanned,"results":results,"next_after":next_after}),
        )
    }

    // Baselines use the same bounded, evidence-checked pages as interactive search.
    async fn page(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<(usize, Vec<Value>, Option<String>)> {
        let (ids, next_after) = self.candidates(client, owner).await?;
        let filters = Filters {
            text: self.query.text.as_deref().map(str::to_lowercase),
            author: self.query.author.clone(),
            role: self.query.role,
        };
        let mut originals = BTreeMap::new();
        let mut results = Vec::new();
        for (kind, id) in &ids {
            let hit = match kind {
                Kind::Finding => {
                    search::Selection::Research(&filters)
                        .hit(root, client, owner, id, None, &mut originals)
                        .await?
                }
                Kind::Hypothesis => hypotheses::search(root, client, owner, id, &filters).await?,
                Kind::Report => {
                    Box::pin(reports::search(root, client, owner, id, &filters)).await?
                }
                Kind::Observation => {
                    let original = observation(client, id).await?;
                    let body = std::str::from_utf8(&original.bytes).unwrap_or_default();
                    if !filters.text(&[id, &original.source, body]) {
                        continue;
                    }
                    let pin = observation_digest(owner, id, &original)?;
                    Some(
                        json!({"source": original.source, "bytes":original.bytes.len(),
                        "ingested_unix_ms": original.ingested_unix_ms, "sha256":original.sha256,
                        "research":{"target":"observation","id":id,"sha256":pin}}),
                    )
                }
            };
            if let Some(mut row) = hit {
                row["kind"] = json!(kind);
                row["id"] = json!(id);
                if *kind == Kind::Finding {
                    row["author"] = row["latest"]["author"].clone();
                    row["role"] = row["latest"]["role"].clone();
                }
                results.push(row);
            }
        }
        Ok((ids.len(), results, next_after))
    }
}

async fn observation(client: &Client, id: &str) -> Result<store::Original> {
    store::retrieve(client, id)
        .await?
        .context("observation not found")
}

// Identical raw bytes can be acquired twice, including in another engagement.
fn observation_digest(owner: &str, id: &str, original: &store::Original) -> Result<String> {
    links::digest_document(
        json!({"format":"tinybrain.observation.pin.v1","engagement_id":owner,
        "observation_id":id,"source":original.source,"ingested_unix_ms":original.ingested_unix_ms,
        "bytes":original.bytes.len(),"sha256":original.sha256}),
    )
}

#[derive(Clone, PartialEq, Eq, Args, Deserialize, Serialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Verify {
    /// Target in the saved research object.
    #[arg(long, value_enum)]
    target: Kind,
    #[arg(long, allow_hyphen_values = true)]
    id: String,
    /// Required for findings and hypotheses. Omit for reports and observations.
    #[arg(long)]
    #[serde(skip_serializing_if = "Option::is_none")]
    #[schemars(range(min = 1))]
    revision: Option<u32>,
    /// Previously saved research digest (64 lowercase hexadecimal digits).
    #[arg(long)]
    sha256: String,
}

impl Verify {
    fn request(&self) -> Option<links::Request> {
        let target = match self.target {
            Kind::Finding => links::Target::Finding,
            Kind::Hypothesis => links::Target::Hypothesis,
            Kind::Report => links::Target::Report,
            Kind::Observation => return None,
        };
        Some(links::Request {
            target,
            id: self.id.clone(),
            revision: self.revision,
        })
    }

    pub(crate) fn validate(&self) -> Result<()> {
        ensure!(is_digest(&self.sha256), "invalid research SHA-256");
        if let Some(request) = self.request() {
            request.validate()
        } else {
            ensure!(self.revision.is_none(), "observations have no revision");
            store::validate_id(&self.id)
        }
    }

    async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        self.check(root, client, owner).await?;
        Ok(
            json!({"format":"tinybrain.research.verify.v1","engagement_id":owner,"verified":true,"research":self}),
        )
    }

    pub(crate) async fn check(&self, root: &Path, client: &Client, owner: &str) -> Result<()> {
        let digest = match self.request() {
            Some(request) => Box::pin(request.digest(root, client, owner)).await?,
            None => observation_digest(owner, &self.id, &observation(client, &self.id).await?)?,
        };
        ensure!(digest == self.sha256, "research digest mismatch");
        Ok(())
    }

    // Check the saved pin first, even if a later decision supersedes it.
    pub(crate) async fn recall(&self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        self.validate()?;
        Box::pin(self.check(root, client, owner)).await?;
        let mut latest = self.clone();
        latest.revision = match self.target {
            Kind::Finding => Some(super::page(client, owner, &self.id, 0, 1).await?.0),
            Kind::Hypothesis => Some(hypotheses::latest_sequence(client, owner, &self.id).await?),
            Kind::Report | Kind::Observation => None,
        };
        let changed = latest.revision != self.revision;
        if changed {
            ensure!(
                latest.revision > self.revision,
                "research history regressed"
            );
            let request = latest.request().context("missing research decision")?;
            latest.sha256 = Box::pin(request.digest(root, client, owner)).await?;
        }
        Ok(json!({"research":self,"latest":latest,"changed":changed}))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn continuation_binds_kind_id_scope_and_all_filters() -> Result<()> {
        let mut search = Search::default();
        let token = search.token("book", Kind::Hypothesis, "-id")?;
        search.after = Some(token.clone());
        search.limit = Some(1);
        assert!(matches!(
            search.cursor("book")?,
            Some((Kind::Hypothesis, "-id"))
        ));
        assert!(search.cursor("other").is_err());
        for mut changed in [
            json!({"kind":"hypothesis"}),
            json!({"author":"sam"}),
            json!({"role":"software"}),
            json!({"text":"audit"}),
        ] {
            changed["after"] = json!(token);
            let input = serde_json::from_value::<Search>(changed)?;
            input.validate()?;
            assert!(input.cursor("book").is_err());
        }
        for invalid in [
            token.replace("-id", "new"),
            token.replace("hypothesis", "report"),
            "finding:bad".into(),
            "-id".into(),
        ] {
            search.after = Some(invalid);
            assert!(search.cursor("book").is_err());
        }
        Ok(())
    }

    #[test]
    fn reject_invalid_predicates_and_mixed_references() -> Result<()> {
        for value in [
            json!({"limit":0}),
            json!({"limit":21}),
            json!({"text":"   "}),
            json!({"author":"A"}),
            json!({"after":"x".repeat(211)}),
        ] {
            assert!(serde_json::from_value::<Search>(value)?.validate().is_err());
        }
        assert!(serde_json::from_value::<Search>(json!({"engagement_id":"other"})).is_err());
        for (kind, revision) in [
            ("observation", Some(1)),
            ("report", Some(1)),
            ("hypothesis", None),
            ("finding", Some(0)),
        ] {
            let value =
                json!({"target":kind,"revision":revision,"id":"review","sha256":"a".repeat(64)});
            assert!(serde_json::from_value::<Verify>(value)?.validate().is_err());
        }
        let mut bad = json!({"target":"report","id":"r","sha256":"x".repeat(64)});
        assert!(
            serde_json::from_value::<Verify>(bad.clone())?
                .validate()
                .is_err()
        );
        bad["data_dir"] = json!("other");
        assert!(serde_json::from_value::<Verify>(bad).is_err());
        Ok(())
    }

    #[test]
    fn observation_pin_distinguishes_reacquisitions() -> Result<()> {
        let mut original = store::Original {
            bytes: vec![255],
            source: "synthetic".into(),
            sha256: store::sha256_hex(&[255]),
            ingested_unix_ms: 15,
        };
        let digest = observation_digest("first", "one", &original)?;
        assert_ne!(digest, original.sha256);
        assert_ne!(digest, observation_digest("second", "one", &original)?);
        assert_ne!(digest, observation_digest("first", "two", &original)?);
        original.ingested_unix_ms += 1;
        assert_ne!(digest, observation_digest("first", "one", &original)?);
        original.ingested_unix_ms -= 1;
        original.source.push('2');
        assert_ne!(digest, observation_digest("first", "one", &original)?);
        Ok(())
    }
}
