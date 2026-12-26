//! A live page over retained changes. Check comparison and link integrity
//! before returning any results. The external report stays separate.
use super::{
    super::{Filter, List, valid_key},
    Decision, Outcome, Selector, is_digest, storage, store, validate_author,
};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::path::Path;

mod text;

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct History {
    /// Current item status. Includes open and closed changes by default.
    #[arg(long, value_enum, default_value = "all")]
    status: Option<Filter>,
    #[arg(long, allow_hyphen_values = true)]
    subscription: Option<String>,
    #[arg(long, allow_hyphen_values = true)]
    search: Option<String>,
    #[command(flatten)]
    #[serde(flatten)]
    research: Selector,
    /// Local actor ID on the review.
    #[arg(long, allow_hyphen_values = true)]
    author: Option<String>,
    /// Conclusion on the same review, independent of current status.
    #[arg(long, value_enum)]
    outcome: Option<Outcome>,
    /// Digest retained on a review. Does not open an external file.
    #[arg(long)]
    report_sha256: Option<String>,
    /// Follow next_after with the same filters even on empty pages.
    #[arg(long)]
    after: Option<String>,
    /// Candidate items to scan per page (1–8, default 4).
    #[arg(long)]
    #[schemars(range(min = 1, max = 8))]
    limit: Option<u32>,
    /// Print a human-readable page instead of JSON.
    #[arg(long)]
    #[serde(skip)]
    text: bool,
}

#[derive(Default, Serialize)]
struct Summary {
    items: usize,
    open: usize,
    unreviewed: usize,
    reviews: usize,
    outcomes: Outcomes,
}

#[derive(Default, Serialize)]
struct Outcomes {
    unchanged: usize,
    revise: usize,
    inconclusive: usize,
}

impl Summary {
    fn project(&mut self, number: usize, decision: &Decision) -> Value {
        self.reviews += 1;
        let mut row = json!({
            "review_number": number,
            "reviewed_unix_ms": decision.reviewed_unix_ms,
            "author": decision.author,
            "role": decision.role,
            "status": decision.status,
            "observation": decision.observation,
        });
        if let Some(pin) = &decision.research {
            row["research"] = json!(pin);
        }
        if let Some(pin) = &decision.reassessment {
            match pin.outcome {
                Outcome::Unchanged => self.outcomes.unchanged += 1,
                Outcome::Revise => self.outcomes.revise += 1,
                Outcome::Inconclusive => self.outcomes.inconclusive += 1,
            }
            row["reassessment"] = json!(pin);
        }
        row
    }
}

impl History {
    pub(in crate::datasets) fn validate(&self) -> Result<()> {
        self.research.request()?;
        for id in [&self.subscription, &self.search].into_iter().flatten() {
            store::validate_id(id)?;
        }
        if let Some(author) = &self.author {
            validate_author(author)?;
        }
        ensure!(
            self.report_sha256.as_deref().is_none_or(is_digest),
            "invalid reassessment report SHA-256"
        );
        ensure!(
            self.limit.is_none_or(|n| (1..=8).contains(&n)),
            "history limit must be 1 to 8"
        );
        if let Some(cursor) = &self.after {
            ensure!(
                cursor
                    .split_once(':')
                    .is_some_and(|(key, digest)| valid_key(key) && is_digest(digest)),
                "invalid inbox history continuation"
            );
        }
        Ok(())
    }

