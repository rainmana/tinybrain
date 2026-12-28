//! The engagement owns each statement. Link it directly to the numbered
//! decision and the imported original in the same Helix write transaction.
use super::{Citation, DecisionRef};
use crate::findings::{original, owner_node, subjects};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use serde_json::{Value, json};

const LABEL: &str = "DecisionSourceV1";
const OWNED: &str = "HAS_DECISION_SOURCE";
const LINKED: &str = "HAS_SOURCE_CITATION";

async fn read(
    client: &Client,
    owner: &str,
    nodes: Traversal<OnNodes, ReadOnly>,
) -> Result<Vec<Citation>> {
    let batch = read_batch()
        .var_as("owner", owner_node(owner))
        .var_as(
            "rows",
            nodes.values(vec!["record", "citation_id", "request_id"]),
        )
        .returning(["rows"]);
    let result: Value = client.query(QueryRequest::read(batch)).send().await?;
    result["rows"]
        .as_array()
        .context("invalid source lookup")?
        .iter()
        .map(|row| Citation::decode(row, owner))
        .collect()
}

pub(super) async fn lookup(
    client: &Client,
    owner: &str,
    field: &str,
    id: &str,
) -> Result<Option<Citation>> {
    let nodes = g()
        .n(NodeRef::var("owner"))
        .out(Some(OWNED))
        .has_label(LABEL)
        .has(field, id)
        .limit(2);
    let mut rows = read(client, owner, nodes).await?;
    ensure!(rows.len() <= 1, "duplicate source citation");
    Ok(rows.pop())
}

pub(super) async fn page(
    client: &Client,
    owner: &str,
    decision: &DecisionRef,
    after: Option<String>,
    limit: u32,
) -> Result<(Vec<Citation>, Option<String>)> {
    let nodes = decision
        .request()
        .node()?
        .out(Some(LINKED))
        .has_label(LABEL);
    let page = subjects::Page { after, limit };
    let mut citations = read(
        client,
        owner,
        subjects::ordered(nodes, "citation_id", &page),
    )
    .await?;
    let mut last = page.after;
    let mut next = None;
    for (i, citation) in citations.iter().enumerate() {
        let id = citation.id()?;
        ensure!(
            citation.statement.research == *decision && last.as_ref().is_none_or(|v| v < &id),
            "inconsistent decision source page"
        );
        if i == limit as usize {
            next = last;
        }
        last = Some(id);
    }
    citations.truncate(limit as usize);
    Ok((citations, next))
}

pub(super) async fn insert(client: &Client, citation: &Citation) -> Result<()> {
    let owner = &citation.engagement_id;
    let statement = &citation.statement;
    let props = vec![
        ("citation_id", citation.id()?),
        ("request_id", statement.request_id(owner)?),
        ("record", serde_json::to_string(citation)?),
    ];
    let link = |from, label, to| {
        g().n(NodeRef::var(from))
            .add_e(label, NodeRef::var(to), Vec::<(&str, &str)>::new())
            .count()
    };
    let query = write_batch()
        .var_as("owner", owner_node(owner))
        .var_as("decision", statement.research.request().node()?)
        .var_as("dataset", original(&statement.snapshot_id))
        .var_as("citation", g().add_n(LABEL, props))
        .var_as("owned", link("owner", OWNED, "citation"))
        .var_as("linked", link("decision", LINKED, "citation"))
        .var_as("cited", link("citation", "CITES_ORIGINAL", "dataset"))
        .returning(["owned", "linked", "cited"]);
    let result: Value = client.query(QueryRequest::write(query)).send().await?;
    ensure!(
        result == json!({"owned":1,"linked":1,"cited":1}),
        "unexpected decision source link count"
    );
    Ok(())
}

/// Follow the same edge written by insert, starting at the engagement's
/// original. Other records also use CITES_ORIGINAL, so narrow by label.
pub(super) async fn for_snapshot(
    client: &Client,
    owner: &str,
    snapshot: &str,
) -> Result<Vec<Citation>> {
    const MAX: usize = 512;
    let nodes = original(snapshot)
        .in_(Some("CITES_ORIGINAL"))
        .has_label(LABEL)
        .limit(MAX + 1);
    let citations = read(client, owner, nodes).await?;
    ensure!(
        citations.len() <= MAX,
        "source impact exceeds {MAX} citations for this snapshot"
    );
    ensure!(
        citations
            .iter()
            .all(|c| c.statement.snapshot_id == snapshot),
        "source citation snapshot mismatch"
    );
    Ok(citations)
}
