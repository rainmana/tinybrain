//! Bounded breadth-first walks over explicit claims in verified local editions.
//! An endpoint is always scoped to a snapshot, never just an ID string.
mod changes;
pub(super) use changes::diff;

use super::{JSON, catalog, csf, cwe, feed, mapping, query, selection, stix, top10};
use crate::{kev, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::Path,
};

const MAX_RECORDS: usize = 250_000;
const MAX_LINKS: usize = 500_000;

#[derive(Clone, Copy, Default, PartialEq, clap::ValueEnum, Deserialize, Serialize, JsonSchema)]
#[serde(rename_all = "lowercase")]
enum Direction {
    #[default]
    Both,
    Outgoing,
    Incoming,
}

#[derive(Clone, clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Trace {
    /// Repeat for 1–8 distinct editions, including the start and any pinned mapping endpoints.
    #[arg(long = "snapshot-id", required = true, allow_hyphen_values = true)]
    #[schemars(length(min = 1, max = 8))]
    pub(super) snapshot_ids: Vec<String>,
    /// Selected snapshot containing the starting record.
    #[arg(long, allow_hyphen_values = true)]
    pub(super) start_snapshot: String,
    /// Exact record ID in the starting edition.
    #[arg(long, allow_hyphen_values = true)]
    id: String,
    /// Traverse links in either direction (both), outgoing only or incoming only.
    #[arg(long, value_enum, default_value = "both")]
    #[serde(default)]
    direction: Direction,
    /// Number of hops from the starting record (1–3, default 1).
    #[arg(long, default_value_t = 1)]
    #[serde(default = "one")]
    #[schemars(range(min = 1, max = 3))]
    depth: u8,
    /// Refuse a replay if the engagement, editions or traversal changed.
    #[arg(long)]
    pub(super) expect_trace_id: Option<String>,
    /// Repeat the selection and traversal with next_after from the previous page.
    #[arg(long, allow_hyphen_values = true)]
    pub(super) after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    pub(super) limit: Option<u32>,
}

fn one() -> u8 {
    1
}

struct Prepared {
    receipts: Vec<Value>,
    snapshots: Vec<Value>,
    pin: Value,
    scope: String,
    offset: usize,
    index: Index,
    routes: Vec<Route>,
}

impl Trace {
    pub(super) fn validate(&self) -> Result<()> {
        selection::validate(&self.snapshot_ids)?;
        ensure!(
            self.snapshot_ids.contains(&self.start_snapshot),
            "select the starting snapshot"
        );
        ensure!(catalog::valid_id(&self.id), "invalid starting record ID");
        ensure!((1..=3).contains(&self.depth), "depth must be 1 to 3");
        ensure!(
            self.expect_trace_id.as_deref().is_none_or(super::is_digest),
            "expected a lowercase trace SHA-256"
        );
        query::validate_page(self.after.as_deref(), self.limit)
    }

    fn start(&self) -> Node<'_> {
        Node {
            edition: self
                .snapshot_ids
                .iter()
                .position(|s| s == &self.start_snapshot),
            id: &self.id,
        }
    }

    async fn prepare(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        compare: bool,
    ) -> Result<Prepared> {
        let receipts = selection::receipts(client, owner, &self.snapshot_ids).await?;
        let mut pin = json!({"snapshot_ids":self.snapshot_ids,"start_snapshot":self.start_snapshot,
                             "id":self.id,"direction":self.direction,"depth":self.depth});
        let scope = store::sha256_hex(&serde_json::to_vec(&("trace.v1", owner, &receipts, &pin))?);
        ensure!(
            self.expect_trace_id.as_ref().is_none_or(|s| s == &scope),
            "trace ID does not match this query"
        );
        pin["expect_trace_id"] = json!(scope);
        let offset = selection::offset(&scope, self.after.as_deref())?;

        let mut snapshots = Vec::new();
        let mut index = Index::default();
        for receipt in &receipts {
            let mut rows = BTreeMap::new();
            let snapshot = selection::scan(root, client, receipt, None, |row| {
                let links = index.project(row.parser()?, row.data)?;
                let comparison = if compare {
                    Some(Box::new(changes::Comparison::new(&row, &links)?))
                } else {
                    None
                };
                rows.insert(row.id.to_owned(), Projection { links, comparison });
                Ok(())
            })
            .await?;
            snapshots.push(snapshot);
            index.editions.push(rows);
        }
        let routes = routes(&snapshots)?;
        Ok(Prepared {
            receipts,
            snapshots,
            pin,
            scope,
            offset,
            index,
            routes,
        })
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let Prepared {
            receipts,
            snapshots,
            pin,
            scope,
            offset,
            index,
            routes,
        } = self.prepare(root, client, owner, false).await?;
        let start = self.start();
        ensure!(
            index.present(start),
            "starting record not found in selected edition"
        );
        let (total, steps) = index.walk(&routes, start, &self, offset)?;
        ensure!(
            offset == 0 || offset < total,
            "trace cursor beyond last edge"
        );
        let end = offset + steps.len();
        let next = (end < total).then(|| selection::token(&scope, end));
        let evidence = Evidence::load(root, client, &receipts, start, &steps, false).await?;
        let edges = steps
            .iter()
            .map(|step| evidence.edge(&snapshots, step))
            .collect::<Result<Vec<_>>>()?;
        Ok(
            json!({"engagement_id":owner,"pin":pin,"snapshots":snapshots,
                  "start":evidence.endpoint(&snapshots, start),"total_edges":total,
                  "edges":edges,"next_after":next}),
        )
    }
}

