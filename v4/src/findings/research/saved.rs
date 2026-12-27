//! Immutable, engagement-owned research baselines. Capture and comparison
//! each hold one store lock across all search pages.
use super::{Kind, Query, Search, Verify, is_digest, links, owner_node, subjects};
use crate::store;
use anyhow::{Context, Result, ensure};
use clap::Args;
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};

const LABEL: &str = "ResearchSearchV1";
const EDGE: &str = "HAS_RESEARCH_SEARCH";
const FORMAT: &str = "tinybrain.research.saved.v1";
const DIFF: &str = "tinybrain.research.diff.v1";
// Bound the immutable graph value, including 128-byte IDs. Never publish a prefix.
const MAX_MATCHES: usize = 2048;
const FIELDS: [&str; 3] = ["name", "saved_id", "record"];

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Save {
    /// Stable name in this engagement. Use a new name for a later snapshot.
    #[arg(long, allow_hyphen_values = true)]
    name: String,
    #[command(flatten)]
    #[serde(flatten)]
    query: Query,
}

#[derive(Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Read {
    /// Name returned at save time.
    name: String,
    /// Independently retained saved_id.
    #[arg(long)]
    expect_saved_id: Option<String>,
    /// Continue the same saved set or comparison.
    #[arg(long)]
    after: Option<String>,
    /// Number of references or changes per page (1–100, default 20).
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<usize>,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Baseline {
    format: String,
    engagement_id: String,
    name: String,
    query: Query,
    saved_unix_ms: u64,
    scanned: usize,
    results: Vec<Verify>,
}

fn searches(owner: &str) -> Traversal<OnNodes, ReadOnly> {
    owner_node(owner).out(Some(EDGE)).has_label(LABEL)
}

fn key(pin: &Verify) -> (Kind, &str) {
    (pin.target, &pin.id)
}

fn validate_results(query: &Query, results: &[Verify], scanned: usize) -> Result<()> {
    ensure!(
        results.len() <= MAX_MATCHES && results.len() <= scanned,
        "invalid saved research result count"
    );
    let search = Search {
        query: query.clone(),
        ..Search::default()
    };
    let mut last = None;
    for pin in results {
        pin.validate()?;
        ensure!(
            search.includes(pin.target) && last.is_none_or(|prev| prev < key(pin)),
            "unexpected, duplicate or unordered research reference"
        );
        last = Some(key(pin));
    }
    Ok(())
}

// Use the live search's evidence checks even when the first pages are empty.
// Retain only the references. Claims, notes and original bytes stay in place.
async fn capture(
    root: &Path,
    client: &Client,
    owner: &str,
    query: &Query,
) -> Result<(usize, Vec<Verify>)> {
    let mut search = Search {
        query: query.clone(),
        after: None,
        limit: Some(20),
    };
    let mut scanned = 0;
    let mut results = Vec::new();
    loop {
        let (count, rows, next) = Box::pin(search.page(root, client, owner)).await?;
        scanned += count;
        ensure!(
            results.len() + rows.len() <= MAX_MATCHES,
            "research search exceeds {MAX_MATCHES} matches, narrow the filters"
        );
        for mut row in rows {
            results.push(serde_json::from_value(row["research"].take())?);
        }
        if next.is_none() {
            break;
        }
        ensure!(
            count > 0 && next != search.after,
            "research search did not advance"
        );
        search.after = next;
    }
    validate_results(query, &results, scanned)?;
    Ok((scanned, results))
}

impl Baseline {
    fn decode(row: &Value, owner: &str) -> Result<(Self, String)> {
        let text = row["record"]
            .as_str()
            .context("missing saved research search")?;
        let id = store::sha256_hex(text.as_bytes());
        let saved: Self = serde_json::from_str(text)?;
        ensure!(
            row["saved_id"] == id
                && row["name"] == saved.name
                && saved.format == FORMAT
                && saved.engagement_id == owner
                && serde_json::to_string(&saved)? == text,
            "saved research search integrity mismatch"
        );
        store::validate_id(&saved.name)?;
        saved.query.validate()?;
        validate_results(&saved.query, &saved.results, saved.scanned)?;
        Ok((saved, id))
    }

    fn summary(&self, id: &str) -> Value {
        json!({"format":FORMAT,"engagement_id":self.engagement_id,"name":self.name,
            "saved_id":id,"saved_unix_ms":self.saved_unix_ms,"filters":self.query,
            "scanned":self.scanned,"matched":self.results.len()})
    }
}

async fn find(client: &Client, owner: &str, name: &str) -> Result<Option<(Baseline, String)>> {
    let read = read_batch()
        .var_as(
            "rows",
            searches(owner)
                .has("name", name)
                .limit(2)
                .values(FIELDS.to_vec()),
        )
        .returning(["rows"]);
    let value: Value = client.query(QueryRequest::read(read)).send().await?;
    let rows = value["rows"]
        .as_array()
        .context("invalid saved research lookup")?;
    let [row] = rows.as_slice() else {
        ensure!(rows.is_empty(), "duplicate saved research search name");
        return Ok(None);
    };
    ensure!(row["name"] == name, "saved research search name mismatch");
    Ok(Some(Baseline::decode(row, owner)?))
}