    pub(in crate::datasets) async fn apply(
        self,
        root: &Path,
        client: &Client,
        owner: &str,
    ) -> Result<Vec<u8>> {
        let target = self.research.request()?;
        let status = self.status.unwrap_or(Filter::All);
        // Bind the position and filters, but allow a different page size or display.
        let token = |key: &str| -> Result<String> {
            let bytes = serde_json::to_vec(&(
                "inbox-history.v1",
                owner,
                status.as_str(),
                &self.subscription,
                &self.search,
                &target,
                &self.author,
                self.outcome,
                &self.report_sha256,
                key,
            ))?;
            Ok(format!("{key}:{}", store::sha256_hex(&bytes)))
        };
        let after = if let Some(cursor) = &self.after {
            let (key, _) = cursor.split_once(':').context("missing history position")?;
            ensure!(
                *cursor == token(key)?,
                "history cursor does not match this notebook and selection"
            );
            Some(key.to_owned())
        } else {
            None
        };
        let list = List {
            status,
            subscription: self.subscription.clone(),
            search: self.search.clone(),
            research: self.research,
            after,
            limit: self.limit,
        };
        let limit = self.limit.unwrap_or(4) as usize;
        let candidates = storage::list_items(client, owner, &list, false, limit + 1).await?;
        let scanned = limit.min(candidates.len());
        let next = (candidates.len() > limit)
            .then(|| token(&candidates[limit - 1].key()))
            .transpose()?;

        // Restrict a single historical decision. Matching the item alone could
        // pair one reviewer's conclusion with another reviewer's citation.
        let filtered = target.is_some()
            || self.author.is_some()
            || self.outcome.is_some()
            || self.report_sha256.is_some();
        let matches = |d: &Decision| {
            self.author.as_ref().is_none_or(|a| &d.author == a)
                && target
                    .as_ref()
                    .is_none_or(|r| d.research.as_ref().is_some_and(|pin| &pin.record == r))
                && self
                    .outcome
                    .is_none_or(|o| d.reassessment.as_ref().is_some_and(|pin| pin.outcome == o))
                && self.report_sha256.as_ref().is_none_or(|s| {
                    d.reassessment
                        .as_ref()
                        .is_some_and(|pin| &pin.report_sha256 == s)
                })
        };
        let mut summary = Summary::default();
        let mut items = Vec::new();
        for item in candidates.iter().take(scanned) {
            let reviews: Vec<_> = item
                .reviews
                .iter()
                .enumerate()
                .filter(|(_, decision)| matches(decision))
                .map(|(index, decision)| summary.project(index + 1, decision))
                .collect();
            if filtered && reviews.is_empty() {
                continue;
            }
            item.verify_links(root, client).await?;
            item.replay(root, client, None, 1).await?;
            let mut row = item.summary()?;
            row["reviews"] = Value::Array(reviews);
            items.push(row);
            summary.items += 1;
            summary.open += usize::from(!item.closed());
            summary.unreviewed += usize::from(item.reviews.is_empty());
        }
        if self.text {
            return text::render(owner, &summary, &items, scanned, next.as_deref());
        }
        Ok(serde_json::to_vec(&json!({
            "engagement_id":owner, "publisher_authenticated":false, "scanned":scanned,
            "items":items, "summary":summary, "next_after":next,
        }))?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mcp_rejects_text_and_unrelated_input() {
        for input in [
            json!({"text":true}),
            json!({"data_dir":"/other"}),
            json!({"note":"private"}),
        ] {
            assert!(History::deserialize(input).is_err());
        }
    }

    #[test]
    fn projection_omits_notes_and_keeps_original_review_number() -> Result<()> {
        let decision: Decision = serde_json::from_value(json!({
            "reviewed_unix_ms":42, "author":"sam", "role":"human",
            "status":"resolved", "note":"Private", "observation":null,
            "research":{"target":"report","id":"incident","sha256":"a".repeat(64)},
            "reassessment":{"report_sha256":"b".repeat(64),"outcome":"revise"}
        }))?;
        let mut summary = Summary::default();
        let row = summary.project(3, &decision);
        assert_eq!(row["review_number"], 3);
        assert!(row.get("note").is_none());
        assert_eq!(row["research"]["id"], "incident");
        assert_eq!(row["reassessment"]["outcome"], "revise");
        assert_eq!((summary.reviews, summary.outcomes.revise), (1, 1));
        Ok(())
    }
}