// Resolve by parser and publisher pins. Namespaces and record IDs alone are
// caller-controlled and cannot authorize an inter-edition join.
struct Route {
    source: usize,
    target: Option<usize>,
}

fn routes(snapshots: &[Value]) -> Result<Vec<Route>> {
    let mut cwes = snapshots
        .iter()
        .enumerate()
        .filter(|(_, s)| s["parser"] == cwe::PARSER)
        .map(|(i, _)| i);
    let cwe = cwes.next();
    ensure!(cwes.next().is_none(), "select at most one CWE edition");
    let resolve = |pin: &Value| -> Result<usize> {
        let mut matches = snapshots.iter().enumerate().filter(|(_, s)| {
            matches!(
                s["parser"].as_str(),
                Some(JSON | csf::PARSER | top10::PARSER)
            ) && mapping::matches_pin(pin, s)
        });
        let (i, _) = matches
            .next()
            .context("select both exact mapping endpoint editions")?;
        ensure!(
            matches.next().is_none(),
            "ambiguous mapping endpoint edition"
        );
        Ok(i)
    };
    snapshots
        .iter()
        .enumerate()
        .map(|(i, s)| {
            Ok(match s["parser"].as_str() {
                Some(mapping::PARSER) => Route {
                    source: resolve(&s["mapping"]["from"])?,
                    target: Some(resolve(&s["mapping"]["to"])?),
                },
                Some(top10::PARSER | feed::NVD | kev::PARSER) => Route {
                    source: i,
                    target: cwe,
                },
                _ => Route {
                    source: i,
                    target: Some(i),
                },
            })
        })
        .collect()
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize)]
struct Node<'a> {
    edition: Option<usize>,
    id: &'a str,
}

impl Direction {
    fn follow<'a>(
        self,
        source: Node<'a>,
        target: Node<'a>,
        frontier: &BTreeSet<Node<'a>>,
        visited: &BTreeSet<Node<'a>>,
    ) -> Option<(Self, Node<'a>)> {
        // Both directions can discover a link. Emit it on the earliest
        // frontier only, preferring the forward direction for ties.
        let (via, other) = if self != Self::Incoming && frontier.contains(&source) {
            (Self::Outgoing, target)
        } else if self != Self::Outgoing && frontier.contains(&target) {
            (Self::Incoming, source)
        } else {
            return None;
        };
        (self != Self::Both || !visited.contains(&other)).then_some((via, other))
    }
}

struct Step<'a> {
    depth: u8,
    via: Direction,
    source: Node<'a>,
    target: Node<'a>,
    claim: Node<'a>,
    link_index: usize,
}

struct Endpoints {
    source: Option<String>,
    target: String,
}

struct Projection {
    links: Vec<Endpoints>,
    comparison: Option<Box<changes::Comparison>>,
}

#[derive(Default)]
struct Index {
    editions: Vec<BTreeMap<String, Projection>>,
    records: usize,
    links: usize,
}

fn links<'a>(parser: &str, row: &'a Value) -> &'a [Value] {
    let key = if parser == kev::PARSER {
        "cwes"
    } else {
        "links"
    };
    row[key].as_array().map(Vec::as_slice).unwrap_or_default()
}

