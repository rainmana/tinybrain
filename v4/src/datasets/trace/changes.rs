//! Diff complete walks by aligned edition slot. Retain compact observations
//! while counting changes and reload full evidence only for the returned page.
use super::{Direction, Endpoints, Evidence, Index, Node, Prepared, Step, Trace, links, selection};
use crate::{
    datasets::changes::{Identities, Page, page},
    kev,
};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use serde::Serialize;
use serde_json::{Value, json};
use std::{collections::BTreeMap, path::Path};

type Fingerprint = [u8; 32];

pub(super) struct Comparison {
    fingerprint: Fingerprint,
    labels: Vec<Label>,
}

#[derive(PartialEq, Eq, PartialOrd, Ord, Serialize)]
struct Label {
    relation: Box<str>,
    view: Option<Box<str>>,
    occurrence: usize,
}

impl Comparison {
    pub(super) fn new(row: &selection::Row<'_>, endpoints: &[Endpoints]) -> Result<Self> {
        Ok(Self {
            fingerprint: row.fingerprint()?,
            labels: labels(row.parser()?, row.data, endpoints)?,
        })
    }
}

fn labels(parser: &str, row: &Value, endpoints: &[Endpoints]) -> Result<Vec<Label>> {
    // Count repeated claims about the same endpoints independently of other
    // links. An insertion earlier in the array can move every link_index.
    let mut seen = BTreeMap::new();
    let mut labels = Vec::with_capacity(endpoints.len());
    for (link, pair) in links(parser, row).iter().zip(endpoints) {
        let (relation, view) = if parser == kev::PARSER {
            ("references_cwe", None)
        } else {
            (
                link["relation"].as_str().context("missing link relation")?,
                link["view_id"].as_str(),
            )
        };
        let occurrence = seen
            .entry((&pair.source, &pair.target, relation, view))
            .or_insert(0);
        labels.push(Label {
            relation: relation.into(),
            view: view.map(Into::into),
            occurrence: *occurrence,
        });
        *occurrence += 1;
    }
    Ok(labels)
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize)]
struct Edge<'a> {
    claim: Node<'a>,
    source: Node<'a>,
    target: Node<'a>,
    label: &'a Label,
}

// Keep the identity exactly aligned with the walk's comparison key. An
// occurrence belongs to the claim, while its position and path can change.
fn record_edge(
    keys: &mut Identities<'_>,
    edge: &Edge<'_>,
    change: &'static str,
    ordinal: usize,
) -> Result<()> {
    keys.record(
        &("trace-edge", edge),
        "edge",
        edge.claim.id,
        change,
        ordinal,
    )
}

struct Observation<'a> {
    depth: u8,
    via: Direction,
    evidence: [Option<&'a Fingerprint>; 3],
    // Only used to reopen this edition's link.
    link_index: usize,
}

impl PartialEq for Observation<'_> {
    fn eq(&self, other: &Self) -> bool {
        self.depth == other.depth && self.via == other.via && self.evidence == other.evidence
    }
}

type Walk<'a> = BTreeMap<Edge<'a>, Observation<'a>>;

impl Index {
    fn comparison(&self, node: Node<'_>) -> Option<&Comparison> {
        self.editions[node.edition?]
            .get(node.id)?
            .comparison
            .as_deref()
    }

    fn fingerprint(&self, node: Node<'_>) -> Option<&Fingerprint> {
        self.comparison(node).map(|c| &c.fingerprint)
    }
}

