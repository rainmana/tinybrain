//! A citation is a separate, attributed statement about a past decision.
//! It never revises the decision or changes an existing research digest.
use super::{DecisionRef, Role, is_digest, validate_author};
use crate::{
    datasets::provenance::{self, Edition},
    store,
};
use anyhow::{Context, Result, ensure};
use clap::{Args, ValueEnum};
use helix_db::Client;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};

mod impact;
pub(crate) use impact::Impact;
mod storage;
const FORMAT: &str = "tinybrain.research.source.v1";

#[derive(PartialEq, Eq, Serialize, Deserialize, ValueEnum, Clone)]
#[serde(rename_all = "lowercase")]
enum Relation {
    Supports,
    Contradicts,
    Context,
}

#[derive(Args, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Statement {
    #[command(flatten)]
    research: DecisionRef,
    /// Local ID of the imported dataset.
    #[arg(long, allow_hyphen_values = true)]
    snapshot_id: String,
    /// Exact record ID in that snapshot.
    #[arg(long, allow_hyphen_values = true)]
    record_id: String,
    /// Lowercase ID of the person or agent making this citation.
    #[arg(long, allow_hyphen_values = true)]
    author: String,
    /// Self-reported role of the citing author.
    #[arg(long, value_enum)]
    role: Role,
    /// How this source relates to the decision, according to the author.
    #[arg(long, value_enum)]
    relation: Relation,
    /// Private reason for this citation (1–2048 bytes).
    #[arg(long)]
    note: String,
}

impl Statement {
    fn validate(&self) -> Result<()> {
        self.research.validate()?;
        store::validate_id(&self.snapshot_id)?;
        provenance::validate_record(&self.record_id)?;
        validate_author(&self.author)?;
        store::validate_source(&self.note).context("invalid citation note")
    }

    fn pair(&self) -> (&str, &str) {
        (&self.snapshot_id, &self.record_id)
    }

    // Retrying the same statement doesn't depend on the clock or on whether
    // the caller supplied the optional snapshot guard this time.
    fn request_id(&self, owner: &str) -> Result<String> {
        Ok(store::sha256_hex(&serde_json::to_vec(&(
            FORMAT, owner, self,
        ))?))
    }
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Citation {
    format: String,
    engagement_id: String,
    recorded_unix_ms: u64,
    statement: Statement,
    source_digest: String,
}

impl Citation {
    fn id(&self) -> Result<String> {
        Ok(store::sha256_hex(&serde_json::to_vec(self)?))
    }

    fn decode(row: &Value, owner: &str) -> Result<Self> {
        let text = row["record"].as_str().context("missing source citation")?;
        let saved: Self = serde_json::from_str(text)?;
        ensure!(
            saved.format == FORMAT
                && saved.engagement_id == owner
                && is_digest(&saved.source_digest)
                && serde_json::to_string(&saved)? == text
                && row["citation_id"] == saved.id()?
                && row["request_id"] == saved.statement.request_id(owner)?,
            "source citation integrity mismatch"
        );
        saved.statement.validate()?;
        Ok(saved)
    }

