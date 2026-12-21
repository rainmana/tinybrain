//! An index block and its checkpoint are one Helix write. The original
//! acquisition owns the blocks. Only the final write publishes its parser.
use super::{MAX_RECORD, MAX_ROWS, Plan};
use crate::{artifacts, migration::files::is_digest, store};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use serde_json::Value;
use std::collections::BTreeMap;

pub(super) const BATCH: usize = 512;
const LABEL: &str = "DatasetBlockV1";
const EDGE: &str = "HAS_DATASET_BLOCK";
const PAGE: usize = 8;

// (ID, offset, length, SHA-256) tuples keep the encoded Helix properties small.
pub(super) type Entry = (String, u64, usize, String);

pub(super) struct Index {
    pub(super) rows: BTreeMap<String, (u64, usize, String)>,
    pub(super) end: u64,
    chain: String,
}

fn original(owner: &str, id: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
        .out(Some(artifacts::EDGE))
        .has_label(artifacts::LABEL)
        .has("key", id)
}

impl Index {
    pub(super) fn empty() -> Self {
        Self {
            rows: BTreeMap::new(),
            end: 0,
            chain: String::new(),
        }
    }

    pub(super) fn push(&mut self, entry: Entry, size: u64) -> Result<()> {
        let (id, start, len, hash) = entry;
        let n = self.rows.len() + 1;
        ensure!(n <= MAX_ROWS, "feed exceeds {MAX_ROWS} rows");
        ensure!(
            start >= self.end
                && start <= size
                && (1..=MAX_RECORD).contains(&len)
                && len as u64 <= size - start
                && is_digest(&hash)
                && super::super::catalog::valid_id(&id),
            "invalid feed index entry {n}"
        );
        self.end = start + len as u64;
        ensure!(
            self.rows.insert(id, (start, len, hash)).is_none(),
            "duplicate ID at record {n}"
        );
        Ok(())
    }

    fn advance(&mut self, encoded: &str) {
        self.chain = store::sha256_hex(format!("{}{encoded}", self.chain).as_bytes());
    }

    pub(super) async fn load(client: &Client, receipt: &Value, plan: &Plan) -> Result<Self> {
        let owner = receipt["engagement_id"].as_str().context("missing owner")?;
        let id = receipt["artifact_id"].as_str().context("missing ID")?;
        let size = receipt["bytes"].as_u64().context("missing length")?;
        let mut index = Self::empty();
        // Bind the first block to this acquisition, including the parser
        // version and the source digest. Later blocks extend that chain.
        index.chain = store::sha256_hex(&serde_json::to_vec(&(
            owner,
            id,
            &receipt["sha256"],
            &receipt["feed_plan"],
        ))?);
        let mut after = String::new();
        loop {
            let mut blocks = original(owner, id).out(Some(EDGE)).has_label(LABEL);
            if !after.is_empty() {
                blocks = blocks.where_(Predicate::gt("first", after.as_str()));
            }
            let read = read_batch()
                .var_as(
                    "blocks",
                    blocks
                        .order_by("first", Order::Asc)
                        .limit(PAGE + 1)
                        .values(vec!["first", "entries"]),
                )
                .returning(["blocks"]);
            let result: Value = client.query(QueryRequest::read(read)).send().await?;
            let rows = result["blocks"]
                .as_array()
                .context("missing dataset blocks")?;
            if rows.len() > PAGE {
                ensure!(
                    rows[PAGE - 1]["first"] != rows[PAGE]["first"],
                    "duplicate feed block"
                );
            }
            for block in rows.iter().take(PAGE) {
                after = format!("{:08}", index.rows.len());
                ensure!(block["first"] == after, "missing or unordered feed block");
                let text = block["entries"].as_str().context("missing index data")?;
                let entries: Vec<Entry> = serde_json::from_str(text)?;
                ensure!(
                    (1..=BATCH).contains(&entries.len()),
                    "invalid feed block size"
                );
                for entry in entries {
                    if plan.parser == super::JSONL {
                        ensure!(
                            entry.1 == index.end && entry.2 <= super::MAX_LINE,
                            "invalid JSONL checkpoint"
                        );
                    }
                    index.push(entry, size)?;
                }
                index.advance(text);
            }
            if rows.len() <= PAGE {
                break;
            }
        }
        let checkpoint = receipt.get("feed_checkpoint").and_then(Value::as_str);
        ensure!(
            if index.rows.is_empty() {
                checkpoint.is_none()
            } else {
                checkpoint == Some(index.chain.as_str())
            },
            "feed checkpoint mismatch"
        );
        Ok(index)
    }

    pub(super) async fn append(
        &mut self,
        client: &Client,
        owner: &str,
        id: &str,
        entries: &[Entry],
    ) -> Result<()> {
        let first = format!("{:08}", self.rows.len() - entries.len());
        let encoded = serde_json::to_string(entries)?;
        self.advance(&encoded);
        let write = write_batch()
            .var_as("source", original(owner, id))
            .var_as(
                "part",
                g().add_n(LABEL, vec![("first", first), ("entries", encoded)]),
            )
            .var_as(
                "saved",
                g().n(NodeRef::var("source"))
                    .set_property("feed_checkpoint", self.chain.as_str())
                    .add_e(EDGE, NodeRef::var("part"), Vec::<(&str, &str)>::new())
                    .count(),
            )
            .returning(["saved"]);
        let result: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(result["saved"] == 1, "unexpected feed checkpoint count");
        Ok(())
    }

    pub(super) async fn publish(
        &self,
        client: &Client,
        owner: &str,
        id: &str,
        plan: &Plan,
    ) -> Result<Value> {
        let mut meta = plan.meta.clone();
        meta.count = self.rows.len();
        let write = write_batch()
            .var_as("source", original(owner, id))
            .var_as(
                "published",
                g().n(NodeRef::var("source"))
                    .set_property("dataset_parser", plan.parser.as_str())
                    .set_property("dataset_meta", serde_json::to_string(&meta)?)
                    .count(),
            )
            .returning(["published"]);
        let result: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(
            result["published"] == 1,
            "unexpected feed publication count"
        );
        artifacts::record(client, owner, id)
            .await?
            .context("missing published feed")
    }
}
