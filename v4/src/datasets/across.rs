//! Search a caller-selected sequence of immutable editions in one engagement.
//! Never coalesce equal identifiers or turn a substring into a relationship.
use super::{changes, csf, mapping, query, selection, stix};
use crate::{kev, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
};

pub(super) const MAX_COMPARISON_MATCHES: usize = 500_000;

#[derive(Clone, clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct SearchAcross {
    /// Repeat for each edition, in search order. Select 1–8 distinct snapshots.
    #[arg(long = "snapshot-id", required = true, allow_hyphen_values = true)]
    #[schemars(length(min = 1, max = 8))]
    pub(super) snapshot_ids: Vec<String>,
    /// Exact record ID, STIX external ID or explicit link endpoint.
    #[arg(long, allow_hyphen_values = true)]
    id: Option<String>,
    /// Literal substring of the searchable text, ignoring ASCII case.
    #[arg(long, allow_hyphen_values = true)]
    text: Option<String>,
    /// Refuse a replay if the engagement, source receipts, order or filter changed.
    #[arg(long)]
    pub(super) expect_search_id: Option<String>,
    /// Repeat the original selection and filters with next_after.
    #[arg(long, allow_hyphen_values = true)]
    pub(super) after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    pub(super) limit: Option<u32>,
}

impl SearchAcross {
    pub(super) fn validate(&self) -> Result<()> {
        selection::validate(&self.snapshot_ids)?;
        let term = self
            .id
            .as_ref()
            .xor(self.text.as_ref())
            .context("choose exactly one of id or text")?;
        ensure!(
            !term.trim().is_empty() && term.len() <= 256,
            "expected 1 to 256 bytes of nonblank search input"
        );
        ensure!(
            self.expect_search_id
                .as_deref()
                .is_none_or(super::is_digest),
            "expected a lowercase search SHA-256"
        );
        query::validate_page(self.after.as_deref(), self.limit)
    }

    async fn prepare(self, client: &Client, owner: &str) -> Result<Prepared> {
        let receipts = selection::receipts(client, owner, &self.snapshot_ids).await?;
        let scope = store::sha256_hex(&serde_json::to_vec(&(
            "search-across.v1",
            owner,
            &receipts,
            &self.id,
            &self.text,
        ))?);
        ensure!(
            self.expect_search_id.as_ref().is_none_or(|s| s == &scope),
            "search ID does not match this query"
        );
        let mut pin = json!({"snapshot_ids":self.snapshot_ids, "expect_search_id":scope});
        if let Some(key) = &self.id {
            pin["id"] = json!(key);
        } else {
            pin["text"] = json!(self.text);
        }
        Ok(Prepared {
            receipts,
            scope,
            pin,
            id: self.id,
            text: self.text.map(|s| s.to_ascii_lowercase()),
        })
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let limit = self.limit.unwrap_or(20) as usize;
        let after = self.after.clone();
        let query = self.prepare(client, owner).await?;
        let start = selection::offset(&query.scope, after.as_deref())?;
        let mut hits = Vec::new();
        let mut result = query
            .scan(root, client, |_, n, row, hit| {
                if n >= start && hits.len() < limit {
                    hits.push(query.render(&row, hit)?);
                }
                Ok(())
            })
            .await?;
        let total = result["total_matches"]
            .as_u64()
            .context("missing match count")? as usize;
        ensure!(
            start == 0 || start < total,
            "search cursor beyond last match"
        );
        let end = start + hits.len();
        let next = (end < total).then(|| selection::token(&query.scope, end));
        result["engagement_id"] = json!(owner);
        result["records"] = Value::Array(hits);
        result["next_after"] = json!(next);
        Ok(result)
    }
}

struct Prepared {
    receipts: Vec<Value>,
    scope: String,
    pin: Value,
    id: Option<String>,
    text: Option<String>,
}

struct Hit<'a> {
    field: &'static str,
    // Separate evidence for claims stored outside the main record, e.g.
    // a CSF withdrawal or relationship, or a particular Top 10 bullet.
    detail: Option<&'a Value>,
    preview: Option<String>,
}

impl<'a> Hit<'a> {
    fn field(field: &'static str) -> Self {
        Self {
            field,
            detail: None,
            preview: None,
        }
    }