impl Index {
    // Store only IDs in the walk index. Retaining full projections for every
    // row in a large selection could consume much more than the original bytes.
    fn project(&mut self, parser: &str, row: &Value) -> Result<Vec<Endpoints>> {
        self.records += 1;
        ensure!(self.records <= MAX_RECORDS, "trace exceeds 250000 records");
        let links = links(parser, row);
        self.links += links.len();
        ensure!(self.links <= MAX_LINKS, "trace exceeds 500000 links");
        links
            .iter()
            .map(|link| {
                let source = match parser {
                    mapping::PARSER => {
                        Some(row["source"].as_str().context("missing mapping source")?)
                    }
                    stix::PARSER => link["source"].as_str(),
                    _ => None,
                };
                let target = if parser == kev::PARSER {
                    link
                } else {
                    &link["target"]
                };
                Ok(Endpoints {
                    source: source.map(str::to_owned),
                    target: target.as_str().context("missing link target")?.to_owned(),
                })
            })
            .collect()
    }

    fn present(&self, node: Node<'_>) -> bool {
        node.edition
            .is_some_and(|i| self.editions[i].contains_key(node.id))
    }

    fn walk<'a>(
        &'a self,
        routes: &[Route],
        start: Node<'a>,
        query: &Trace,
        offset: usize,
    ) -> Result<(usize, Vec<Step<'a>>)> {
        let mut page = Vec::new();
        let mut total = 0;
        self.visit(routes, start, query, |step| {
            total += 1;
            if total > offset && page.len() < query.limit.unwrap_or(20) as usize {
                page.push(step);
            }
            Ok(())
        })?;
        Ok((total, page))
    }

    fn visit<'a>(
        &'a self,
        routes: &[Route],
        start: Node<'a>,
        query: &Trace,
        mut emit: impl FnMut(Step<'a>) -> Result<()>,
    ) -> Result<()> {
        let mut frontier = BTreeSet::from([start]);
        let mut visited = BTreeSet::new();
        for depth in 1..=query.depth {
            let mut next = BTreeSet::new();
            for (i, rows) in self.editions.iter().enumerate() {
                let route = &routes[i];
                for (id, row) in rows {
                    let claim = Node {
                        edition: Some(i),
                        id,
                    };
                    for (link_index, link) in row.links.iter().enumerate() {
                        let source = Node {
                            edition: Some(route.source),
                            id: link.source.as_deref().unwrap_or(id),
                        };
                        let target = Node {
                            edition: route.target,
                            id: &link.target,
                        };
                        let Some((via, other)) =
                            query.direction.follow(source, target, &frontier, &visited)
                        else {
                            continue;
                        };
                        emit(Step {
                            depth,
                            via,
                            source,
                            target,
                            claim,
                            link_index,
                        })?;
                        if depth < query.depth
                            && !visited.contains(&other)
                            && !frontier.contains(&other)
                            && self.present(other)
                        {
                            next.insert(other);
                        }
                    }
                }
            }
            if next.is_empty() {
                break;
            }
            visited.append(&mut frontier);
            frontier = next;
        }
        Ok(())
    }
}

// Reopen only the editions on this page. The first pass checked every
// selection. This pass rechecks the originals and retrieves cited evidence.
struct Record {
    details: Value,
    links: Vec<Value>,
}
struct Evidence(Vec<BTreeMap<String, Record>>);

