//! Live finding discovery over immutable decisions. The scan cursor describes
//! where to continue. The research digest identifies one exact decision.
use super::{
    Action, Confidence, Event, Outcome, Reference, links, page, subjects, validate_author,
};
use crate::{migration::files::is_digest, store};
use anyhow::{Context, Result, ensure};
use clap::{Args, ValueEnum};
use helix_db::Client;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{collections::BTreeMap, path::Path};

#[derive(Clone, Copy, PartialEq, Eq, ValueEnum, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "kebab-case")]
enum State {
    Open,
    Remediated,
    RetestFailed,
    RetestPassed,
    Closed,
}

impl State {
    fn of(action: &Action) -> Self {
        match action {
            Action::Open { .. } => Self::Open,
            Action::Remediate => Self::Remediated,
            Action::Retest {
                outcome: Outcome::Failed,
            } => Self::RetestFailed,
            Action::Retest {
                outcome: Outcome::Passed,
            } => Self::RetestPassed,
            Action::Close => Self::Closed,
        }
    }
}

#[derive(Default, Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Search {
    /// Exact, case-sensitive asset as recorded at opening.
    #[arg(long, allow_hyphen_values = true)]
    asset: Option<String>,
    /// Confidence recorded at opening.
    #[arg(long, value_enum)]
    confidence: Option<Confidence>,
    /// Current lifecycle state. A passing retest still awaits closure.
    #[arg(long, value_enum)]
    state: Option<State>,
    /// Exact actor ID on the latest decision.
    #[arg(long)]
    author: Option<String>,
    /// Literal substring of title, location or latest note, compared in lowercase.
    #[arg(long, allow_hyphen_values = true)]
    text: Option<String>,
    /// Latest decision recorded at or after this Unix millisecond.
    #[arg(long)]
    since_ms: Option<u64>,
    /// Latest decision recorded strictly before this Unix millisecond.
    #[arg(long)]
    before_ms: Option<u64>,
    /// Continue with the same filters, including after an empty page.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    /// Number of finding IDs to scan (1–20, default 10).
    #[arg(long)]
    #[schemars(range(min = 1, max = 20))]
    limit: Option<u32>,
}

impl Search {
    pub(super) fn validate(&self) -> Result<()> {
        for field in [&self.asset, &self.text].into_iter().flatten() {
            store::validate_source(field)?;
        }
        if let Some(author) = &self.author {
            validate_author(author)?;
        }
        if let (Some(since), Some(before)) = (self.since_ms, self.before_ms) {
            ensure!(since < before, "since-ms must precede before-ms");
        }
        ensure!(
            self.limit.is_none_or(|n| (1..=20).contains(&n)),
            "finding search limit must be 1 to 20"
        );
        ensure!(
            self.after.as_ref().is_none_or(|s| s.len() <= 128 + 1 + 64),
            "invalid finding search cursor"
        );
        Ok(())
    }

    // Bind all predicates and the engagement. Page size may change. No
    // search terms or actor names need to appear in a continuation.
    fn token(&self, owner: &str, id: &str) -> Result<String> {
        let bytes = serde_json::to_vec(&(
            "tinybrain.finding.search.v1",
            owner,
            id,
            &self.asset,
            self.confidence,
            self.state,
            &self.author,
            &self.text,
            self.since_ms,
            self.before_ms,
        ))?;
        Ok(format!("{id}:{}", store::sha256_hex(&bytes)))
    }

    fn cursor(&self, owner: &str) -> Result<Option<String>> {
        let Some(after) = &self.after else {
            return Ok(None);
        };
        let (id, _) = after
            .split_once(':')
            .context("invalid finding search cursor")?;
        store::validate_id(id)?;
        ensure!(
            self.token(owner, id)? == *after,
            "finding search cursor does not match this engagement and selection"
        );
        Ok(Some(id.to_owned()))
    }

    fn matches_latest(&self, latest: &Event) -> bool {
        self.state
            .is_none_or(|state| state == State::of(&latest.entry.action))
            && self
                .author
                .as_ref()
                .is_none_or(|author| *author == latest.entry.author)
            && self.since_ms.is_none_or(|ms| latest.recorded_unix_ms >= ms)
            && self.before_ms.is_none_or(|ms| latest.recorded_unix_ms < ms)
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let window = subjects::Page {
            after: self.cursor(owner)?,
            limit: self.limit.unwrap_or(10),
        };
        let (heads, next) = subjects::finding_heads(client, owner, window).await?;
        let scanned = heads.len();
        let text = self.text.as_deref().map(str::to_lowercase);
        let mut originals = BTreeMap::new();
        let mut findings = Vec::new();
        let selection = Selection::Finding(&self, text.as_deref());
        for head in heads {
            if let Some(hit) = selection
                .hit(
                    root,
                    client,
                    owner,
                    &head.finding_id,
                    Some(head.latest_revision),
                    &mut originals,
                )
                .await?
            {
                findings.push(hit);
            }
        }
        let next_after = next.map(|id| self.token(owner, &id)).transpose()?;
        Ok(
            json!({"format":"tinybrain.finding.search.v1","engagement_id":owner,
            "scanned":scanned,"findings":findings,"next_after":next_after}),
        )
    }
}

// Keep the finding-only filters and response compatible with earlier clients.
// Both searches use the same decision reads and evidence checks.
pub(super) enum Selection<'a> {
    Finding(&'a Search, Option<&'a str>),
    Research(&'a super::research::Filters),
}

