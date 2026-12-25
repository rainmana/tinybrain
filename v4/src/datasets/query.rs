//! Keyset pagination over immutable editions. Checksums bind continuations
//! to their exact query. Engagement authorization is enforced by the reader.
use super::{Edition, catalog::valid_id, summary};
use crate::{artifacts, kev, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{borrow::Cow, cmp::Reverse, collections::BTreeSet};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct List {
    /// Last snapshot ID, saved search or subscription name from the previous page.
    #[arg(long, allow_hyphen_values = true)]
    pub(super) after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    pub(super) limit: Option<u32>,
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Search {
    pub(super) snapshot_id: String,
    /// Match this exact record ID.
    #[arg(long, allow_hyphen_values = true)]
    id: Option<String>,
    /// Exact publisher external ID on the latest version of a STIX object.
    #[arg(long, allow_hyphen_values = true)]
    external_id: Option<String>,
    /// Match the source endpoint of a STIX relationship.
    #[arg(long)]
    source_ref: Option<String>,
    /// Match STIX links with a missing target or source in this bundle.
    #[arg(long)]
    #[serde(default)]
    unresolved_only: bool,
    /// Match an active or withdrawn NIST CSF definition.
    #[arg(long)]
    csf_status: Option<String>,
    /// Match an RSS item category exactly, including case.
    #[arg(long, allow_hyphen_values = true)]
    category: Option<String>,
    /// Include RSS items published at or after this RFC 3339 timestamp.
    #[arg(long)]
    published_since: Option<String>,
    /// Include RSS items published strictly before this RFC 3339 timestamp.
    #[arg(long)]
    published_before: Option<String>,
    /// Match a literal substring in record text, ignoring ASCII case.
    #[arg(long, allow_hyphen_values = true)]
    text: Option<String>,
    #[arg(long, allow_hyphen_values = true)]
    kind: Option<String>,
    /// Match this exact relation on an explicit link.
    #[arg(long, allow_hyphen_values = true)]
    relation: Option<String>,
    /// Match the target of the same link as the optional relation filter.
    #[arg(long, allow_hyphen_values = true)]
    target: Option<String>,
    /// Repeat the same filters with next_after from the preceding page.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Diff {
    pub(super) before_id: String,
    pub(super) after_id: String,
    /// Continue this comparison using next_after from the preceding page.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

pub(super) fn validate_page(after: Option<&str>, limit: Option<u32>) -> Result<()> {
    ensure!(
        limit.is_none_or(|n| (1..=100).contains(&n)),
        "limit must be 1 to 100"
    );
    ensure!(after.is_none_or(|s| s.len() <= 193), "invalid continuation");
    Ok(())
}

impl List {
    pub(super) fn validate(&self) -> Result<()> {
        if let Some(id) = &self.after {
            store::validate_id(id)?;
        }
        validate_page(None, self.limit)
    }

    pub(super) async fn apply(self, client: &Client, owner: &str) -> Result<Value> {
        let limit = self.limit.unwrap_or(20) as usize;
        let rows =
            artifacts::datasets(client, owner, self.after.as_deref(), limit + 1, None).await?;
        let snapshots = rows
            .iter()
            .take(limit)
            .map(summary)
            .collect::<Result<Vec<_>>>()?;
        let next = (rows.len() > limit).then(|| &snapshots[limit - 1]["snapshot_id"]);
        Ok(json!({"engagement_id":owner,"snapshots":snapshots,"next_after":next}))
    }
}

pub(super) fn page<'a>(
    mut items: impl Iterator<Item = &'a str>,
    mut get: impl FnMut(&str) -> Result<Option<Value>>,
    scope: Value,
    after: Option<&str>,
    limit: Option<u32>,
) -> Result<(Vec<Value>, Option<String>)> {
    let token = |id: &str| -> Result<String> {
        let data = serde_json::to_vec(&(&scope, id))?;
        Ok(format!("{id}.{}", store::sha256_hex(&data)))
    };
    if let Some(cursor) = after {
        let (id, _) = cursor.rsplit_once('.').context("invalid dataset cursor")?;
        ensure!(
            valid_id(id) && token(id)? == cursor,
            "dataset cursor does not match this query"
        );
        // Resume in the query's order. RSS publication order differs from ID order.
        ensure!(items.any(|item| item == id), "unknown dataset cursor");
    }
    let limit = limit.unwrap_or(20) as usize;
    let mut result = Vec::new();
    let mut last = None;
    for id in items {
        if let Some(row) = get(id)? {
            if result.len() == limit {
                return Ok((result, Some(token(last.context("empty dataset page")?)?)));
            }
            result.push(row);
            last = Some(id);
        }
    }
    Ok((result, None))
}

pub(super) fn publication_time(value: &str) -> Result<OffsetDateTime> {
    // The time parser allows arbitrary date/time separators and truncates
    // extra fractional digits. Neither is safe for exact query boundaries.
    ensure!(
        value.len() <= 35
            && matches!(value.as_bytes().get(10), Some(b'T' | b't'))
            && value.split_once('.').is_none_or(|(_, fraction)| fraction
                .bytes()
                .take_while(u8::is_ascii_digit)
                .count()
                <= 9),
        "invalid RFC 3339 timestamp"
    );
    OffsetDateTime::parse(value, &Rfc3339).context("expected RFC 3339 timestamp")
}

impl Search {
    fn publication_bounds(&self) -> Result<(Option<OffsetDateTime>, Option<OffsetDateTime>)> {
        let since = self
            .published_since
            .as_deref()
            .map(publication_time)
            .transpose()?;
        let before = self
            .published_before
            .as_deref()
            .map(publication_time)
            .transpose()?;
        ensure!(
            since.zip(before).is_none_or(|(a, b)| a < b),
            "invalid RSS publication range"
        );
        Ok((since, before))
    }

    fn rss_ids<'a>(&self, edition: &'a Edition) -> Result<impl Iterator<Item = &'a String>> {
        let (since, before) = self.publication_bounds()?;
        let mut rows = Vec::new();
        for (id, row) in &edition.records {
            if self.category.as_ref().is_some_and(|c| {
                !row["categories"]
                    .as_array()
                    .is_some_and(|categories| categories.iter().any(|v| v == c))
            }) {
                continue;
            }
            let date = row["published_utc"]
                .as_str()
                .map(publication_time)
                .transpose()?;
            if let Some(at) = date {
                if since.is_some_and(|s| at < s) || before.is_some_and(|b| at >= b) {
                    continue;
                }
            } else if since.is_some() || before.is_some() {
                continue;
            }
            rows.push((Reverse(date), id));
        }
        rows.sort_unstable();
        Ok(rows.into_iter().map(|(_, id)| id))
    }

    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.snapshot_id)?;
        self.publication_bounds()?;
        ensure!(
            matches!(
                self.csf_status.as_deref(),
                None | Some("active" | "withdrawn")
            ),
            "expected active or withdrawn CSF status"
        );
        ensure!(
            self.category
                .as_ref()
                .is_none_or(|s| !s.trim().is_empty() && s.len() <= 256),
            "expected 1 to 256 bytes of RSS category"
        );
        ensure!(
            self.id.is_none() || self.text.is_none(),
            "choose either id or text"
        );
        ensure!(
            self.text
                .as_ref()
                .is_none_or(|s| !s.is_empty() && s.len() <= 256),
            "expected 1 to 256 bytes of text"
        );
        ensure!(
            self.external_id
                .as_ref()
                .is_none_or(|id| !id.trim().is_empty() && id.len() <= 256),
            "invalid external ID"
        );
        if let Some(id) = &self.source_ref {
            super::stix::identifier(id)?;
        }
        for id in [&self.id, &self.target].into_iter().flatten() {
            ensure!(valid_id(id), "invalid reference ID");
        }
        for key in [&self.kind, &self.relation].into_iter().flatten() {
            store::validate_id(key)?;
        }
        validate_page(self.after.as_deref(), self.limit)
    }

    pub(super) fn apply(&self, edition: Edition) -> Result<Value> {
        ensure!(
            edition.snapshot["parser"] != kev::PARSER,
            "use kev search for KEV snapshots"
        );
        let get = |id: &str| Ok(Cow::Borrowed(&edition.records[id]));
        if edition.snapshot["parser"] == super::rss::PARSER {
            self.filtered(&edition.snapshot, self.rss_ids(&edition)?, get)
        } else {
            self.filtered(&edition.snapshot, edition.records.keys(), get)
        }
    }

    pub(super) fn feed(&self, mut data: super::feed::Published) -> Result<Value> {
        let mut result = self.filtered(&data.snapshot, data.entries.keys(), |id| {
            data.reader.read(id, &data.entries[id]).map(Cow::Owned)
        })?;
        let mut citations = Vec::new();
        for row in result["records"].as_array().context("missing records")? {
            let id = row["id"].as_str().context("missing record ID")?;
            let (offset, bytes, sha256) = &data.entries[id];
            citations.push(json!({"id":id,"offset":offset,"bytes":bytes,"sha256":sha256}));
        }
        result["citations"] = Value::Array(citations);
        Ok(result)
    }

    fn matches_links(&self, row: &Value) -> bool {
        if self.relation.is_none()
            && self.target.is_none()
            && self.source_ref.is_none()
            && !self.unresolved_only
        {
            return true;
        }
        // All selectors must hold for one claim. A missing marking on a
        // relationship is distinct from a missing relationship endpoint.
        row["links"].as_array().is_some_and(|links| {
            links.iter().any(|link| {
                self.relation
                    .as_ref()
                    .is_none_or(|r| link["relation"] == *r)
                    && self
                        .source_ref
                        .as_ref()
                        .is_none_or(|s| link["source"] == *s)
                    && self.target.as_ref().is_none_or(|t| link["target"] == *t)
                    && (!self.unresolved_only
                        || link["source_present"] == false
                        || link["target_present"] == false)
            })
        })
    }

    fn filtered<'a>(
        &self,
        snapshot: &Value,
        ids: impl Iterator<Item = &'a String>,
        get: impl FnMut(&str) -> Result<Cow<'a, Value>>,
    ) -> Result<Value> {
        let mut scope = json!([
            "search",
            snapshot,
            self.id,
            self.text,
            self.kind,
            self.relation,
            self.target
        ]);
        // Leave previously issued cursors unchanged when the extra filters are absent.
        if self.external_id.is_some() || self.source_ref.is_some() || self.unresolved_only {
            ensure!(
                snapshot["parser"] == super::stix::PARSER,
                "external ID, source reference and unresolved filters require STIX"
            );
            scope = json!([
                scope,
                self.external_id,
                self.source_ref,
                self.unresolved_only
            ]);
        }
        let csf = snapshot["parser"] == super::csf::PARSER;
        if let Some(status) = &self.csf_status {
            ensure!(csf, "CSF status requires a CSF snapshot");
            scope = json!([scope, status]);
        }
        if self.category.is_some()
            || self.published_since.is_some()
            || self.published_before.is_some()
        {
            ensure!(
                snapshot["parser"] == super::rss::PARSER,
                "category and publication filters require RSS"
            );
            scope = json!([
                scope,
                self.category,
                self.published_since,
                self.published_before
            ]);
        }
        let text = self.text.as_deref().map(str::to_ascii_lowercase);
        let mut get = get;
        let matches = |id: &str| {
            if self.id.as_ref().is_some_and(|key| key != id) {
                return Ok(None);
            }
            let row = get(id)?;
            let matched = self.csf_status.as_ref().is_none_or(|v| row["status"] == *v)
                && self.kind.as_ref().is_none_or(|kind| row["kind"] == *kind)
                && self.external_id.as_ref().is_none_or(|key| {
                    row["external_references"]
                        .as_array()
                        .is_some_and(|refs| refs.iter().any(|r| r["external_id"] == *key))
                })
                && text.as_ref().is_none_or(|q| {
                    let contains = |value: &Value| {
                        value
                            .as_str()
                            .is_some_and(|s| s.to_ascii_lowercase().contains(q))
                    };
                    contains(&row["text"])
                        || (csf
                            && (contains(&row["title"]) || contains(&row["withdrawal"]["text"])))
                })
                && self.matches_links(&row);
            Ok(matched.then(|| row.into_owned()))
        };
        let (records, next) = page(
            ids.map(String::as_str),
            matches,
            scope,
            self.after.as_deref(),
            self.limit,
        )?;
        Ok(json!({"snapshot":snapshot,"records":records,"next_after":next}))
    }
}