    fn render(&self, edition: &Edition, include_note: bool) -> Result<Value> {
        let s = &self.statement;
        ensure!(
            edition.pin(&s.record_id)? == self.source_digest,
            "cited source integrity mismatch"
        );
        let mut data = json!({"format":FORMAT, "engagement_id":self.engagement_id,
            "citation_id":self.id()?, "recorded_unix_ms":self.recorded_unix_ms,
            "research":s.research, "author":s.author, "role":s.role, "relation":s.relation,
            "source":edition.evidence(&s.record_id)?});
        if include_note {
            data["note"] = json!(s.note);
        }
        Ok(data)
    }
}

#[derive(Args)]
pub(crate) struct Cite {
    #[command(flatten)]
    statement: Statement,
    /// Require this exact SHA-256 of the imported snapshot.
    #[arg(long)]
    expect_snapshot_sha256: Option<String>,
}

impl Cite {
    pub(super) fn validate(&self) -> Result<()> {
        self.statement.validate()?;
        ensure!(
            self.expect_snapshot_sha256.as_deref().is_none_or(is_digest),
            "invalid snapshot SHA-256"
        );
        Ok(())
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let s = self.statement;
        s.research
            .check(root, client, owner, &mut BTreeMap::new())
            .await?;
        let editions = provenance::read(root, client, owner, [s.pair()]).await?;
        let edition = &editions[&s.snapshot_id];
        edition.expect(self.expect_snapshot_sha256.as_deref())?;
        let saved = storage::lookup(client, owner, "request_id", &s.request_id(owner)?).await?;
        let created = saved.is_none();
        let citation = if let Some(existing) = saved {
            ensure!(existing.statement == s, "unexpected source citation");
            existing
        } else {
            Citation {
                format: FORMAT.to_owned(),
                engagement_id: owner.to_owned(),
                recorded_unix_ms: SystemTime::now()
                    .duration_since(UNIX_EPOCH)?
                    .as_millis()
                    .try_into()?,
                source_digest: edition.pin(&s.record_id)?,
                statement: s,
            }
        };
        let mut data = citation.render(edition, true)?;
        if created {
            storage::insert(client, &citation).await?;
        }
        data["created"] = json!(created);
        Ok(data)
    }
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Check {
    /// SHA-256 ID returned by cite-source or sources.
    citation_id: String,
    /// Local snapshot to compare from the same source.
    #[arg(long, allow_hyphen_values = true)]
    against: Option<String>,
    #[arg(long, requires = "against")]
    expect_against_sha256: Option<String>,
}

impl Check {
    pub(super) fn validate(&self) -> Result<()> {
        ensure!(is_digest(&self.citation_id), "invalid citation ID");
        if let Some(id) = &self.against {
            store::validate_id(id)?;
        }
        if let Some(digest) = &self.expect_against_sha256 {
            ensure!(
                self.against.is_some() && is_digest(digest),
                "expected comparison snapshot and SHA-256"
            );
        }
        Ok(())
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let citation = storage::lookup(client, owner, "citation_id", &self.citation_id)
            .await?
            .context("source citation not found")?;
        ensure!(citation.id()? == self.citation_id, "citation ID mismatch");
        let s = &citation.statement;
        s.research
            .check(root, client, owner, &mut BTreeMap::new())
            .await?;
        let candidate = self.against.as_deref().map(|id| (id, s.record_id.as_str()));
        let editions = provenance::read(
            root,
            client,
            owner,
            std::iter::once(s.pair()).chain(candidate),
        )
        .await?;
        let edition = &editions[&s.snapshot_id];
        let mut data = citation.render(edition, true)?;
        if let Some(id) = self.against {
            let other = &editions[&id];
            other.expect(self.expect_against_sha256.as_deref())?;
            data["comparison"] = edition.compare(other, &s.record_id)?;
        }
        Ok(data)
    }
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    #[command(flatten)]
    #[serde(flatten)]
    research: DecisionRef,
    /// Continue this decision's live listing in citation ID order.
    #[arg(long)]
    after: Option<String>,
    /// Citations to verify per page (default 4).
    #[arg(long)]
    #[schemars(range(min = 1, max = 8))]
    limit: Option<u32>,
}

impl List {
    pub(super) fn validate(&self) -> Result<()> {
        self.research.validate()?;
        ensure!(
            self.limit.is_none_or(|n| (1..=8).contains(&n)),
            "limit must be 1 to 8"
        );
        Ok(())
    }

    fn token(&self, owner: &str, id: &str) -> Result<String> {
        let digest = store::sha256_hex(&serde_json::to_vec(&(FORMAT, owner, &self.research, id))?);
        Ok(format!("{id}.{digest}"))
    }