pub(super) async fn list(client: &Client, owner: &str, page: subjects::Page) -> Result<Value> {
    let read = read_batch()
        .var_as(
            "rows",
            subjects::ordered(searches(owner), "name", &page).values(FIELDS.to_vec()),
        )
        .returning(["rows"]);
    let value: Value = client.query(QueryRequest::read(read)).send().await?;
    let rows = value["rows"]
        .as_array()
        .context("invalid saved research page")?;
    summaries(owner, page, rows)
}

fn summaries(owner: &str, page: subjects::Page, rows: &[Value]) -> Result<Value> {
    let mut previous = page.after.unwrap_or_default();
    let mut items = Vec::new();
    // Check even the extra row. A duplicate crossing the page boundary would
    // otherwise be skipped by the next page's strictly-greater predicate.
    for row in rows {
        let (baseline, id) = Baseline::decode(row, owner)?;
        ensure!(
            baseline.name > previous,
            "duplicate or unordered saved research search"
        );
        items.push(baseline.summary(&id));
        previous = baseline.name;
    }
    let limit = page.limit as usize;
    items.truncate(limit);
    let next_after = (rows.len() > limit).then(|| &items[limit - 1]["name"]);
    Ok(json!({"engagement_id":owner,"searches":items,"next_after":next_after}))
}

impl Save {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.name)?;
        self.query.validate()
    }

    pub(super) async fn save(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        if let Some((baseline, id)) = find(client, owner, &self.name).await? {
            ensure!(
                self.query == baseline.query,
                "saved research search name already exists with different filters"
            );
            let mut answer = baseline.summary(&id);
            answer["created"] = json!(false);
            return Ok(answer);
        }
        let (scanned, results) = capture(root, client, owner, &self.query).await?;
        let baseline = Baseline {
            format: FORMAT.into(),
            engagement_id: owner.into(),
            name: self.name,
            query: self.query,
            saved_unix_ms: SystemTime::now()
                .duration_since(UNIX_EPOCH)?
                .as_millis()
                .try_into()?,
            scanned,
            results,
        };
        let record = serde_json::to_string(&baseline)?;
        let id = store::sha256_hex(record.as_bytes());
        let props = vec![
            ("name", baseline.name.clone()),
            ("saved_id", id.clone()),
            ("record", record),
        ];
        let write = write_batch()
            .var_as("search", g().add_n(LABEL, props))
            .var_as(
                "owned",
                owner_node(owner)
                    .add_e(EDGE, NodeRef::var("search"), Vec::<(&str, &str)>::new())
                    .count(),
            )
            .returning(["owned"]);
        let result: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(
            result["owned"] == 1,
            "unexpected saved research ownership count"
        );
        let mut answer = baseline.summary(&id);
        answer["created"] = json!(true);
        Ok(answer)
    }
}

// Missing from the query does not mean deleted. Recheck every old pin that
// live search did not already verify, including those excluded by a new role.
async fn changes(
    root: &Path,
    client: &Client,
    owner: &str,
    saved: &[Verify],
    current: &[Verify],
) -> Result<(Value, Vec<Value>)> {
    let mut pairs = BTreeMap::new();
    for pin in saved {
        pairs.insert(key(pin), (Some(pin), None));
    }
    for pin in current {
        pairs.entry(key(pin)).or_default().1 = Some(pin);
    }
    let (mut added, mut removed, mut changed, mut unchanged) = (0, 0, 0, 0);
    let mut rows = Vec::new();
    for ((kind, id), (before, after)) in pairs {
        if before == after {
            unchanged += 1;
            continue;
        }
        if let Some(previous) = before {
            Box::pin(previous.check(root, client, owner)).await?;
        }
        let change = if before.is_none() {
            added += 1;
            "added"
        } else if after.is_none() {
            removed += 1;
            "removed"
        } else {
            changed += 1;
            "changed"
        };
        rows.push(json!({"change":change,"kind":kind,"id":id,"before":before,"after":after}));
    }
    Ok((
        json!({"added":added,"removed":removed,"changed":changed,"unchanged":unchanged}),
        rows,
    ))
}

