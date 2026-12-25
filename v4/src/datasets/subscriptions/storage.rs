//! One engagement-owned node per subscription. The caller holds the exclusive
//! engagement lock from the name lookup through each creation, update or drop.
use super::State;
use crate::{
    datasets::{catalog::Object, json_error},
    store,
};
use anyhow::{Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use serde::Deserialize;
use serde_json::Value;

const LABEL: &str = "DatasetSubscriptionV1";
const EDGE: &str = "HAS_DATASET_SUBSCRIPTION";

fn engagement(owner: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
}

fn subscriptions(owner: &str) -> Traversal<OnNodes, ReadOnly> {
    engagement(owner).out(Some(EDGE)).has_label(LABEL)
}

#[derive(Deserialize)]
struct Rows {
    rows: Vec<Row>,
}

#[derive(Deserialize)]
struct Row {
    name: String,
    state_id: String,
    state: String,
}

async fn read(
    client: &Client,
    owner: &str,
    nodes: Traversal<OnNodes, ReadOnly>,
) -> Result<Vec<(String, State)>> {
    let read = read_batch()
        .var_as("rows", nodes.values(vec!["name", "state_id", "state"]))
        .returning(["rows"]);
    let Rows { rows } = client.query(QueryRequest::read(read)).send().await?;
    rows.into_iter()
        .map(|row| {
            ensure!(
                store::sha256_hex(row.state.as_bytes()) == row.state_id,
                "subscription digest mismatch"
            );
            let Object(state): Object<State> = serde_json::from_str(&row.state)
                .map_err(|e| json_error("subscription state", e))?;
            ensure!(
                state.engagement_id == owner && state.name == row.name,
                "subscription identity mismatch"
            );
            state.validate()?;
            Ok((row.state_id, state))
        })
        .collect()
}

pub(super) async fn find(
    client: &Client,
    owner: &str,
    name: &str,
) -> Result<Option<(String, State)>> {
    store::validate_id(name)?;
    let mut rows = read(
        client,
        owner,
        subscriptions(owner).has("name", name).limit(2),
    )
    .await?;
    ensure!(rows.len() <= 1, "duplicate subscription name");
    ensure!(
        rows.first().is_none_or(|(_, state)| state.name == name),
        "subscription name mismatch"
    );
    Ok(rows.pop())
}

pub(super) async fn list(
    client: &Client,
    owner: &str,
    after: Option<&str>,
    limit: usize,
) -> Result<Vec<(String, State)>> {
    let mut nodes = subscriptions(owner);
    if let Some(name) = after {
        store::validate_id(name)?;
        nodes = nodes.where_(Predicate::gt("name", name));
    }
    let rows = read(
        client,
        owner,
        nodes.order_by("name", Order::Asc).limit(limit),
    )
    .await?;
    let mut previous = after.unwrap_or_default();
    for (_, state) in &rows {
        ensure!(
            state.name.as_str() > previous,
            "duplicate or unordered subscription name"
        );
        previous = &state.name;
    }
    Ok(rows)
}

pub(super) async fn put(client: &Client, state: &State, expected: Option<&str>) -> Result<String> {
    state.validate()?;
    let owner = &state.engagement_id;
    let text = serde_json::to_string(state)?;
    let id = store::sha256_hex(text.as_bytes());
    let write = if let Some(expected) = expected {
        write_batch().var_as(
            "changed",
            subscriptions(owner)
                .has("name", state.name.as_str())
                .has("state_id", expected)
                .set_property("state", text.as_str())
                .set_property("state_id", id.as_str())
                .count(),
        )
    } else {
        let props = vec![
            ("name", state.name.as_str()),
            ("state_id", id.as_str()),
            ("state", text.as_str()),
        ];
        write_batch()
            .var_as("subscription", g().add_n(LABEL, props))
            .var_as(
                "changed",
                engagement(owner)
                    .add_e(
                        EDGE,
                        NodeRef::var("subscription"),
                        Vec::<(&str, &str)>::new(),
                    )
                    .count(),
            )
    };
    let result: Value = client
        .query(QueryRequest::write(write.returning(["changed"])))
        .send()
        .await?;
    ensure!(
        result["changed"] == 1,
        "unexpected subscription write count"
    );
    Ok(id)
}

pub(super) async fn remove(client: &Client, owner: &str, name: &str, expect: &str) -> Result<()> {
    let write = write_batch()
        .var_as(
            "gone",
            subscriptions(owner)
                .has("name", name)
                .has("state_id", expect)
                .drop(),
        )
        .returning(Vec::<String>::new());
    let _: Value = client.query(QueryRequest::write(write)).send().await?;
    // A Helix drop returns an empty stream even on success.
    ensure!(
        find(client, owner, name).await?.is_none(),
        "subscription deletion failed"
    );
    Ok(())
}

pub(super) async fn ensure_unused(client: &Client, owner: &str, saved_id: &str) -> Result<()> {
    // Read one extra row to catch duplicate names straddling a page boundary.
    const PAGE: usize = 64;
    let mut after = None;
    loop {
        let rows = list(client, owner, after.as_deref(), PAGE + 1).await?;
        for (_, state) in rows.iter().take(PAGE) {
            ensure!(
                !state
                    .searches
                    .iter()
                    .any(|watch| watch.saved_id == saved_id),
                "saved search in use, unsubscribe before deleting"
            );
        }
        if rows.len() <= PAGE {
            return Ok(());
        }
        after = Some(rows[PAGE - 1].1.name.clone());
    }
}
