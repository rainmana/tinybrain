//! Search a caller-selected sequence of immutable editions in one engagement.
//! Never coalesce equal identifiers or turn a substring into a relationship.
use super::{csf, feed, mapping, query, read_inline, stix};
use crate::{artifacts, kev, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{collections::BTreeSet, path::Path};

const MAX_BYTES: u64 = 1024 * 1024 * 1024;

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct SearchAcross {
    /// Repeat for each edition, in search order. Select 1–8 distinct snapshots.
    #[arg(long = "snapshot-id", required = true, allow_hyphen_values = true)]
    #[schemars(length(min = 1, max = 8))]
    snapshot_ids: Vec<String>,
    /// Exact record ID, STIX external ID or explicit link endpoint.
    #[arg(long, allow_hyphen_values = true)]
    id: Option<String>,
    /// Literal substring of the searchable text, ignoring ASCII case.
    #[arg(long, allow_hyphen_values = true)]
    text: Option<String>,
    /// Refuse a replay if the engagement, source receipts, order or filter changed.
    #[arg(long)]
    expect_search_id: Option<String>,
    /// Repeat the original selection and filters with next_after.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

impl SearchAcross {
    pub(super) fn validate(&self) -> Result<()> {
        ensure!(
            (1..=8).contains(&self.snapshot_ids.len()),
            "select 1 to 8 snapshots"
        );
        let mut seen = BTreeSet::new();
        for id in &self.snapshot_ids {
            store::validate_id(id)?;
            ensure!(seen.insert(id), "duplicate snapshot ID");
        }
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

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let mut receipts = Vec::new();
        let mut remaining = MAX_BYTES;
        for id in &self.snapshot_ids {
            let receipt = artifacts::record(client, owner, id)
                .await?
                .context("snapshot not found")?;
            remaining = remaining
                .checked_sub(receipt["bytes"].as_u64().context("missing size")?)
                .context("selected snapshots exceed 1 GiB")?;
            receipts.push(receipt);
        }

        // Offsets are stable because the ordered inputs, parser versions and
        // term are pinned. A cursor is a consistency check, never a permission.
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
        let token = |n: usize| {
            format!(
                "{n}.{}",
                store::sha256_hex(format!("{scope}.{n}").as_bytes())
            )
        };
        let mut start = 0;
        if let Some(cursor) = &self.after {
            start = cursor
                .split_once('.')
                .and_then(|(n, _)| n.parse().ok())
                .context("invalid search cursor")?;
            ensure!(
                start > 0 && token(start) == *cursor,
                "cursor does not match this search"
            );
        }
        let mut page = Page {
            start,
            limit: self.limit.unwrap_or(20) as usize,
            total: 0,
            hits: Vec::new(),
            id: self.id,
            text: self.text.map(|s| s.to_ascii_lowercase()),
        };
        // Scan every selected edition, even after filling the page. A missing
        // or corrupt source must never look like an edition with zero matches.
        let mut snapshots = Vec::new();
        for receipt in receipts {
            let before = page.total;
            let snapshot = if receipt.get("feed_plan").is_some() {
                let mut data = feed::open(root, client, &receipt, true).await?;
                for (id, entry) in &data.entries {
                    let row = data.reader.read(id, entry)?;
                    page.consider(&data.snapshot, id, &row, || {
                        let (offset, bytes, sha256) = entry;
                        json!({"id":id,"offset":offset,"bytes":bytes,"sha256":sha256})
                    })?;
                }
                data.snapshot
            } else {
                let edition = read_inline(root, &receipt, true)?;
                for (id, row) in &edition.records {
                    page.consider(&edition.snapshot, id, row, || row["citation"].clone())?;
                }
                edition.snapshot
            };
            snapshots.push(json!({"snapshot":snapshot, "matches":page.total-before}));
        }
        ensure!(
            start == 0 || start < page.total,
            "search cursor beyond last match"
        );
        let end = start + page.hits.len();
        let next = (end < page.total).then(|| token(end));
        Ok(
            json!({"engagement_id":owner,"pin":pin,"snapshots":snapshots,"total_matches":page.total,
                  "records":page.hits,"next_after":next}),
        )
    }
}

struct Page {
    start: usize,
    limit: usize,
    total: usize,
    hits: Vec<Value>,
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

impl Page {
    fn consider(
        &mut self,
        snapshot: &Value,
        id: &str,
        row: &Value,
        cite: impl FnOnce() -> Value,
    ) -> Result<()> {
        let parser = snapshot["parser"]
            .as_str()
            .context("expected a dataset parser")?;
        let hit = match self.id.as_deref() {
            Some(key) => Hit::identifier(parser, id, row, key),
            None => Hit::literal(parser, row, self.text.as_deref().context("missing text")?),
        };
        let Some(hit) = hit else {
            return Ok(());
        };
        self.total += 1;
        if self.total <= self.start || self.hits.len() >= self.limit {
            return Ok(());
        }
        let citation = cite();
        ensure!(
            citation["id"] == id,
            "missing or inconsistent search citation"
        );
        let mut result = json!({"snapshot_id":snapshot["snapshot_id"], "id":id, "matched_by":hit.field,
            "citation":citation});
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
        if parser == mapping::PARSER {
            for key in [
                "source",
                "target",
                "relation",
                "basis",
                "attribution",
                "effective_from",
            ] {
                result[key] = row[key].clone();
            }
        }
        if parser != kev::PARSER {
            for field in [
                "kind",
                "vuln_status",
                "status",
                "revoked",
                "x_mitre_deprecated",
                "modified",
                "object_marking_refs",
                "granular_markings",
            ] {
                if let Some(value) = row.get(field) {
                    result[field] = value.clone();
                }
            }
        }
        self.hits.push(result);
        Ok(())
    }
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