    fn identifier(parser: &str, id: &str, row: &'a Value, key: &str) -> Option<Self> {
        if id == key {
            return Some(Self::field("id"));
        }
        // KEV permits arbitrary extension fields. Only cwes is a reference.
        if parser == kev::PARSER {
            return row["cwes"]
                .as_array()?
                .iter()
                .any(|v| v == key)
                .then(|| Self::field("target"));
        }
        if parser == stix::PARSER
            && row["external_references"]
                .as_array()
                .is_some_and(|refs| refs.iter().any(|r| r["external_id"] == key))
        {
            return Some(Self::field("external_id"));
        }
        if parser == mapping::PARSER && row["source"] == key {
            return Some(Self::field("source"));
        }
        let links = row["links"].as_array()?;
        if let Some(link) = links.iter().find(|link| link["source"] == key) {
            return Some(Self {
                detail: Some(link),
                ..Self::field("source")
            });
        }
        let link = links.iter().find(|link| link["target"] == key)?;
        Some(Self {
            detail: Some(link),
            ..Self::field("target")
        })
    }

    fn literal(parser: &str, row: &'a Value, term: &str) -> Option<Self> {
        let find = |value: &Value, field| {
            let s = value.as_str()?;
            let pos = s.to_ascii_lowercase().find(term)?;
            // ASCII folding preserves UTF-8 byte boundaries. Retain the whole
            // match and bounded surrounding text even for long descriptions.
            let start = s.ceil_char_boundary(pos.saturating_sub(64));
            let end = s.floor_char_boundary((pos + term.len() + 96).min(s.len()));
            Some(Self {
                preview: Some(s[start..end].to_owned()),
                ..Self::field(field)
            })
        };
        if parser == kev::PARSER {
            return kev::catalog::TEXT
                .iter()
                .find_map(|&field| find(&row[field], field));
        }
        find(&row["text"], "text").or_else(|| {
            if parser != csf::PARSER {
                return None;
            }
            find(&row["title"], "title").or_else(|| {
                let mut hit = find(&row["withdrawal"]["text"], "withdrawal.text")?;
                hit.detail = Some(&row["withdrawal"]);
                Some(hit)
            })
        })
    }
}

type Key = (usize, String);
type Index = BTreeMap<Key, [u8; 32]>;

impl Prepared {
    fn hit<'a>(&self, record: &selection::Row<'a>) -> Result<Option<Hit<'a>>> {
        let parser = record.parser()?;
        Ok(match self.id.as_deref() {
            Some(key) => Hit::identifier(parser, record.id, record.data, key),
            None => Hit::literal(
                parser,
                record.data,
                self.text.as_deref().context("missing text")?,
            ),
        })
    }

    // A missing or corrupt source must never look like an edition with zero
    // matches. Verify every edition even after filling the requested page.
    async fn scan(
        &self,
        root: &Path,
        client: &Client,
        mut visit: impl FnMut(usize, usize, selection::Row<'_>, Hit<'_>) -> Result<()>,
    ) -> Result<Value> {
        let mut snapshots = Vec::new();
        let mut total = 0usize;
        for (slot, receipt) in self.receipts.iter().enumerate() {
            let before = total;
            let snapshot = selection::scan(root, client, receipt, None, |row| {
                if let Some(hit) = self.hit(&row)? {
                    visit(slot, total, row, hit)?;
                    total += 1;
                }
                Ok(())
            })
            .await?;
            snapshots.push(json!({"snapshot":snapshot,"matches":total-before}));
        }
        Ok(json!({"pin":self.pin,"snapshots":snapshots,"total_matches":total}))
    }

    fn render(&self, record: &selection::Row<'_>, hit: Hit<'_>) -> Result<Value> {
        let parser = record.parser()?;
        let row = record.data;
        let mut result = record.evidence()?;
        result["matched_by"] = json!(hit.field);
        if let Some(preview) = hit.preview {
            result["preview"] = Value::String(preview);
        } else {
            let label = if parser == kev::PARSER {
                &row["vulnerabilityName"]
            } else {
                &row["text"]
            };
            if let Some(text) = label.as_str().filter(|s| !s.is_empty()) {
                result["preview"] = json!(&text[..text.floor_char_boundary(text.len().min(192))]);
            }
        }
        if let Some(detail) = hit.detail {
            if let Some(c) = detail.get("citation") {
                result["match_citation"] = c.clone();
            }
            for key in [
                "relation",
                "source",
                "target",
                "source_present",
                "target_present",
                "element_citation",
                "view_id",
                "ordinal",
                "chain_id",
            ] {
                if let Some(value) = detail.get(key) {
                    result[key] = value.clone();
                }
            }
        }
        if parser == kev::PARSER && hit.field == "target" {
            result["relation"] = json!("references_cwe");
            result["target"] = json!(self.id);
        }
        Ok(result)
    }

    async fn index(&self, root: &Path, client: &Client) -> Result<(Value, Index)> {
        let mut index = Index::new();
        let summary = self
            .scan(root, client, |slot, n, row, _| {
                ensure!(
                    n < MAX_COMPARISON_MATCHES,
                    "comparison exceeds {MAX_COMPARISON_MATCHES} matches"
                );
                index.insert((slot, row.id.to_owned()), row.fingerprint()?);
                Ok(())
            })
            .await?;
        Ok((summary, index))
    }

    async fn evidence(
        &self,
        root: &Path,
        client: &Client,
        index: &Index,
        keys: &[(Key, &str)],
    ) -> Result<BTreeMap<Key, Value>> {
        let mut evidence = BTreeMap::new();
        for (slot, receipt) in self.receipts.iter().enumerate() {
            let wanted: BTreeSet<_> = keys
                .iter()
                .filter(|(key, _)| key.0 == slot && index.contains_key(key))
                .map(|(key, _)| key.1.as_str())
                .collect();
            if wanted.is_empty() {
                continue;
            }
            selection::scan(root, client, receipt, Some(&wanted), |row| {
                let hit = self.hit(&row)?.context("missing comparison match")?;
                let key = (slot, row.id.to_owned());
                let mut evidence_row = self.render(&row, hit)?;
                row.comparison_details(&mut evidence_row)?;
                evidence_row["slot"] = json!(slot);
                evidence.insert(key, evidence_row);
                Ok(())
            })
            .await?;
        }
        Ok(evidence)
    }
}

