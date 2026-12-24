//! Merge aligned result sets in key order. Count all differences, retaining
//! only page keys so the caller can load just that page's cited evidence.
use anyhow::{Result, ensure};
use serde_json::{Value, json};
use std::{cmp::Ordering, collections::BTreeMap};

type Page<K> = (Value, Vec<(K, &'static str)>);

pub(super) fn page<K: Ord + Clone, V: PartialEq>(
    before: &BTreeMap<K, V>,
    after: &BTreeMap<K, V>,
    offset: usize,
    limit: usize,
) -> Result<Page<K>> {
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
        if added + removed + changed > offset && keys.len() < limit {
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
        let (counts, first) = page(&before, &after, 0, 2)?;
        assert_eq!(
            counts,
            json!({"added":2,"removed":2,"changed":1,"unchanged":1})
        );
        assert_eq!(first, [(1, "changed"), (3, "added")]);
        assert_eq!(
            page(&before, &after, 2, 3)?.1,
            [(4, "removed"), (7, "removed"), (8, "added")]
        );
        assert!(page(&before, &after, 5, 1).is_err());
        assert!(page(&before, &before, 0, 1)?.1.is_empty());
        Ok(())
    }
}