impl Selection<'_> {
    pub(super) async fn hit(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        id: &str,
        expected_head: Option<u32>,
        originals: &mut BTreeMap<String, String>,
    ) -> Result<Option<Value>> {
        let (revision, mut rows) = page(client, owner, id, 0, 1).await?;
        ensure!(
            expected_head.is_none_or(|r| r == revision),
            "inconsistent finding header"
        );
        let opening = rows.pop().context("missing opening decision")?;
        let Action::Open {
            asset,
            title,
            confidence,
            location,
        } = &opening.entry.action
        else {
            anyhow::bail!("missing opening decision");
        };

        if let Self::Finding(search, _) = self
            && (search.asset.as_ref().is_some_and(|a| a != asset)
                || search.confidence.is_some_and(|c| c != *confidence))
        {
            return Ok(None);
        }
        let current;
        let latest = if revision == 1 {
            &opening
        } else {
            current = latest_decision(client, owner, id, revision).await?;
            ensure!(
                !matches!(current.entry.action, Action::Open { .. }),
                "unexpected opening decision"
            );
            &current
        };

        let entry = &latest.entry;
        let location_text = location.as_deref().unwrap_or_default();
        let matches = match self {
            Self::Finding(query, text) => {
                query.matches_latest(latest)
                    && text.is_none_or(|needle| {
                        [title.as_str(), location_text, &entry.note]
                            .into_iter()
                            .any(|field| field.to_lowercase().contains(needle))
                    })
            }
            Self::Research(filters) => {
                filters.actor(&entry.author, entry.role)
                    && filters.text(&[id, asset, title, location_text, &entry.note])
            }
        };
        if !matches {
            return Ok(None);
        }

        // Metadata filtering precedes disk reads. A failing hit aborts
        // the entire page, even if earlier hits were already verified.
        opening
            .verify_original(root, client, owner, originals)
            .await?;
        if revision > 1 {
            latest
                .verify_original(root, client, owner, originals)
                .await?;
        }
        Ok(Some(json!({
            "finding_id":id, "asset":asset, "title":title, "location":location,
            "confidence":confidence, "state":State::of(&latest.entry.action),
            "latest_revision":revision, "opening":summary(&opening), "latest":summary(latest),
            "research":research(owner, id, latest)?,
        })))
    }
}

async fn latest_decision(client: &Client, owner: &str, id: &str, revision: u32) -> Result<Event> {
    let after = revision
        .checked_sub(1)
        .context("invalid finding revision")?;
    let (head, mut events) = page(client, owner, id, after, 1).await?;
    ensure!(head == revision, "inconsistent finding header");
    events.pop().context("missing finding decision")
}

fn summary(event: &Event) -> Value {
    let entry = &event.entry;
    json!({"revision":event.revision, "author":entry.author, "role":entry.role,
        "recorded_unix_ms":event.recorded_unix_ms, "evidence_id":entry.evidence_id,
        "evidence_sha256":entry.evidence_sha256})
}

fn research(owner: &str, id: &str, event: &Event) -> Result<Value> {
    Ok(json!({"target":"finding","id":id,"revision":event.revision,
        "sha256":links::finding_digest(owner, id, event)?}))
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Verify {
    finding_id: String,
    /// Exact lifecycle revision, starting at one.
    #[arg(long)]
    #[schemars(range(min = 1))]
    revision: u32,
    /// Independently retained research SHA-256 for this decision.
    #[arg(long)]
    expect_sha256: Option<String>,
}

impl Verify {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.finding_id)?;
        ensure!(self.revision > 0, "finding revisions start at one");
        ensure!(
            self.expect_sha256.as_deref().is_none_or(is_digest),
            "invalid expected research SHA-256"
        );
        Ok(())
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let target = Reference {
            finding_id: self.finding_id,
            revision: self.revision,
        };
        let event = target
            .verify(root, client, owner, &mut BTreeMap::new())
            .await?;
        let pin = research(owner, &target.finding_id, &event)?;
        if let Some(expected) = self.expect_sha256 {
            ensure!(
                pin["sha256"] == expected,
                "finding research digest mismatch"
            );
        }
        Ok(
            json!({"format":"tinybrain.finding.verify.v1","engagement_id":owner,
            "verified":true,"research":pin,"event":event}),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cursor_covers_each_filter_and_permits_resizing() -> Result<()> {
        let mut query = Search::default();
        let cursor = query.token("book", "-last")?;
        query.after = Some(cursor.clone());
        query.limit = Some(1);
        assert_eq!(query.cursor("book")?.as_deref(), Some("-last"));
        assert!(query.cursor("different").is_err());

        for mut changed in [
            json!({"asset":"portal"}),
            json!({"confidence":"high"}),
            json!({"state":"retest-passed"}),
            json!({"author":"sam"}),
            json!({"text":"service"}),
            json!({"since_ms":0}),
            json!({"before_ms":42}),
        ] {
            changed["after"] = json!(cursor);
            let other = serde_json::from_value::<Search>(changed)?;
            other.validate()?;
            assert!(other.cursor("book").is_err());
        }
        query.after = Some(cursor.replace("-last", "other"));
        assert!(query.cursor("book").is_err());
        Ok(())
    }

    #[test]
    fn reject_invalid_windows_and_unscoped_arguments() -> Result<()> {
        for input in [
            json!({"since_ms":3,"before_ms":3}),
            json!({"since_ms":4,"before_ms":3}),
            json!({"author":"MixedCase"}),
            json!({"text":"  "}),
            json!({"asset":"a".repeat(2049)}),
            json!({"limit":21}),
            json!({"after":"x".repeat(194)}),
        ] {
            assert!(serde_json::from_value::<Search>(input)?.validate().is_err());
        }
        assert!(serde_json::from_value::<Search>(json!({"data_dir":"other"})).is_err());
        assert!(
            serde_json::from_value::<Verify>(
                json!({"finding_id":"a","revision":1,"owner":"other"})
            )
            .is_err()
        );
        Ok(())
    }
}
