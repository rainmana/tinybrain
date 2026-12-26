//! Subscriptions and inbox items belong to the engagement independently. The
//! caller holds the exclusive engagement lock across each read-modify-write.
use super::{
    State,
    inbox::{self, Item},
};
use crate::{
    datasets::{catalog::Object, json_error},
    findings::links::Request,
    store,
};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use serde::Deserialize;
use serde_json::Value;

const LABEL: &str = "DatasetSubscriptionV1";
const EDGE: &str = "HAS_DATASET_SUBSCRIPTION";
const ITEM: &str = "DatasetInboxItemV1";
const CITES: &str = "INBOX_CITES_RESEARCH";
const ITEM_EDGE: &str = "HAS_DATASET_INBOX_ITEM";

fn engagement(owner: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
}

fn subscriptions(owner: &str) -> Traversal<OnNodes, ReadOnly> {
    engagement(owner).out(Some(EDGE)).has_label(LABEL)
}

fn items(owner: &str) -> Traversal<OnNodes, ReadOnly> {
    engagement(owner).out(Some(ITEM_EDGE)).has_label(ITEM)
}

#[derive(Deserialize)]
struct Rows<T> {
    rows: Vec<T>,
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
    let Rows { rows }: Rows<Row> = client.query(QueryRequest::read(read)).send().await?;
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

pub(super) async fn put(
    client: &Client,
    state: &State,
    expected: Option<&str>,
    pins: &[Value],
) -> Result<String> {
    state.validate()?;
    let owner = &state.engagement_id;
    let text = serde_json::to_string(state)?;
    let id = store::sha256_hex(text.as_bytes());
    let mut counts = vec!["changed".to_owned()];
    let write = if let Some(expected) = expected {
        // Keep the matched node stream as the guard. A count is a scalar
        // even when zero, so it cannot guard conditional inbox writes.
        let mut write = write_batch()
            .var_as(
                "matched",
                subscriptions(owner)
                    .has("name", state.name.as_str())
                    .has("state_id", expected),
            )
            .var_as(
                "changed",
                g().n(NodeRef::var("matched"))
                    .set_property("state", text.as_str())
                    .set_property("state_id", id.as_str())
                    .count(),
            );
        for (i, item) in inbox::enqueue(state, &id, pins)?.into_iter().enumerate() {
            item.validate(owner)?;
            let node = format!("item{i}");
            let edge = format!("owned{i}");
            let props = vec![
                ("item_id", item.id().to_owned()),
                ("key", item.key()),
                ("subscription", item.subscription().to_owned()),
                ("search", item.search().to_owned()),
                ("status", item.status().to_owned()),
                ("revision_id", item.revision_id()?),
                ("item", serde_json::to_string(&item)?),
            ];
            let guard = BatchCondition::VarNotEmpty("matched".to_owned());
            write = write
                .var_as_if(&node, guard.clone(), g().add_n(ITEM, props))
                .var_as_if(
                    &edge,
                    guard,
                    engagement(owner)
                        .add_e(ITEM_EDGE, NodeRef::var(&node), Vec::<(&str, &str)>::new())
                        .count(),
                );
            counts.push(edge);
        }
        write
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
        .query(QueryRequest::write(write.returning(&counts)))
        .send()
        .await?;
    ensure!(
        counts.iter().all(|key| result[key] == 1),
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

#[derive(Deserialize)]
struct ItemRow {
    item_id: String,
    key: String,
    subscription: String,
    search: String,
    status: String,
    revision_id: String,
    item: String,
}

async fn read_items(
    client: &Client,
    owner: &str,
    nodes: Traversal<OnNodes, ReadOnly>,
) -> Result<Vec<Item>> {
    let read = read_batch()
        .var_as("owner", engagement(owner))
        .var_as(
            "rows",
            nodes.values(vec![
                "item_id",
                "key",
                "subscription",
                "search",
                "status",
                "revision_id",
                "item",
            ]),
        )
        .returning(["rows"]);
    let Rows { rows }: Rows<ItemRow> = client.query(QueryRequest::read(read)).send().await?;
    rows.into_iter()
        .map(|row| {
            ensure!(
                store::sha256_hex(row.item.as_bytes()) == row.revision_id,
                "inbox item digest mismatch"
            );
            let Object(item): Object<Item> =
                serde_json::from_str(&row.item).map_err(|e| json_error("inbox item", e))?;
            item.validate(owner)?;
            ensure!(
                item.id() == row.item_id
                    && item.key() == row.key
                    && item.subscription() == row.subscription
                    && item.search() == row.search
                    && item.status() == row.status
                    && item.revision_id()? == row.revision_id,
                "inconsistent inbox item"
            );
            Ok(item)
        })
        .collect()
}

async fn find_item(client: &Client, owner: &str, id: &str) -> Result<Option<Item>> {
    let mut rows = read_items(client, owner, items(owner).has("item_id", id).limit(2)).await?;
    ensure!(rows.len() <= 1, "duplicate inbox item");
    ensure!(
        rows.first().is_none_or(|item| item.id() == id),
        "inbox item mismatch"
    );
    Ok(rows.pop())
}

pub(super) async fn get_item(client: &Client, owner: &str, id: &str) -> Result<Item> {
    find_item(client, owner, id)
        .await?
        .context("inbox item not found")
}

pub(super) async fn earlier_reviews(
    client: &Client,
    owner: &str,
    search_filter: Option<(&str, bool)>,
    before: &str,
    limit: usize,
) -> Result<Vec<Item>> {
    let mut nodes = items(owner);
    if let Some((search, across)) = search_filter {
        nodes = nodes.where_(if across {
            Predicate::neq("search", search)
        } else {
            Predicate::eq("search", search)
        });
    }
    let nodes = nodes
        .where_(Predicate::neq("status", "new"))
        .where_(Predicate::lt("key", before))
        .order_by("key", Order::Desc)
        .limit(limit);
    let rows = read_items(client, owner, nodes).await?;
    let mut previous = before.to_owned();
    for item in &rows {
        let key = item.key();
        ensure!(
            search_filter.is_none_or(|(name, across)| (item.search() != name) == across)
                && item.status() != "new"
                && key < previous,
            "inconsistent earlier inbox review"
        );
        previous = key;
    }
    Ok(rows)
}

pub(super) async fn list_items(
    client: &Client,
    owner: &str,
    input: &inbox::List,
    resume_current: bool,
    limit: usize,
) -> Result<Vec<Item>> {
    let record = input.research.request()?;
    let mut nodes = match &record {
        Some(target) => target.node()?.in_(Some(CITES)).has_label(ITEM).dedup(),
        None => items(owner),
    };
    if let Some(name) = input.subscription.as_deref() {
        nodes = nodes.has("subscription", name);
    }
    if let Some(name) = input.search.as_deref() {
        nodes = nodes.has("search", name);
    }
    nodes = match input.status.as_str() {
        "all" => nodes,
        "open" => nodes.where_(Predicate::or(vec![
            Predicate::eq("status", "new"),
            Predicate::eq("status", "acknowledged"),
            Predicate::eq("status", "investigating"),
        ])),
        status => nodes.has("status", status),
    };
    if let Some(after) = input.after.as_deref() {
        nodes = nodes.where_(if resume_current {
            Predicate::gte("key", after)
        } else {
            Predicate::gt("key", after)
        });
    }
    let rows = read_items(
        client,
        owner,
        nodes.order_by("key", Order::Asc).limit(limit),
    )
    .await?;
    let mut previous = input.after.clone().unwrap_or_default();
    for (i, item) in rows.iter().enumerate() {
        let key = item.key();
        ensure!(
            key > previous || (i == 0 && resume_current && key == previous),
            "duplicate or unordered inbox item"
        );
        if let Some(target) = &record {
            ensure!(item.cites(target), "inconsistent inbox research link");
        }
        previous = key;
    }
    Ok(rows)
}

pub(super) async fn update_item(
    client: &Client,
    owner: &str,
    item: &Item,
    expected: &str,
    new_edge: Option<&Request>,
) -> Result<()> {
    item.validate(owner)?;
    // Only the first citation of an exact record needs an edge. Both writes
    // use the same matched item, so a stale review cannot add a citation.
    let write = write_batch().var_as("owner", engagement(owner)).var_as(
        "matched",
        items(owner)
            .has("item_id", item.id())
            .has("revision_id", expected),
    );
    let update = g()
        .n(NodeRef::var("matched"))
        .set_property("item", serde_json::to_string(item)?)
        .set_property("status", item.status())
        .set_property("revision_id", item.revision_id()?)
        .count();
    let write = if let Some(target) = new_edge {
        write
            .var_as("target", target.node()?)
            .var_as_if(
                "updated",
                BatchCondition::VarNotEmpty("target".to_owned()),
                update,
            )
            .var_as(
                "cited",
                g().n(NodeRef::var("matched"))
                    .add_e(CITES, NodeRef::var("target"), Vec::<(&str, &str)>::new())
                    .count(),
            )
            .returning(["updated", "cited"])
    } else {
        write.var_as("updated", update).returning(["updated"])
    };
    let result: Value = client.query(QueryRequest::write(write)).send().await?;
    ensure!(
        result["updated"] == 1 && (new_edge.is_none() || result["cited"] == 1),
        "unexpected inbox update count"
    );
    Ok(())
}

pub(super) async fn delete_item(
    client: &Client,
    owner: &str,
    id: &str,
    expected: &str,
) -> Result<()> {
    let write = write_batch()
        .var_as(
            "gone",
            items(owner)
                .has("item_id", id)
                .has("revision_id", expected)
                .drop(),
        )
        .returning(Vec::<String>::new());
    let _: Value = client.query(QueryRequest::write(write)).send().await?;
    ensure!(
        find_item(client, owner, id).await?.is_none(),
        "inbox item deletion failed"
    );
    Ok(())
}
