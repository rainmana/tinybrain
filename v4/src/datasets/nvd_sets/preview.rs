//! Compare the effective latest records, including changes between two
//! annual editions. No sidecar files or published review objects.
use super::{Candidate, Manifest, Proposal, cve_year, lookup::timestamp, open_member, resolve};
use crate::{artifacts, datasets::feed, kev, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    cmp::Ordering,
    collections::{BTreeMap, BTreeSet},
    path::Path,
};
use time::OffsetDateTime;

const FORMAT: &str = "tinybrain.nvd-preview.v1";

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Preview {
    #[command(flatten)]
    #[serde(flatten)]
    proposal: Proposal,
    /// Continue this exact preview at the returned cursor.
    #[arg(long)]
    after: Option<String>,
    /// Changes per page. Totals always cover the complete selection.
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

impl Candidate {
    // Shared by a scoped reader and a guarded pin on the recovered writer.
    // Bind the actual base, ordered selections and attribution, never a page
    // size, wall clock or the caller's spelling/order of equivalent flags.
    pub(super) async fn review(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        base: Option<&(String, Manifest)>,
    ) -> Result<(String, BTreeMap<String, Value>)> {
        let mut sources = BTreeMap::new();
        let mut members: Vec<_> = self.annual.iter().chain(&self.modified).collect();
        if let Some((_, prior)) = base {
            members.extend(prior.annual.iter().chain(&prior.modified));
        }
        for member in members {
            let id = &member.snapshot_id;
            if sources.contains_key(id) {
                continue;
            }
            // prepare() verified the proposed annual baseline and outgoing
            // windows on rebase, or just the appended file on a rolling sync.
            // Check the remaining originals too, including retained years.
            let checked = if self.modified.is_empty() {
                member.year.is_none() || self.annual.iter().any(|m| m.snapshot_id == *id)
            } else {
                self.modified.last().is_some_and(|m| m.snapshot_id == *id)
            };
            let receipt = artifacts::record(client, owner, id)
                .await?
                .context("missing NVD source")?;
            if !checked {
                open_member(root, client, owner, member, true).await?;
            }
            sources.insert(
                id.clone(),
                json!({
                    "source":receipt["source"],"sha256":member.sha256,"bytes":member.bytes,
                    "acquired_unix_ms":receipt["acquired_unix_ms"],"edition":member.edition,
                    "parser":receipt["dataset_parser"]
                }),
            );
        }
        let bytes = serde_json::to_vec(&(
            FORMAT,
            owner,
            base.map(|(id, m)| (id, m.revision)),
            &self.annual,
            &self.modified,
            &sources,
        ))?;
        Ok((store::sha256_hex(&bytes), sources))
    }
}

fn cursor(review: &str, id: &str) -> String {
    format!(
        "{id}.{}",
        store::sha256_hex(format!("{review}:{id}").as_bytes())
    )
}

impl Preview {
    pub(crate) fn validate(&self) -> Result<()> {
        self.proposal.validate()?;
        ensure!(
            self.limit.is_none_or(|n| (1..=100).contains(&n)),
            "limit must be 1 to 100"
        );
        ensure!(
            self.after.as_ref().is_none_or(|s| s.len() <= 96),
            "invalid preview cursor"
        );
        Ok(())
    }

    pub(crate) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let base = resolve(client, owner, None).await?;
        // Each phase opens and verifies snapshots through Helix. Keep the
        // large nested futures out of the MCP worker's dispatch frame.
        let candidate = Box::pin(self.proposal.prepare(root, client, owner, base.as_ref())).await?;
        let (review, sources) =
            Box::pin(candidate.review(root, client, owner, base.as_ref())).await?;
        let mut start = "";
        if let Some(token) = &self.after {
            let (id, _) = token.split_once('.').context("invalid preview cursor")?;
            ensure!(
                kev::catalog::valid_cve(id) && cursor(&review, id) == *token,
                "cursor does not match this NVD preview"
            );
            start = id;
        }
        let prior = base.as_ref().map(|(_, m)| m);
        let mut page = Page::new(start, self.limit.unwrap_or(20) as usize);
        Box::pin(page.compare(root, client, owner, prior, &candidate)).await?;
        let next = if page.more {
            let id = page
                .changes
                .last()
                .and_then(|v| v["cve"].as_str())
                .context("empty preview page")?;
            Some(cursor(&review, id))
        } else {
            None
        };
        Ok(json!({
            "format":FORMAT, "engagement_id":owner,"base":self.proposal.base,
            "base_set_id":base.as_ref().map(|(id,_)|id),"review_id":review,
            "would_publish":prior.is_none_or(|m| !candidate.matches(m)),
            "annual":candidate.annual, "modified":candidate.modified,
            "sources":sources,"unreconciled":candidate.unreconciled,
            "totals":page.totals, "changes":page.changes, "next_after":next
        }))
    }
}