impl Read {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.name)?;
        ensure!(
            self.expect_saved_id.as_deref().is_none_or(is_digest),
            "invalid expected saved research ID"
        );
        ensure!(
            self.limit.is_none_or(|n| (1..=100).contains(&n)),
            "saved research limit must be 1 to 100"
        );
        ensure!(
            self.after.as_ref().is_none_or(|s| s.len() <= 80),
            "invalid saved research cursor"
        );
        Ok(())
    }

    async fn load(&self, client: &Client, owner: &str) -> Result<(Baseline, String)> {
        let (saved, id) = find(client, owner, &self.name)
            .await?
            .context("saved research search not found")?;
        ensure!(
            self.expect_saved_id
                .as_ref()
                .is_none_or(|expected| expected == &id),
            "saved research ID mismatch"
        );
        Ok((saved, id))
    }

    fn window(&self, scope: &str, len: usize) -> Result<(std::ops::Range<usize>, Option<String>)> {
        let token = |n: usize| {
            format!(
                "{n}:{}",
                store::sha256_hex(format!("{scope}:{n}").as_bytes())
            )
        };
        let start = if let Some(cursor) = &self.after {
            let error = "invalid saved research cursor";
            let (index, _) = cursor.split_once(':').context(error)?;
            let offset = index.parse::<usize>().context(error)?;
            ensure!(
                offset > 0 && offset < len && token(offset) == *cursor,
                "saved research cursor does not match, restart the comparison"
            );
            offset
        } else {
            0
        };
        let end = (start + self.limit.unwrap_or(20)).min(len);
        Ok((start..end, (end < len).then(|| token(end))))
    }

    pub(super) async fn show(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let (saved, id) = self.load(client, owner).await?;
        let (window, next) = self.window(&id, saved.results.len())?;
        let page = &saved.results[window];
        for pin in page {
            Box::pin(pin.check(root, client, owner)).await?;
        }
        let mut answer = saved.summary(&id);
        answer["results"] = json!(page);
        answer["next_after"] = json!(next);
        Ok(answer)
    }

    pub(super) async fn diff(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let (saved, id) = self.load(client, owner).await?;
        let (scanned, current) = capture(root, client, owner, &saved.query).await?;
        let comparison =
            links::digest_document(json!({"format":DIFF,"saved_id":id,"results":current}))?;
        let (counts, rows) = changes(root, client, owner, &saved.results, &current).await?;
        let (window, next) = self.window(&comparison, rows.len())?;
        Ok(
            json!({"format":DIFF,"engagement_id":owner,"name":self.name,"saved_id":id,
            "comparison_id":comparison,"filters":saved.query,"saved_unix_ms":saved.saved_unix_ms,
            "baseline_matches":saved.results.len(),"current_matches":current.len(),"scanned":scanned,
            "counts":counts,"changes":&rows[window],"next_after":next}),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pin(id: &str) -> Verify {
        Verify {
            target: Kind::Finding,
            id: id.into(),
            revision: Some(1),
            sha256: "a".repeat(64),
        }
    }

    #[test]
    fn baseline_rejects_invalid_membership_or_partial_sets() {
        let query = Query::default();
        assert!(validate_results(&query, &[pin("a"), pin("a")], 2).is_err());
        assert!(validate_results(&query, &[pin("b"), pin("a")], 2).is_err());
        assert!(validate_results(&query, &[pin("a")], 0).is_err());
        let mut observations = query.clone();
        observations.kind = Some(Kind::Observation);
        assert!(validate_results(&observations, &[pin("a")], 1).is_err());
        let mut results: Vec<_> = (0..MAX_MATCHES)
            .map(|i| pin(&format!("item-{i:05}")))
            .collect();
        assert!(validate_results(&query, &results, results.len()).is_ok());
        results.push(pin("last"));
        assert!(validate_results(&query, &results, results.len()).is_err());
    }

    #[test]
    fn saved_record_is_bound_to_owner_name_and_exact_contents() -> Result<()> {
        let baseline = Baseline {
            format: FORMAT.into(),
            engagement_id: "local".into(),
            name: "review".into(),
            query: Query::default(),
            saved_unix_ms: 1,
            scanned: 2,
            results: vec![pin("item")],
        };
        let record = serde_json::to_string(&baseline)?;
        let id = store::sha256_hex(record.as_bytes());
        let mut row = json!({"name":"review","saved_id":id,"record":record});
        assert!(Baseline::decode(&row, "local").is_ok());
        let page = subjects::Page {
            after: None,
            limit: 1,
        };
        assert!(summaries("local", page, &[row.clone(), row.clone()]).is_err());
        assert!(Baseline::decode(&row, "other").is_err());
        row["name"] = json!("swapped");
        assert!(Baseline::decode(&row, "local").is_err());
        row["name"] = json!("review");
        row["record"] = json!(record.replace("item", "other"));
        assert!(Baseline::decode(&row, "local").is_err());
        Ok(())
    }

    #[test]
    fn pagination_binds_result_set_and_position() -> Result<()> {
        let mut read: Read = serde_json::from_value(json!({"name":"x","limit":1}))?;
        let (_, token) = read.window("one", 4)?;
        read.after = token;
        read.limit = Some(3);
        assert_eq!(read.window("one", 4)?, (1..4, None));
        assert!(read.window("two", 4).is_err());
        read.after = read.after.map(|s| s.replacen("1:", "2:", 1));
        assert!(read.window("one", 4).is_err());
        Ok(())
    }

    #[test]
    fn save_does_not_accept_page_controls_or_scope_overrides() {
        for key in ["after", "limit", "data_dir", "engagement_id"] {
            let mut input = json!({"name":"review"});
            input[key] = json!("extra");
            assert!(serde_json::from_value::<Save>(input).is_err());
        }
    }
}