impl Evidence {
    async fn load(
        root: &Path,
        client: &Client,
        receipts: &[Value],
        start: Node<'_>,
        steps: &[Step<'_>],
        compare: bool,
    ) -> Result<Self> {
        let mut wanted = vec![BTreeSet::new(); receipts.len()];
        for node in
            std::iter::once(start).chain(steps.iter().flat_map(|s| [s.claim, s.source, s.target]))
        {
            if let Some(i) = node.edition {
                wanted[i].insert(node.id);
            }
        }
        let mut records = Vec::new();
        for (receipt, ids) in receipts.iter().zip(wanted) {
            let mut rows = BTreeMap::new();
            if !ids.is_empty() {
                selection::scan(root, client, receipt, Some(&ids), |row| {
                    let parser = row.parser()?;
                    let mut details = row.evidence()?;
                    details["present"] = json!(true);
                    if parser == cwe::PARSER
                        && let Some(usage) = row.data.get("mapping_usage")
                    {
                        details["mapping_usage"] = usage.clone();
                    }
                    if compare {
                        row.comparison_details(&mut details)?;
                    } else if parser == csf::PARSER
                        && let Some(reason) = row.data.get("withdrawal")
                    {
                        details["withdrawal"] = json!({"id":reason["id"],"citation":reason["citation"],
                                                      "projection":reason["projection"]});
                    }
                    let links = links(parser, row.data).to_vec();
                    rows.insert(row.id.to_owned(), Record { details, links });
                    Ok(())
                })
                .await?;
            }
            records.push(rows);
        }
        Ok(Self(records))
    }

    fn endpoint(&self, snapshots: &[Value], node: Node<'_>) -> Value {
        if let Some(i) = node.edition
            && let Some(record) = self.0[i].get(node.id)
        {
            return record.details.clone();
        }
        let snapshot_id = node.edition.map(|i| &snapshots[i]["snapshot_id"]);
        json!({"snapshot_id":snapshot_id,"id":node.id,"present":false})
    }

    fn edge(&self, snapshots: &[Value], step: &Step<'_>) -> Result<Value> {
        let i = step.claim.edition.context("missing claim edition")?;
        let claim = self.0[i]
            .get(step.claim.id)
            .context("missing claim record")?;
        let mut link = claim
            .links
            .get(step.link_index)
            .context("missing claim link")?
            .clone();
        if snapshots[i]["parser"] == kev::PARSER {
            link = json!({"relation":"references_cwe","target":link});
        }
        Ok(json!({"depth":step.depth,"via":step.via,
            "source":self.endpoint(snapshots,step.source),"target":self.endpoint(snapshots,step.target),
            "claim":claim.details,"link_index":step.link_index,"link":link}))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cycles_diamonds_and_same_level_links_are_cited_once() -> Result<()> {
        let mut index = Index::default();
        let mut rows = BTreeMap::new();
        for (id, targets) in [("a", "bc"), ("b", "cd"), ("c", "d"), ("d", "ad")] {
            let links: Vec<_> = targets
                .chars()
                .map(|target| json!({"target":target}))
                .collect();
            rows.insert(
                id.into(),
                Projection {
                    links: index.project(JSON, &json!({"links":links}))?,
                    comparison: None,
                },
            );
        }
        index.editions.push(rows);
        let routes = routes(&[json!({"parser":JSON})])?;
        let start = Node {
            edition: Some(0),
            id: "a",
        };
        let mut query: Trace = serde_json::from_value(
            json!({"snapshot_ids":["s"],"start_snapshot":"s","id":"a","depth":3}),
        )?;
        let walk = |query: &Trace, offset| {
            let (total, steps) = index.walk(&routes, start, query, offset).unwrap();
            assert_eq!(total, 7);
            steps
                .iter()
                .map(|s| {
                    (
                        s.depth,
                        s.source.id,
                        s.target.id,
                        s.via == Direction::Outgoing,
                    )
                })
                .collect::<Vec<_>>()
        };
        let both = walk(&query, 0);
        assert_eq!(
            both,
            [
                (1, "a", "b", true),
                (1, "a", "c", true),
                (1, "d", "a", false),
                (2, "b", "c", true),
                (2, "b", "d", true),
                (2, "c", "d", true),
                (2, "d", "d", true)
            ]
        );
        query.limit = Some(2);
        assert_eq!(walk(&query, 2), both[2..4]);
        query.direction = Direction::Outgoing;
        assert_eq!(walk(&query, 5), [(3, "d", "a", true), (3, "d", "d", true)]);
        query.direction = Direction::Incoming;
        assert_eq!(
            walk(&query, 5),
            [(3, "a", "c", false), (3, "b", "c", false)]
        );
        Ok(())
    }

    #[test]
    fn trace_limits_count_links_and_isolated_records_across_editions() {
        let mut index = Index {
            records: MAX_RECORDS - 2,
            links: MAX_LINKS - 1,
            ..Index::default()
        };
        assert!(
            index
                .project(JSON, &json!({"links":[{"target":"x"}]}))
                .is_ok()
        );
        assert!(
            index
                .project(kev::PARSER, &json!({"cwes":["CWE-1"]}))
                .is_err()
        );
        assert!(index.project(JSON, &json!({"links":[]})).is_err());
    }
}
