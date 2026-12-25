//! Engagement-owned replay pins. The store holds the exclusive engagement
//! lock across each write's identity check and Helix transaction.
use super::{SearchAcross, Trace, catalog::Object, is_digest, json_error, query};
use crate::store;
use anyhow::{Context, Result, bail, ensure};
use helix_db::{Client, dsl::prelude::*};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use uuid::Uuid;

const LABEL: &str = "SavedSearchV1";
const EDGE: &str = "HAS_SAVED_SEARCH";

fn engagement(owner: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
}

fn searches(owner: &str) -> Traversal<OnNodes, ReadOnly> {
    engagement(owner).out(Some(EDGE)).has_label(LABEL)
}

// Recreating the same name and query must invalidate old delete and replay
// requests. Appending history, in contrast, leaves the saved ID unchanged.
#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Definition {
    engagement_id: String,
    name: String,
    generation: String,
    kind: String,
    pin: Value,
    history_limit: u32,
}

impl Definition {
    fn validate(&self) -> Result<()> {
        store::validate_id(&self.name)?;
        Uuid::parse_str(&self.generation).context("invalid saved search generation")?;
        ensure!(self.history_limit <= 20, "history limit must be 0 to 20");
        let pin = &self.pin;
        ensure!(
            pin.get("after").is_none() && pin.get("limit").is_none(),
            "saved searches cannot contain pagination"
        );
        let expected = match self.kind.as_str() {
            "search-across" => {
                serde_json::from_value::<SearchAcross>(pin.clone())
                    .map_err(|e| json_error("saved search", e))?
                    .validate()?;
                "expect_search_id"
            }
            "trace" => {
                serde_json::from_value::<Trace>(pin.clone())
                    .map_err(|e| json_error("saved trace", e))?
                    .validate()?;
                "expect_trace_id"
            }
            _ => bail!("unsupported saved search kind"),
        };
        ensure!(
            pin[expected].as_str().is_some_and(is_digest),
            "invalid saved replay pin"
        );
        Ok(())
    }

    fn read(owner: &str, row: &Value) -> Result<(Self, String)> {
        let text = row["definition"]
            .as_str()
            .context("missing saved search definition")?;
        let id = store::sha256_hex(text.as_bytes());
        ensure!(row["saved_id"] == id, "saved search digest mismatch");
        let Object(data): Object<Self> =
            serde_json::from_str(text).map_err(|e| json_error("saved search definition", e))?;
        ensure!(
            data.engagement_id == owner && row["name"] == data.name,
            "saved search identity mismatch"
        );
        data.validate()?;
        Ok((data, id))
    }

    fn summary(&self, saved_id: &str) -> Value {
        json!({"engagement_id":self.engagement_id, "name":self.name, "kind":self.kind,
               "pin":self.pin, "saved_id":saved_id, "history_limit":self.history_limit})
    }
}

// Keep bounded history in the same node so deletion removes it with the pin.
fn history_digest(saved_id: &str, text: &str) -> String {
    store::sha256_hex(format!("{saved_id}:{text}").as_bytes())
}

fn validate_entry(entry: &Value, name: &str, saved_id: &str) -> Result<()> {
    let pin = &entry["pin"];
    let counts = &entry["counts"];
    ensure!(
        entry.as_object().is_some_and(|o| o.len() == 2
            || (o.len() == 3
                && matches!(
                    entry["start_change"].as_str(),
                    Some("changed" | "unchanged" | "removed")
                )))
            && pin.as_object().is_some_and(|o| o.len() == 4)
            && pin["name"] == name
            && pin["expect_saved_id"] == saved_id
            && pin["expect_diff_id"].as_str().is_some_and(is_digest)
            && counts.as_object().is_some_and(|o| o.len() == 4)
            && ["added", "removed", "changed", "unchanged"]
                .iter()
                .all(|key| counts[*key].is_u64()),
        "invalid saved search history entry"
    );
    let pairs = pin["replace"]
        .as_array()
        .context("missing history replacements")?;
    ensure!(
        (1..=8).contains(&pairs.len()),
        "invalid history replacement count"
    );
    for pair in pairs {
        let (old, new) = pair
            .as_str()
            .and_then(|s| s.split_once('='))
            .context("invalid history replacement")?;
        store::validate_id(old)?;
        store::validate_id(new)?;
    }
    Ok(())
}

async fn find(client: &Client, owner: &str, name: &str) -> Result<Option<Value>> {
    store::validate_id(name)?;
    let read = read_batch()
        .var_as(
            "rows",
            searches(owner).has("name", name).limit(2).values(vec![
                "name",
                "saved_id",
                "definition",
                "history",
                "history_sha256",
            ]),
        )
        .returning(["rows"]);
    let result: Value = client.query(QueryRequest::read(read)).send().await?;
    let rows = result["rows"]
        .as_array()
        .context("invalid saved search query")?;
    let [row] = rows.as_slice() else {
        ensure!(rows.is_empty(), "duplicate saved search name");
        return Ok(None);
    };
    ensure!(row["name"] == name, "saved search name mismatch");
    let (data, id) = Definition::read(owner, row)?;
    let text = row["history"]
        .as_str()
        .context("missing saved search history")?;
    ensure!(
        row["history_sha256"] == history_digest(&id, text),
        "saved search history digest mismatch"
    );
    let history: Vec<Value> =
        serde_json::from_str(text).map_err(|e| json_error("saved search history", e))?;
    ensure!(
        history.len() <= data.history_limit as usize,
        "saved search history exceeds retention"
    );
    for entry in &history {
        validate_entry(entry, name, &id)?;
    }
    let mut result = data.summary(&id);
    result["history"] = Value::Array(history);
    Ok(Some(result))
}