pub(super) async fn diff(
    root: &Path,
    client: &Client,
    owner: &str,
    before: SearchAcross,
    after: SearchAcross,
    window: changes::Page<'_, '_>,
) -> Result<Value> {
    let left = before.prepare(client, owner).await?;
    let right = after.prepare(client, owner).await?;
    let (before, old) = left.index(root, client).await?;
    let (after, new) = right.index(root, client).await?;
    let (counts, keys) = changes::page(&old, &new, window, |keys, key, change, ordinal| {
        if !keys.across_queries {
            return keys.record(&("record", key), "record", &key.1, change, ordinal);
        }
        // Only the sides containing an actual search hit can be cited.
        for (side, query, index) in [
            (changes::Side::Before, &left, &old),
            (changes::Side::After, &right, &new),
        ] {
            if index.contains_key(key) {
                let snapshot = query.pin["snapshot_ids"][key.0]
                    .as_str()
                    .context("missing search snapshot")?;
                keys.shared(
                    snapshot,
                    &key.1,
                    change,
                    ordinal,
                    changes::Witness {
                        side,
                        role: changes::Role::Record,
                        direct: true,
                    },
                )?;
            }
        }
        Ok(())
    })?;
    let mut a = left.evidence(root, client, &old, &keys).await?;
    let mut b = right.evidence(root, client, &new, &keys).await?;
    let mut changes = Vec::new();
    for (key, change) in keys {
        let before = a.remove(&key);
        let after = b.remove(&key);
        ensure!(
            before.is_some() == old.contains_key(&key) && after.is_some() == new.contains_key(&key),
            "missing comparison evidence"
        );
        changes.push(json!({"change":change,"before":before,"after":after}));
    }
    Ok(json!({"before":before,"after":after,"counts":counts,"changes":changes}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn distinguishes_claims_from_prose_and_ignores_kev_extensions() {
        let row = json!({"text":"CWE-20","links":[{"target":"CWE-20"}],"cwes":["CWE-12"]});
        assert!(Hit::identifier(kev::PARSER, "a", &row, "CWE-20").is_none());
        assert!(Hit::literal(kev::PARSER, &row, "cwe-20").is_none());
        assert_eq!(
            Hit::identifier(kev::PARSER, "a", &row, "CWE-12")
                .unwrap()
                .field,
            "target"
        );
        assert_eq!(
            Hit::identifier(super::super::JSON, "a", &row, "CWE-20")
                .unwrap()
                .field,
            "target"
        );
    }

    #[test]
    fn preview_preserves_unicode_and_secondary_citation() {
        let row = json!({"withdrawal":{"text":format!("{}DéCiSion{}","字".repeat(90),"ß".repeat(80)),
                                     "citation":{"offset":42}}});
        let hit = Hit::literal(csf::PARSER, &row, "décision").unwrap();
        assert_eq!(hit.detail.unwrap()["citation"]["offset"], 42);
        assert!(hit.preview.unwrap().contains("DéCiSion"));
    }
}