struct Source {
    id: String,
    reader: feed::Reader,
    before: bool,
    after: bool,
}

struct Hit {
    source: usize,
    entry: (u64, usize, String),
}

type Rows = BTreeMap<String, Vec<Hit>>;

struct Page<'a> {
    start: &'a str,
    limit: usize,
    changes: Vec<Value>,
    more: bool,
    totals: BTreeMap<&'static str, usize>,
}

impl<'a> Page<'a> {
    fn new(start: &'a str, limit: usize) -> Self {
        let totals = [
            "added",
            "removed",
            "newer",
            "older",
            "conflicting",
            "resolved",
            "unchanged",
        ]
        .map(|name| (name, 0))
        .into();
        Self {
            start,
            limit,
            changes: Vec::new(),
            more: false,
            totals,
        }
    }

    async fn compare(
        &mut self,
        root: &Path,
        client: &Client,
        owner: &str,
        prior: Option<&Manifest>,
        next: &Candidate,
    ) -> Result<()> {
        // A proposal either extends the current rolling history or drops it
        // entirely. Keep compact index entries for those bounded windows,
        // then process just one pair of annual indexes at a time.
        let mut sources = Vec::new();
        let mut years = BTreeMap::<u16, Rows>::new();
        let old = prior.map_or(&[][..], |m| m.modified.as_slice());
        let windows = if next.modified.is_empty() {
            old
        } else {
            &next.modified
        };
        for (i, member) in windows.iter().enumerate().rev() {
            let data = open_member(root, client, owner, member, false).await?;
            let source = sources.len();
            sources.push(Source {
                id: member.snapshot_id.clone(),
                reader: data.reader,
                before: i < old.len(),
                after: i < next.modified.len(),
            });
            for (id, entry) in data.entries {
                years
                    .entry(cve_year(&id)?)
                    .or_default()
                    .entry(id)
                    .or_default()
                    .push(Hit { source, entry });
            }
        }

        // prepare() never drops an annual year. Include IDs from uncovered
        // years too. The 2002 bucket includes all earlier identifiers.
        for member in &next.annual {
            years
                .entry(member.year.context("missing annual year")?)
                .or_default();
        }
        let rolling = sources.len();
        for (year, mut rows) in years {
            let incoming = next.annual.iter().find(|m| m.year == Some(year));
            let outgoing = prior.and_then(|m| m.annual.iter().find(|m| m.year == Some(year)));
            let same = incoming
                .zip(outgoing)
                .is_some_and(|(a, b)| a.snapshot_id == b.snapshot_id);
            for (member, before, after) in [
                (outgoing, true, same),
                (incoming.filter(|_| !same), false, true),
            ] {
                let Some(member) = member else { continue };
                let data = open_member(root, client, owner, member, false).await?;
                let source = sources.len();
                sources.push(Source {
                    id: member.snapshot_id.clone(),
                    reader: data.reader,
                    before,
                    after,
                });
                for (id, entry) in data.entries {
                    rows.entry(id).or_default().push(Hit { source, entry });
                }
            }
            for (cve, hits) in rows {
                self.compare_id(&mut sources, &cve, &hits)?;
            }
            sources.truncate(rolling);
        }
        Ok(())
    }

