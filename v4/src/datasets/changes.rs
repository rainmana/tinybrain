//! Merge aligned result sets in key order. Count all differences, retaining
//! only page keys so the caller can load just that page's cited evidence.
use super::selection;
use anyhow::{Result, ensure};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{borrow::Cow, cmp::Ordering, collections::BTreeMap};

/// Usually only the returned page needs evidence. Impact analysis also
/// visits all changed keys, without rendering any of their rows or edges.
pub(super) struct Page<'a, 'index> {
    offset: usize,
    limit: usize,
    pub(super) identities: Option<&'a mut Identities<'index>>,
}

impl<'a, 'index> Page<'a, 'index> {
    pub(super) fn new(offset: usize, limit: usize) -> Self {
        Self {
            offset,
            limit,
            identities: None,
        }
    }

    pub(super) fn collect(identities: &'a mut Identities<'index>) -> Self {
        Self {
            offset: 0,
            limit: 0,
            identities: Some(identities),
        }
    }
}

#[derive(Clone, Copy)]
struct Position {
    change: &'static str,
    ordinal: usize,
}

impl Position {
    fn replay(self, item: &str) -> Value {
        let mut pin = json!({"item_id":item, "limit":1});
        if self.ordinal > 0 {
            pin["after"] = json!(selection::token(item, self.ordinal));
        }
        json!({"change":self.change, "pin":pin})
    }
}

struct Example {
    kind: &'static str,
    id: String,
    earlier: Position,
    current: Position,
}

/// Retain one compact index of the current changes. Each older comparison
/// borrows it and accumulates only a count and the first three replay pairs.
#[derive(Default)]
pub(super) struct Identities<'a> {
    index: Cow<'a, BTreeMap<[u8; 32], Position>>,
    pub(super) overlap_count: usize,
    examples: Vec<Example>,
}

impl Identities<'_> {
    pub(super) fn intersect(&self) -> Identities<'_> {
        Identities {
            index: Cow::Borrowed(&self.index),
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
        let digest: [u8; 32] = Sha256::digest(serde_json::to_vec(key)?).into();
        let position = Position { change, ordinal };
        match &mut self.index {
            Cow::Owned(index) => {
                ensure!(
                    index.insert(digest, position).is_none(),
                    "duplicate change identity"
                );
            }
            Cow::Borrowed(index) => {
                if let Some(&current) = index.get(&digest) {
                    self.overlap_count += 1;
                    if self.examples.len() < 3 {
                        self.examples.push(Example {
                            kind,
                            id: id.to_owned(),
                            earlier: position,
                            current,
                        });
                    }
                }
            }
        }
        Ok(())
    }

    pub(super) fn examples(&self, earlier: &str, current: &str) -> Vec<Value> {
        self.examples
            .iter()
            .map(|e| {
                json!({
                    "kind":e.kind, "id":e.id,
                    "earlier":e.earlier.replay(earlier), "current":e.current.replay(current)
                })
            })
            .collect()
    }
}

type Results<K> = (Value, Vec<(K, &'static str)>);

pub(super) fn page<K: Ord + Clone, V: PartialEq>(
    before: &BTreeMap<K, V>,
    after: &BTreeMap<K, V>,
    window: Page<'_, '_>,
    mut visit: impl FnMut(&mut Identities<'_>, &K, &'static str, usize) -> Result<()>,
) -> Result<Results<K>> {
    let Page {
        offset,
        limit,
        mut identities,
    } = window;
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
        if let Some(index) = identities.as_deref_mut() {
            visit(index, key, kind, ordinal)?;
        }
        if ordinal >= offset && keys.len() < limit {
            keys.push((key.clone(), kind));
        }
    }
    ensure!(
        offset == 0 || !keys.is_empty(),
        "comparison cursor beyond last change"
    );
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
}
