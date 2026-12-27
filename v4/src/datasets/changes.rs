//! Merge aligned result sets in key order. Count all differences, retaining
//! only page keys so the caller can load just that page's cited evidence.
use super::selection;
use anyhow::{Result, ensure};
use serde::Serialize;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    borrow::Cow,
    cmp::Ordering,
    collections::{BTreeMap, BTreeSet},
};

/// Usually only the returned page needs evidence. Impact analysis also
/// visits all changed keys, without rendering any of their rows or edges.
pub(super) enum Page<'a, 'index> {
    Window {
        offset: usize,
        limit: usize,
    },
    Collect(&'a mut Identities<'index>),
    /// Reproduce only the cited changes, in their original comparison order.
    Selected(&'a BTreeSet<usize>),
}

impl<'a, 'index> Page<'a, 'index> {
    pub(super) fn new(offset: usize, limit: usize) -> Self {
        Self::Window { offset, limit }
    }

    pub(super) fn collect(identities: &'a mut Identities<'index>) -> Self {
        Self::Collect(identities)
    }
}

#[derive(Clone, Copy, Serialize)]
#[serde(rename_all = "lowercase")]
pub(super) enum Side {
    Before,
    After,
}

#[derive(Clone, Copy, Serialize)]
#[serde(rename_all = "lowercase")]
pub(super) enum Role {
    Record,
    Start,
    Claim,
    Source,
    Target,
}

/// Where to find a verified record when replaying the cited change.
#[derive(Clone, Copy)]
pub(super) struct Witness {
    pub side: Side,
    pub role: Role,
    pub direct: bool,
}

#[derive(Clone, Copy)]
struct Position {
    change: &'static str,
    ordinal: usize,
    witness: Option<Witness>,
}

impl Position {
    fn replay(self, item: &str) -> Value {
        let mut pin = json!({"item_id":item, "limit":1});
        if self.ordinal > 0 {
            pin["after"] = json!(selection::token(item, self.ordinal));
        }
        let mut result = json!({"change":self.change, "pin":pin});
        if let Some(w) = self.witness {
            result["side"] = json!(w.side);
            result["role"] = json!(w.role);
            result["direct"] = json!(w.direct);
        }
        result
    }
}

struct Example {
    kind: &'static str,
    id: String,
    snapshot_id: Option<String>,
    earlier: Position,
    current: Position,
}

/// Retain one compact index of the current changes. Each older comparison
/// borrows it and keeps three replay pairs. Cross-query comparisons also
/// track matched digests because one record can occur on many trace edges.
#[derive(Default)]
pub(super) struct Identities<'a> {
    index: Cow<'a, BTreeMap<[u8; 32], Position>>,
    pub(super) across_queries: bool,
    matched: BTreeSet<[u8; 32]>,
    pub(super) overlap_count: usize,
    examples: Vec<Example>,
}

impl Identities<'_> {
    pub(super) fn new(across_queries: bool) -> Self {
        Self {
            across_queries,
            ..Default::default()
        }
    }

    pub(super) fn intersect(&self) -> Identities<'_> {
        Identities {
            index: Cow::Borrowed(&self.index),
            across_queries: self.across_queries,
            ..Default::default()
        }
    }

    pub(super) fn record(
        &mut self,
        key: &impl serde::Serialize,
        kind: &'static str,
        id: &str,
        change: &'static str,
        ordinal: usize,
    ) -> Result<()> {
        self.remember(
            key,
            kind,
            id,
            None,
            Position {
                change,
                ordinal,
                witness: None,
            },
        )
    }

    /// A local acquisition and exact row ID identify the same evidence
    /// regardless of the query's slot order or how a trace reached it.
    pub(super) fn shared(
        &mut self,
        snapshot: &str,
        id: &str,
        change: &'static str,
        ordinal: usize,
        witness: Witness,
    ) -> Result<()> {
        self.remember(
            &("snapshot-record", snapshot, id),
            "shared_record",
            id,
            Some(snapshot),
            Position {
                change,
                ordinal,
                witness: Some(witness),
            },
        )
    }

    fn remember(
        &mut self,
        key: &impl Serialize,
        kind: &'static str,
        id: &str,
        snapshot: Option<&str>,
        position: Position,
    ) -> Result<()> {
        let digest: [u8; 32] = Sha256::digest(serde_json::to_vec(key)?).into();
        match &mut self.index {
            Cow::Owned(index) if self.across_queries => {
                // Within one query the same snapshot has a single slot.
                // Its row fingerprint comparison is identical on every
                // incident edge. Keep the start or first edge in diff order.
                index.entry(digest).or_insert(position);
            }
            Cow::Owned(index) => {
                ensure!(
                    index.insert(digest, position).is_none(),
                    "duplicate change identity"
                );
            }
            Cow::Borrowed(index) => {
                let Some(&current) = index.get(&digest) else {
                    return Ok(());
                };
                if let (Some(a), Some(b)) = (position.witness, current.witness) {
                    // Two changes merely pointing at a common, unchanged
                    // endpoint are insufficient to suggest a review.
                    if !(a.direct || b.direct) || !self.matched.insert(digest) {
                        return Ok(());
                    }
                }
                self.overlap_count += 1;
                if self.examples.len() < 3 {
                    self.examples.push(Example {
                        kind,
                        id: id.to_owned(),
                        snapshot_id: snapshot.map(str::to_owned),
                        earlier: position,
                        current,
                    });
                }
            }
        }
        Ok(())
    }

    pub(super) fn examples(&self, earlier: &str, current: &str) -> Vec<Value> {
        self.examples
            .iter()
            .map(|e| {
                let mut result = json!({
                    "kind":e.kind, "id":e.id,
                    "earlier":e.earlier.replay(earlier), "current":e.current.replay(current)
                });
                if let Some(snapshot) = &e.snapshot_id {
                    result["snapshot_id"] = json!(snapshot);
                }
                result
            })
            .collect()
    }
}

