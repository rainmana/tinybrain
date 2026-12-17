//! Immutable inline originals. A request holds one engagement lock and
//! submits at most one Helix write, including all new evidence links.
use super::{MAX_INLINE, retrieve, sha256_hex, validate_id, validate_source};
use anyhow::{Context, Result, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{collections::HashSet, time::SystemTime};

pub(crate) const MAX_REQUEST: usize = 2 * 1024 * 1024;
pub(super) const MAX_ITEMS: usize = 32;

#[derive(Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Put {
    id: String,
    source: String,
    /// Standard base64 encoding of up to 1 MiB of original bytes.
    content_base64: String,
}

#[derive(Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Batch {
    /// Unique IDs, with at most 1 MiB of original bytes across the entire request.
    #[schemars(length(min = 1, max = 32))]
    observations: Vec<Put>,
}

struct Item {
    id: String,
    source: String,
    bytes: Vec<u8>,
}

pub(crate) struct Request {
    items: Vec<Item>,
    batch: bool,
}

impl Put {
    fn decode(self) -> Result<Item> {
        ensure!(
            self.content_base64.len() <= MAX_INLINE.div_ceil(3) * 4,
            "encoded artifact too large"
        );
        let bytes = STANDARD
            .decode(self.content_base64)
            .context("invalid base64")?;
        Ok(Item {
            id: self.id,
            source: self.source,
            bytes,
        })
    }

    pub(crate) fn single(self) -> Result<Request> {
        Ok(Request {
            items: vec![self.decode()?],
            batch: false,
        })
    }
}

impl Batch {
    pub(crate) fn decode(self) -> Result<Request> {
        ensure!(
            (1..=MAX_ITEMS).contains(&self.observations.len()),
            "expected 1 to {MAX_ITEMS} observations"
        );
        let items = self
            .observations
            .into_iter()
            .map(Put::decode)
            .collect::<Result<_>>()?;
        Ok(Request { items, batch: true })
    }
}

impl Item {
    async fn existing(&self, client: &Client) -> Result<Option<String>> {
        let Some(original) = retrieve(client, &self.id).await? else {
            return Ok(None);
        };
        ensure!(
            original.bytes == self.bytes && original.source == self.source,
            "observation ID already refers to different evidence or source"
        );
        Ok(Some(original.sha256))
    }

    fn receipt(&self, owner: &str, digest: &str, created: bool) -> Value {
        json!({
            "engagement_id":owner, "observation_id":self.id, "source":self.source,
            "sha256":digest, "bytes":self.bytes.len(), "created":created
        })
    }
}

impl Request {
    pub(crate) fn single(id: String, source: String, bytes: Vec<u8>) -> Self {
        Self {
            items: vec![Item { id, source, bytes }],
            batch: false,
        }
    }

    pub(super) fn validate(&self) -> Result<()> {
        let mut seen = HashSet::new();
        let mut remaining = MAX_INLINE;
        for item in &self.items {
            validate_id(&item.id)?;
            validate_source(&item.source)?;
            ensure!(seen.insert(&item.id), "duplicate observation ID in batch");
            ensure!(
                item.bytes.len() <= MAX_INLINE,
                "artifact exceeds 1 MiB inline limit"
            );
            remaining = remaining
                .checked_sub(item.bytes.len())
                .context("batch exceeds 1 MiB inline limit")?;
        }
        Ok(())
    }

    fn response(&self, owner: &str, receipts: Vec<Value>) -> Result<Vec<u8>> {
        if self.batch {
            Ok(serde_json::to_vec(
                &json!({"engagement_id":owner, "observations":receipts}),
            )?)
        } else {
            Ok(serde_json::to_vec(&receipts[0])?)
        }
    }

    /// A missing item requires rechecking the entire request with a writer.
    pub(super) async fn retry(&self, reader: &Client, owner: &str) -> Result<Option<Vec<u8>>> {
        let mut receipts = Vec::new();
        for item in &self.items {
            let Some(digest) = item.existing(reader).await? else {
                return Ok(None);
            };
            receipts.push(item.receipt(owner, &digest, false));
        }
        self.response(owner, receipts).map(Some)
    }

    pub(super) async fn write(&self, client: &Client, owner: &str) -> Result<Vec<u8>> {
        let mut receipts = Vec::new();
        let mut write = write_batch();
        let mut expected = serde_json::Map::new();
        let time = SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)?
            .as_millis()
            .to_string();
        for (index, item) in self.items.iter().enumerate() {
            if let Some(digest) = item.existing(client).await? {
                receipts.push(item.receipt(owner, &digest, false));
                continue;
            }
            let digest = sha256_hex(&item.bytes);
            let encoded = STANDARD.encode(&item.bytes);
            let size = item.bytes.len().to_string();
            let mut fields = vec![
                ("key", item.id.as_str()),
                ("source", item.source.as_str()),
                ("ingested_unix_ms", time.as_str()),
            ];
            if let Ok(text) = std::str::from_utf8(&item.bytes) {
                fields.push(("text", text));
            }
            // Use request positions, never user-supplied IDs, for DSL variables.
            let obs = format!("obs_{index}");
            let artifact = format!("artifact_{index}");
            let links = format!("links_{index}");
            write = write
                .var_as(&obs, g().add_n("Observation", fields))
                .var_as(
                    &artifact,
                    g().add_n(
                        "Artifact",
                        vec![
                            ("sha256", digest.as_str()),
                            ("size", size.as_str()),
                            ("base64", encoded.as_str()),
                        ],
                    ),
                )
                .var_as(
                    &links,
                    g().n(NodeRef::var(&obs))
                        .add_e(
                            "CAPTURED_AS",
                            NodeRef::var(&artifact),
                            Vec::<(&str, &str)>::new(),
                        )
                        .count(),
                );
            expected.insert(links, json!(1));
            receipts.push(item.receipt(owner, &digest, true));
        }

        // A late conflict drops the unsent batch. Never split it across commits.
        if !expected.is_empty() {
            let query = QueryRequest::write(write.returning(expected.keys().cloned()));
            let result: Value = client.query(query).send().await?;
            ensure!(
                result == Value::Object(expected),
                "unexpected evidence write result; verify observation before retrying"
            );
        }
        self.response(owner, receipts)
    }
}