pub(super) async fn get(
    client: &Client,
    owner: &str,
    name: &str,
    expect: Option<&str>,
) -> Result<Value> {
    let result = find(client, owner, name)
        .await?
        .context("saved search not found")?;
    ensure!(
        expect.is_none_or(|id| result["saved_id"] == id),
        "saved search ID mismatch"
    );
    Ok(result)
}

pub(super) async fn list(
    client: &Client,
    owner: &str,
    after: Option<&str>,
    limit: u32,
) -> Result<Value> {
    query::validate_page(after, Some(limit))?;
    let mut page = searches(owner);
    if let Some(name) = after {
        store::validate_id(name)?;
        page = page.where_(Predicate::gt("name", name));
    }
    let limit = limit as usize;
    let read = read_batch()
        .var_as(
            "rows",
            page.order_by("name", Order::Asc)
                .limit(limit + 1)
                .values(vec!["name", "saved_id", "definition"]),
        )
        .returning(["rows"]);
    let result: Value = client.query(QueryRequest::read(read)).send().await?;
    let rows = result["rows"]
        .as_array()
        .context("invalid saved search page")?;
    let mut previous = after.unwrap_or_default();
    let mut items = Vec::new();
    for row in rows {
        let name = row["name"].as_str().context("missing saved search name")?;
        ensure!(name > previous, "duplicate or unordered saved search name");
        previous = name;
        let (data, id) = Definition::read(owner, row)?;
        items.push(data.summary(&id));
    }
    items.truncate(limit);
    let next = (rows.len() > limit).then(|| &items[limit - 1]["name"]);
    Ok(json!({"engagement_id":owner, "searches":items, "next_after":next}))
}

pub(super) async fn save(
    client: &Client,
    owner: &str,
    name: &str,
    kind: &str,
    pin: Value,
    history_limit: u32,
) -> Result<Value> {
    let data = Definition {
        engagement_id: owner.to_owned(),
        name: name.to_owned(),
        generation: Uuid::new_v4().to_string(),
        kind: kind.to_owned(),
        pin,
        history_limit,
    };
    data.validate()?;
    if let Some(mut existing) = find(client, owner, name).await? {
        ensure!(
            existing["kind"] == kind
                && existing["pin"] == data.pin
                && existing["history_limit"] == history_limit,
            "saved search name already exists"
        );
        existing["created"] = json!(false);
        return Ok(existing);
    }
    let text = serde_json::to_string(&data)?;
    let id = store::sha256_hex(text.as_bytes());
    let props = vec![
        ("name", name.to_owned()),
        ("saved_id", id.clone()),
        ("definition", text),
        ("history", "[]".to_owned()),
        ("history_sha256", history_digest(&id, "[]")),
    ];
    let write = write_batch()
        .var_as("search", g().add_n(LABEL, props))
        .var_as(
            "owned",
            engagement(owner)
                .add_e(EDGE, NodeRef::var("search"), Vec::<(&str, &str)>::new())
                .count(),
        )
        .returning(["owned"]);
    let result: Value = client.query(QueryRequest::write(write)).send().await?;
    ensure!(
        result["owned"] == 1,
        "unexpected saved search ownership count"
    );
    let mut answer = data.summary(&id);
    answer["created"] = json!(true);
    answer["history"] = json!([]);
    Ok(answer)
}

pub(super) async fn delete(
    client: &Client,
    owner: &str,
    name: &str,
    expect: &str,
) -> Result<Value> {
    get(client, owner, name, Some(expect)).await?;
    super::subscriptions::ensure_unused(client, owner, expect).await?;
    // Helix drops incident edges and returns an empty stream even on success.
    let write = write_batch()
        .var_as(
            "gone",
            searches(owner)
                .has("name", name)
                .has("saved_id", expect)
                .drop(),
        )
        .returning(Vec::<String>::new());
    let _: Value = client.query(QueryRequest::write(write)).send().await?;
    ensure!(
        find(client, owner, name).await?.is_none(),
        "saved search deletion failed"
    );
    Ok(json!({"engagement_id":owner, "name":name, "saved_id":expect, "deleted":true}))
}

pub(super) async fn remember(
    client: &Client,
    owner: &str,
    name: &str,
    expect: &str,
    entry: Value,
) -> Result<Value> {
    let mut data = get(client, owner, name, Some(expect)).await?;
    let limit = data["history_limit"]
        .as_u64()
        .context("missing history limit")? as usize;
    ensure!(limit > 0, "saved search history is disabled");
    validate_entry(&entry, name, expect)?;
    let history = data["history"]
        .as_array_mut()
        .context("missing saved search history")?;
    if history.last() == Some(&entry) {
        return Ok(data);
    }
    if history.len() == limit {
        history.remove(0);
    }
    history.push(entry);
    let text = serde_json::to_string(history)?;
    let digest = history_digest(expect, &text);
    let write = write_batch()
        .var_as(
            "updated",
            searches(owner)
                .has("name", name)
                .has("saved_id", expect)
                .set_property("history", text)
                .set_property("history_sha256", digest)
                .count(),
        )
        .returning(["updated"]);
    let result: Value = client.query(QueryRequest::write(write)).send().await?;
    ensure!(
        result["updated"] == 1,
        "unexpected saved search update count"
    );
    Ok(data)
}