impl Prepared {
    fn observe<'a>(&'a self, query: &'a Trace) -> Result<Walk<'a>> {
        let mut walk = BTreeMap::new();
        let start = query.start();
        // An absent replacement start cannot lead to any reachable edges,
        // even when claims elsewhere still reference the missing ID.
        if !self.index.present(start) {
            return Ok(walk);
        }
        self.index.visit(&self.routes, start, query, |step| {
            let claim = self
                .index
                .comparison(step.claim)
                .context("missing claim evidence")?;
            let edge = Edge {
                claim: step.claim,
                source: step.source,
                target: step.target,
                label: claim
                    .labels
                    .get(step.link_index)
                    .context("missing claim label")?,
            };
            let observation = Observation {
                depth: step.depth,
                via: step.via,
                evidence: [
                    Some(&claim.fingerprint),
                    self.index.fingerprint(step.source),
                    self.index.fingerprint(step.target),
                ],
                link_index: step.link_index,
            };
            ensure!(
                walk.insert(edge, observation).is_none(),
                "duplicate trace edge"
            );
            Ok(())
        })?;
        Ok(walk)
    }

    async fn render(
        &self,
        root: &Path,
        client: &Client,
        start: Node<'_>,
        walk: &Walk<'_>,
        keys: &[(Edge<'_>, &str)],
    ) -> Result<(Value, Vec<Value>)> {
        let mut steps = Vec::new();
        let mut positions = Vec::new();
        for (i, (edge, _)) in keys.iter().enumerate() {
            if let Some(value) = walk.get(edge) {
                positions.push(i);
                steps.push(Step {
                    depth: value.depth,
                    via: value.via,
                    source: edge.source,
                    target: edge.target,
                    claim: edge.claim,
                    link_index: value.link_index,
                });
            }
        }
        let evidence = Evidence::load(root, client, &self.receipts, start, &steps, true).await?;
        let mut edges = vec![Value::Null; keys.len()];
        for (i, step) in positions.into_iter().zip(&steps) {
            edges[i] = evidence.edge(&self.snapshots, step)?;
        }
        let summary = json!({"pin":self.pin, "snapshots":self.snapshots,
            "start":evidence.endpoint(&self.snapshots, start), "total_edges":walk.len()});
        Ok((summary, edges))
    }
}

pub(in crate::datasets) async fn diff(
    root: &Path,
    client: &Client,
    owner: &str,
    before: Trace,
    after: Trace,
    mut window: Page<'_, '_>,
) -> Result<Value> {
    let old = before.prepare(root, client, owner, true).await?;
    let new = after.prepare(root, client, owner, true).await?;
    // A subscription can advance past a missing start and see it reappear.
    let start_change = match (
        old.index.fingerprint(before.start()),
        new.index.fingerprint(after.start()),
    ) {
        (None, Some(_)) => "added",
        (Some(_), None) => "removed",
        (a, b) if a == b => "unchanged",
        _ => "changed",
    };
    // The start can change without any edge changes. Every diff page includes it.
    if start_change != "unchanged"
        && let Some(keys) = window.identities.as_deref_mut()
    {
        keys.record(
            &("trace-start", before.start()),
            "start",
            &before.id,
            start_change,
            0,
        )?;
    }
    let left = old.observe(&before)?;
    let right = new.observe(&after)?;
    let impact = window.identities.is_some();
    let (counts, keys) = page(&left, &right, window, record_edge)?;
    if impact {
        // Preparation already verified all originals. Reopening the start
        // edition is only necessary when returning cited evidence.
        return Ok(json!({
            "before":{"pin":old.pin,"snapshots":old.snapshots},
            "after":{"pin":new.pin,"snapshots":new.snapshots},
            "start_change":start_change,"counts":counts
        }));
    }
    let (before_summary, old_edges) = old
        .render(root, client, before.start(), &left, &keys)
        .await?;
    let (after_summary, new_edges) = new
        .render(root, client, after.start(), &right, &keys)
        .await?;
    let changes = keys
        .into_iter()
        .zip(old_edges)
        .zip(new_edges)
        .map(
            |(((_, change), before), after)| json!({"change":change,"before":before,"after":after}),
        )
        .collect::<Vec<_>>();
    Ok(
        json!({"before":before_summary, "after":after_summary, "start_change":start_change,
          "counts":counts, "changes":changes}),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::datasets::{
        cwe,
        trace::{Projection, routes},
    };

    fn fixture(cwes: &[&str], stamp: u8, resolve: bool) -> Result<Prepared> {
        let snapshots = vec![json!({"parser":kev::PARSER}), json!({"parser":cwe::PARSER})];
        let mut index = Index::default();
        let row = json!({"cwes":cwes, "links":[{"target":"untrusted-extension"}]});
        let links = index.project(kev::PARSER, &row)?;
        let comparison = Comparison {
            fingerprint: [stamp; 32],
            labels: labels(kev::PARSER, &row, &links)?,
        };
        index.editions.push(BTreeMap::from([(
            "A".into(),
            Projection {
                links,
                comparison: Some(Box::new(comparison)),
            },
        )]));
        let mut targets = BTreeMap::new();
        if resolve {
            targets.insert(
                "CWE-1".into(),
                Projection {
                    links: vec![],
                    comparison: Some(Box::new(Comparison {
                        fingerprint: [4; 32],
                        labels: vec![],
                    })),
                },
            );
        }
        index.editions.push(targets);
        Ok(Prepared {
            routes: routes(&snapshots)?,
            snapshots,
            index,
            receipts: vec![],
            pin: Value::Null,
            scope: String::new(),
            offset: 0,
        })
    }

    #[test]
    fn duplicate_references_keep_identity_when_another_link_is_inserted() -> Result<()> {
        let query = serde_json::from_value(
            json!({"snapshot_ids":["k","c"], "start_snapshot":"k", "id":"A"}),
        )?;
        let before = fixture(&["CWE-1", "CWE-1"], 1, false)?;
        let after = fixture(&["CWE-2", "CWE-1", "CWE-1"], 2, false)?;
        let left = before.observe(&query)?;
        let right = after.observe(&query)?;
        let (counts, keys) = page(&left, &right, Page::new(0, 1), record_edge)?;
        assert_eq!(
            counts,
            json!({"added":1,"removed":0,"changed":2,"unchanged":0})
        );
        let (edge, change) = keys[0];
        assert_eq!(change, "changed");
        assert_eq!(left[&edge].link_index, 0);
        assert_eq!(right[&edge].link_index, 1);

        // Both occurrences of CWE-1 still match, including the one beyond
        // the first page. The removal of CWE-3 does not match the new CWE-2.
        let original = fixture(&["CWE-1", "CWE-3"], 0, false)?;
        let mut current = Identities::default();
        page(&left, &right, Page::collect(&mut current), record_edge)?;
        let mut earlier = current.intersect();
        page(
            &original.observe(&query)?,
            &left,
            Page::collect(&mut earlier),
            record_edge,
        )?;
        assert_eq!(earlier.overlap_count, 2);
        Ok(())
    }

    #[test]
    fn new_resolution_changes_an_existing_edge_and_a_missing_start_stops_the_walk() -> Result<()> {
        let query = serde_json::from_value(
            json!({"snapshot_ids":["k","c"], "start_snapshot":"k", "id":"A"}),
        )?;
        let before = fixture(&["CWE-1", "CWE-2"], 1, false)?;
        let after = fixture(&["CWE-1", "CWE-2"], 1, true)?;
        let left = before.observe(&query)?;
        let right = after.observe(&query)?;
        let (counts, keys) = page(&left, &right, Page::new(0, 2), record_edge)?;
        assert_eq!(
            counts,
            json!({"added":0,"removed":0,"changed":1,"unchanged":1})
        );
        assert_eq!(keys[0].0.target.id, "CWE-1");
        let reverse = serde_json::from_value(
            json!({"snapshot_ids":["k","c"], "start_snapshot":"c", "id":"CWE-1"}),
        )?;
        assert_eq!(after.observe(&reverse)?.len(), 1);
        assert!(before.observe(&reverse)?.is_empty());
        Ok(())
    }
}