impl Diff {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.before_id)?;
        store::validate_id(&self.after_id)?;
        validate_page(self.after.as_deref(), self.limit)
    }

    pub(super) fn apply(&self, before: Edition, after: Edition) -> Result<Value> {
        ensure!(
            ["parser", "namespace", "kind"]
                .iter()
                .all(|key| before.snapshot[key] == after.snapshot[key]),
            "incompatible dataset editions"
        );
        // Compare cited bytes across every version. An offset change or a
        // newly resolved reference alone does not modify the source object.
        fn digests(row: &Value) -> impl Iterator<Item = &Value> {
            std::iter::once(row)
                .chain(row["previous_versions"].as_array().into_iter().flatten())
                .map(|v| &v["citation"]["sha256"])
        }
        let mappings = before.snapshot["parser"] == super::mapping::PARSER;
        let repinned = mappings && before.snapshot["mapping"] != after.snapshot["mapping"];
        let changed_record = |a: &Value, b: &Value| match before.snapshot["parser"].as_str() {
            Some(super::csf::PARSER) => super::csf::changed(a, b),
            Some(super::mapping::PARSER) => repinned || digests(a).ne(digests(b)),
            Some(
                super::top10::PARSER
                | super::cwe::PARSER
                | super::stix::PARSER
                | super::rss::PARSER,
            ) => digests(a).ne(digests(b)),
            _ => a != b,
        };
        let ids: BTreeSet<_> = before.records.keys().chain(after.records.keys()).collect();
        let (mut added, mut removed, mut changed, mut unchanged) = (0, 0, 0, 0);
        let mut changes = std::collections::BTreeMap::new();
        for id in ids {
            let change = match (before.records.get(id), after.records.get(id)) {
                (None, Some(_)) => {
                    added += 1;
                    "added"
                }
                (Some(_), None) => {
                    removed += 1;
                    "removed"
                }
                (Some(a), Some(b)) if changed_record(a, b) => {
                    changed += 1;
                    "changed"
                }
                (Some(_), Some(_)) => {
                    unchanged += 1;
                    continue;
                }
                (None, None) => unreachable!(),
            };
            changes.insert(id.as_str(), change);
        }
        let scope = json!(["diff", before.snapshot, after.snapshot]);
        let (records, next) = page(
            changes.keys().copied(),
            |id| Ok(Some(json!({"id":id,"change":changes[id]}))),
            scope,
            self.after.as_deref(),
            self.limit,
        )?;
        let mut result = json!({"before":before.snapshot,"after":after.snapshot,
            "counts":{"added":added,"removed":removed,"changed":changed,"unchanged":unchanged},
            "changes":records,"next_after":next});
        if mappings {
            result["mapping_pins_changed"] = json!(repinned);
        }
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rss() -> Edition {
        let mut records = std::collections::BTreeMap::new();
        for (id, date) in [
            ("d", Some("2026-01-01T00:00:00Z")),
            ("c", Some("2026-01-01T00:00:00Z")),
            ("a", None),
            ("b", Some("2025-12-31T23:59:59Z")),
        ] {
            records.insert(id.into(), json!({"id": id, "published_utc": date}));
        }
        Edition {
            snapshot: json!({"parser": super::super::rss::PARSER}),
            records,
        }
    }

    #[test]
    fn rss_continuations_follow_publication_order_including_ties_and_undated_items() -> Result<()> {
        let mut query: Search = serde_json::from_value(json!({"snapshot_id": "rss", "limit": 1}))?;
        for expected in ["c", "d", "b", "a"] {
            let result = query.apply(rss())?;
            assert_eq!(result["records"][0]["id"], expected);
            query.after = result["next_after"].as_str().map(String::from);
            assert_eq!(query.after.is_none(), expected == "a");
        }
        Ok(())
    }

    #[test]
    fn publication_filters_are_scoped_to_rss_and_exact_instants() -> Result<()> {
        for invalid in [
            "2026-01-01",
            "2026-01-01T00:00:00",
            "2026-01-01T00:00:00.0000000001Z",
            "2026-01-01X00:00:00Z",
            "2026-01-01.00:00:00.0000000001Z",
        ] {
            assert!(publication_time(invalid).is_err());
        }
        let query: Search = serde_json::from_value(json!({
            "snapshot_id": "rss", "published_since": "2025-12-31T19:00:00-05:00"
        }))?;
        query.validate()?;
        assert_eq!(query.apply(rss())?["records"].as_array().unwrap().len(), 2);
        let mut catalog = rss();
        catalog.snapshot["parser"] = json!(super::super::JSON);
        assert!(query.apply(catalog).is_err());
        Ok(())
    }
}