type Results<K> = (Value, Vec<(K, &'static str)>);

pub(super) fn page<K: Ord + Clone, V: PartialEq>(
    before: &BTreeMap<K, V>,
    after: &BTreeMap<K, V>,
    mut window: Page<'_, '_>,
    mut visit: impl FnMut(&mut Identities<'_>, &K, &'static str, usize) -> Result<()>,
) -> Result<Results<K>> {
    let (mut left, mut right) = (before.iter().peekable(), after.iter().peekable());
    let (mut added, mut removed, mut changed, mut unchanged) = (0, 0, 0, 0usize);
    let mut keys = Vec::new();
    loop {
        let order = match (left.peek(), right.peek()) {
            (Some((l, _)), Some((r, _))) => l.cmp(r),
            (Some(_), None) => Ordering::Less,
            (None, Some(_)) => Ordering::Greater,
            (None, None) => break,
        };
        let (key, kind) = match order {
            Ordering::Less => {
                removed += 1;
                (left.next().unwrap().0, "removed")
            }
            Ordering::Greater => {
                added += 1;
                (right.next().unwrap().0, "added")
            }
            Ordering::Equal => {
                let (key, value) = left.next().unwrap();
                if value == right.next().unwrap().1 {
                    unchanged += 1;
                    continue;
                }
                changed += 1;
                (key, "changed")
            }
        };
        let ordinal = added + removed + changed - 1;
        let render = match &mut window {
            Page::Window { offset, limit } => ordinal >= *offset && keys.len() < *limit,
            Page::Selected(ordinals) => ordinals.contains(&ordinal),
            Page::Collect(index) => {
                visit(index, key, kind, ordinal)?;
                false
            }
        };
        if render {
            keys.push((key.clone(), kind));
        }
    }
    match window {
        Page::Window { offset, .. } => ensure!(
            offset == 0 || !keys.is_empty(),
            "comparison cursor beyond last change"
        ),
        Page::Selected(ordinals) => ensure!(
            keys.len() == ordinals.len(),
            "missing cited comparison change"
        ),
        Page::Collect(_) => {}
    }
    let counts = json!({"added":added,"removed":removed,"changed":changed,"unchanged":unchanged});
    Ok((counts, keys))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn page_skips_equal_keys_and_keeps_complete_counts() -> Result<()> {
        let before = BTreeMap::from([(1, 0), (2, 1), (4, 1), (7, 1)]);
        let after = BTreeMap::from([(1, 1), (2, 1), (3, 1), (8, 1)]);
        let plain = |a, b, offset, limit| page(a, b, Page::new(offset, limit), |_, _, _, _| Ok(()));
        let (counts, first) = plain(&before, &after, 0, 2)?;
        assert_eq!(
            counts,
            json!({"added":2,"removed":2,"changed":1,"unchanged":1})
        );
        assert_eq!(first, [(1, "changed"), (3, "added")]);
        assert_eq!(
            plain(&before, &after, 2, 3)?.1,
            [(4, "removed"), (7, "removed"), (8, "added")]
        );
        assert!(plain(&before, &after, 5, 1).is_err());
        assert!(plain(&before, &before, 0, 1)?.1.is_empty());
        Ok(())
    }

    #[test]
    fn selected_changes_match_separate_replays_including_gaps() -> Result<()> {
        let before = BTreeMap::from([(1, 0), (2, 1), (4, 1), (7, 1)]);
        let after = BTreeMap::from([(1, 1), (2, 1), (3, 1), (8, 1)]);
        let select = |ordinals: &BTreeSet<usize>| {
            page(
                &before,
                &after,
                Page::Selected(ordinals),
                |_, _, _, _| unreachable!(),
            )
        };
        let (counts, keys) = select(&BTreeSet::from([4, 0, 2, 2]))?;
        assert_eq!(keys, [(1, "changed"), (4, "removed"), (8, "added")]);
        for (i, ordinal) in [0, 2, 4].into_iter().enumerate() {
            let (summary, single) = page(
                &before,
                &after,
                Page::new(ordinal, 1),
                |_, _, _, _| unreachable!(),
            )?;
            assert_eq!(summary, counts);
            assert_eq!(single, [keys[i]]);
        }
        assert_eq!(select(&BTreeSet::new())?, (counts, vec![]));
        assert!(select(&BTreeSet::from([0, 5])).is_err());
        Ok(())
    }
}