    fn compare_id(&mut self, sources: &mut [Source], cve: &str, hits: &[Hit]) -> Result<()> {
        // Equal raw hashes imply equal timestamps. Only parse competing
        // records or the rows actually requested for this page.
        let identical = hits.iter().all(|hit| hit.entry.2 == hits[0].entry.2);
        if identical
            && hits.iter().any(|h| sources[h.source].before)
            && hits.iter().any(|h| sources[h.source].after)
        {
            *self.totals.entry("unchanged").or_default() += 1;
            return Ok(());
        }
        let mut before = Latest::default();
        let mut after = Latest::default();
        for hit in hits {
            let source = &mut sources[hit.source];
            if identical {
                if source.before {
                    before.hits.push(hit);
                } else {
                    after.hits.push(hit);
                }
                continue;
            }
            let at = {
                let row = source.reader.read(cve, &hit.entry)?;
                timestamp(
                    row["last_modified"]
                        .as_str()
                        .context("missing CVE modification time")?,
                )?
            };
            if source.before {
                before.observe(hit, at);
            }
            if source.after {
                after.observe(hit, at);
            }
        }
        let change = before.change(&after);
        *self.totals.entry(change).or_default() += 1;
        if change == "unchanged" || cve <= self.start {
            return Ok(());
        }
        if self.changes.len() == self.limit {
            self.more = true;
        } else {
            self.changes.push(json!({
                "cve":cve, "change":change,
                "before":before.citations(sources,cve)?,
                "after":after.citations(sources,cve)?
            }));
        }
        Ok(())
    }
}

#[derive(Default)]
struct Latest<'a> {
    at: Option<OffsetDateTime>,
    hits: Vec<&'a Hit>,
}

impl<'a> Latest<'a> {
    fn observe(&mut self, hit: &'a Hit, at: OffsetDateTime) {
        match Some(at).cmp(&self.at) {
            Ordering::Less => return,
            Ordering::Greater => {
                self.hits.clear();
                self.at = Some(at);
            }
            Ordering::Equal => {}
        }
        self.hits.push(hit);
    }

    fn hashes(&self) -> BTreeSet<&str> {
        self.hits.iter().map(|hit| hit.entry.2.as_str()).collect()
    }

    fn change(&self, next: &Self) -> &'static str {
        if self.hits.is_empty() {
            return "added";
        }
        if next.hits.is_empty() {
            return "removed";
        }
        match next.at.cmp(&self.at) {
            Ordering::Greater => "newer",
            Ordering::Less => "older",
            Ordering::Equal => {
                let old = self.hashes();
                let new = next.hashes();
                if old == new {
                    "unchanged"
                } else if new.len() == 1 && new.is_subset(&old) {
                    "resolved"
                } else {
                    "conflicting"
                }
            }
        }
    }

    fn citations(&self, sources: &mut [Source], cve: &str) -> Result<Vec<Value>> {
        self.hits.iter().map(|hit| {
            let source = &mut sources[hit.source];
            let row = source.reader.read(cve, &hit.entry)?;
            let (offset,bytes,sha256) = &hit.entry;
            Ok(json!({
                "snapshot_id":source.id, "last_modified":row["last_modified"],"vuln_status":row["vuln_status"],
                "citation":{"id":cve,"offset":offset,"bytes":bytes,"sha256":sha256}
            }))
        }).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn hit(hash: &str) -> Hit {
        Hit {
            source: 0,
            entry: (0, 1, hash.into()),
        }
    }

    #[test]
    fn compare_distinct_latest_bytes_across_time_zones() -> Result<()> {
        let a = hit("a");
        let b = hit("b");
        let c = hit("c");
        let t = timestamp("2026-04-03T08:09:10")?;
        let same = timestamp("2026-04-03T01:09:10-07:00")?;
        let mut left = Latest::default();
        let mut right = Latest::default();
        left.observe(&a, t);
        left.observe(&a, same);
        assert_eq!(right.change(&left), "added");
        assert_eq!(left.change(&right), "removed");
        right.observe(&a, same);
        assert_eq!(left.change(&right), "unchanged");
        left.observe(&b, same);
        assert_eq!(left.change(&right), "resolved");
        assert_eq!(right.change(&left), "conflicting");
        right.observe(&c, t);
        assert_eq!(left.change(&right), "conflicting");
        right.observe(&c, t + time::Duration::SECOND);
        right.observe(&a, t);
        assert_eq!(right.hits.len(), 1);
        assert_eq!(left.change(&right), "newer");
        assert_eq!(right.change(&left), "older");
        Ok(())
    }
}