    fn cursor(&self, owner: &str) -> Result<Option<String>> {
        let Some(cursor) = &self.after else {
            return Ok(None);
        };
        let (id, _) = cursor.split_once('.').context("invalid source cursor")?;
        ensure!(
            is_digest(id) && self.token(owner, id)? == *cursor,
            "cursor does not match this decision"
        );
        Ok(Some(id.to_owned()))
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let after = self.cursor(owner)?;
        self.research
            .check(root, client, owner, &mut BTreeMap::new())
            .await?;
        let (page, next) = storage::page(
            client,
            owner,
            &self.research,
            after,
            self.limit.unwrap_or(4),
        )
        .await?;
        let editions =
            provenance::read(root, client, owner, page.iter().map(|c| c.statement.pair())).await?;
        let sources = page
            .iter()
            .map(|c| c.render(&editions[&c.statement.snapshot_id], false))
            .collect::<Result<Vec<_>>>()?;
        let next_after = next.map(|id| self.token(owner, &id)).transpose()?;
        Ok(
            json!({"format":"tinybrain.research.sources.v1","engagement_id":owner,
            "research":self.research, "sources":sources, "next_after":next_after}),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pin() -> Value {
        json!({"target":"finding","id":"event","revision":2,"sha256":"a".repeat(64)})
    }

    #[test]
    fn citation_identity_binds_owner_decision_actor_and_source() -> Result<()> {
        let saved: Citation = serde_json::from_value(json!({
            "format":FORMAT, "engagement_id":"notebook", "recorded_unix_ms":42,
            "statement":{"research":pin(), "snapshot_id":"register", "record_id":"build:17",
                "author":"sam","role":"human","relation":"supports","note":"Check build label"},
            "source_digest":"b".repeat(64)
        }))?;
        let mut row = json!({"record":serde_json::to_string(&saved)?, "citation_id":saved.id()?,
            "request_id":saved.statement.request_id("notebook")?});
        Citation::decode(&row, "notebook")?;
        assert!(Citation::decode(&row, "another").is_err());
        for field in ["citation_id", "request_id"] {
            let mut changed = row.clone();
            changed[field] = json!("0".repeat(64));
            assert!(Citation::decode(&changed, "notebook").is_err());
        }
        for (field, value) in [
            ("relation", "contradicts"),
            ("author", "alex"),
            ("role", "model"),
            ("record_id", "build:18"),
            ("snapshot_id", "other"),
            ("note", "Different reason"),
        ] {
            let mut changed = serde_json::to_value(&saved)?;
            changed["statement"][field] = json!(value);
            row["record"] = json!(serde_json::to_string(&changed)?);
            assert!(Citation::decode(&row, "notebook").is_err());
            let parsed = Citation::deserialize(changed)?;
            assert_ne!(
                parsed.statement.request_id("notebook")?,
                saved.statement.request_id("notebook")?
            );
        }
        Ok(())
    }

    #[test]
    fn require_a_complete_pin_and_scope_the_cursor() -> Result<()> {
        let mut input = List::deserialize(pin())?;
        input.validate()?;
        input.after = Some(input.token("book", &"c".repeat(64))?);
        assert!(input.cursor("book")?.is_some());
        assert!(input.cursor("other").is_err());
        input.research.revision += 1;
        assert!(input.cursor("book").is_err());
        for field in ["target", "id", "revision", "sha256"] {
            let mut partial = pin();
            partial.as_object_mut().unwrap().remove(field);
            assert!(List::deserialize(partial).is_err());
        }
        for (field, value) in [
            ("target", json!("report")),
            ("revision", json!(0)),
            ("sha256", json!("bad")),
            ("limit", json!(0)),
            ("limit", json!(9)),
            ("data_dir", json!("/other")),
        ] {
            let mut args = pin();
            args[field] = value;
            assert!(serde_json::from_value::<List>(args).map_or(true, |p| p.validate().is_err()));
        }
        let guard = json!({"citation_id":"c".repeat(64),"expect_against_sha256":"a".repeat(64)});
        assert!(Check::deserialize(guard)?.validate().is_err());
        Ok(())
    }
}
