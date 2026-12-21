//! Account for changes not represented by the replacement annual files.
//! The old set remains queryable by ID, including changes for a future year.
use super::{Manifest, lookup::timestamp, open_member};
use crate::datasets::feed;
use anyhow::{Context, Result};
use helix_db::Client;
use serde::{Deserialize, Serialize};
use std::{cmp::Ordering, collections::BTreeMap, path::Path};
use time::OffsetDateTime;

#[derive(Default, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Unreconciled {
    missing: usize,
    older: usize,
    conflicting: usize,
}

struct Latest {
    at: OffsetDateTime,
    hash: String,
    tied: bool,
}

#[derive(Default)]
pub(super) struct Review {
    changes: BTreeMap<String, Latest>,
    result: Unreconciled,
}

impl Review {
    pub(super) async fn load(
        root: &Path,
        client: &Client,
        owner: &str,
        prior: &Manifest,
    ) -> Result<Self> {
        let mut review = Self::default();
        for member in prior.modified.iter().rev() {
            let mut data = open_member(root, client, owner, member, true).await?;
            for (id, entry) in data.entries {
                let hash = &entry.2;
                if review
                    .changes
                    .get(&id)
                    .is_some_and(|existing| existing.hash == *hash)
                {
                    continue;
                }
                let record = data.reader.read(&id, &entry)?;
                let at = timestamp(
                    record["last_modified"]
                        .as_str()
                        .context("missing change time")?,
                )?;
                review.observe(id, at, entry.2);
            }
        }
        Ok(review)
    }

    fn observe(&mut self, id: String, at: OffsetDateTime, hash: String) {
        if let Some(old) = self.changes.get_mut(&id) {
            match at.cmp(&old.at) {
                Ordering::Less => return,
                Ordering::Equal => {
                    old.tied |= hash != old.hash;
                    return;
                }
                Ordering::Greater => {}
            }
        }
        self.changes.insert(
            id,
            Latest {
                at,
                hash,
                tied: false,
            },
        );
    }

    pub(super) fn compare(&mut self, data: &mut feed::Published) -> Result<()> {
        for (id, entry) in &data.entries {
            let Some(change) = self.changes.remove(id) else {
                continue;
            };
            if change.hash == entry.2 && !change.tied {
                continue;
            }
            let record = data.reader.read(id, entry)?;
            let at = timestamp(
                record["last_modified"]
                    .as_str()
                    .context("missing annual record time")?,
            )?;
            match at.cmp(&change.at) {
                Ordering::Less => self.result.older += 1,
                Ordering::Equal => self.result.conflicting += 1,
                Ordering::Greater => {}
            }
        }
        Ok(())
    }

    pub(super) fn finish(mut self) -> Unreconciled {
        self.result.missing = self.changes.len();
        self.result
    }
}
