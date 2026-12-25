//! The subscription retains the last transition. Opt-in inbox items live independently.
//! Result evidence is reconstructed from verified native originals on demand.
use crate::{datasets::is_digest, store};
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::BTreeSet;
use time::OffsetDateTime;
use uuid::Uuid;

pub(super) fn now_ms() -> i64 {
    (OffsetDateTime::now_utc().unix_timestamp_nanos() / 1_000_000) as i64
}

#[derive(Clone, Serialize, Deserialize, PartialEq)]
pub(super) struct Origin {
    pub(super) source: String,
    parser: String,
    namespace: Option<String>,
    license: String,
    kind: Option<String>,
    filters: Option<String>,
}

#[derive(Clone, Serialize, Deserialize, PartialEq)]
pub(super) struct Edition {
    pub snapshot_id: String,
    sha256: String,
}

impl Origin {
    pub fn identify(report: &Value, slot: usize, expected: &str) -> Result<(Self, Edition)> {
        let row = &report["snapshots"][slot];
        let snapshot = row.get("snapshot").unwrap_or(row);
        ensure!(
            snapshot["snapshot_id"] == expected,
            "unexpected subscription edition"
        );
        Ok((
            Self::deserialize(snapshot)?,
            Edition::deserialize(snapshot)?,
        ))
    }
}

impl Edition {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.snapshot_id)?;
        ensure!(
            is_digest(&self.sha256),
            "invalid subscription edition digest"
        );
        Ok(())
    }
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Watch {
    pub name: String,
    pub saved_id: String,
}

#[derive(Clone, Serialize, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub(super) struct Counts {
    added: u64,
    removed: u64,
    changed: u64,
    unchanged: u64,
}

#[derive(Clone, Serialize, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub(super) struct Summary {
    pub(super) name: String,
    pub(super) saved_id: String,
    pub from_id: String,
    pub to_id: String,
    pub(super) counts: Counts,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(super) start_change: Option<String>,
}

impl Summary {
    pub fn new(watch: &Watch, report: &Value) -> Result<Self> {
        let pin = |side: &str| -> Result<String> {
            let pin = &report[side]["pin"];
            Ok(pin
                .get("expect_search_id")
                .or_else(|| pin.get("expect_trace_id"))
                .and_then(Value::as_str)
                .context("missing subscription query pin")?
                .to_owned())
        };
        Ok(Self {
            name: watch.name.clone(),
            saved_id: watch.saved_id.clone(),
            from_id: pin("before")?,
            to_id: pin("after")?,
            counts: serde_json::from_value(report["counts"].clone())?,
            start_change: report["start_change"].as_str().map(str::to_owned),
        })
    }

    pub(super) fn changed(&self) -> bool {
        self.counts.added > 0
            || self.counts.removed > 0
            || self.counts.changed > 0
            || self
                .start_change
                .as_deref()
                .is_some_and(|s| s != "unchanged")
    }
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Update {
    pub from: Edition,
    pub to: Edition,
    pub results: Vec<Summary>,
    pub checked_unix_ms: i64,
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct State {
    pub engagement_id: String,
    pub name: String,
    pub generation: String,
    pub origin: Origin,
    pub baseline: Edition,
    pub current: Edition,
    pub interval_hours: u32,
    // Keep the serialized shape and guard of existing subscriptions.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub inbox: bool,
    pub searches: Vec<Watch>,
    pub previous_state_id: Option<String>,
    pub checked_unix_ms: Option<i64>,
    pub updated: bool,
    pub last_update: Option<Update>,
}

impl State {
    pub fn validate(&self) -> Result<()> {
        store::validate_id(&self.name)?;
        store::validate_source(&self.origin.source)?;
        Uuid::parse_str(&self.generation).context("invalid subscription generation")?;
        self.baseline.validate()?;
        self.current.validate()?;
        ensure!(
            (1..=8760).contains(&self.interval_hours) && (1..=8).contains(&self.searches.len()),
            "invalid subscription limits"
        );
        let mut seen = BTreeSet::new();
        for watch in &self.searches {
            store::validate_id(&watch.name)?;
            ensure!(
                is_digest(&watch.saved_id) && seen.insert(&watch.name),
                "invalid subscription search"
            );
        }
        ensure!(
            self.previous_state_id.is_some() == self.checked_unix_ms.is_some()
                && self.previous_state_id.as_deref().is_none_or(is_digest),
            "invalid previous subscription state"
        );
        if let Some(last) = &self.last_update {
            last.from.validate()?;
            ensure!(
                last.to == self.current
                    && last.from.snapshot_id != last.to.snapshot_id
                    && last.results.len() == self.searches.len()
                    && self.checked_unix_ms.is_some()
                    && (!self.updated || self.checked_unix_ms == Some(last.checked_unix_ms)),
                "inconsistent subscription update"
            );
            for (result, watch) in last.results.iter().zip(&self.searches) {
                ensure!(
                    result.name == watch.name
                        && result.saved_id == watch.saved_id
                        && is_digest(&result.from_id)
                        && is_digest(&result.to_id)
                        && matches!(
                            result.start_change.as_deref(),
                            None | Some("unchanged" | "changed" | "removed" | "added")
                        ),
                    "inconsistent subscription query result"
                );
            }
        } else {
            ensure!(
                self.current == self.baseline && !self.updated,
                "missing subscription update"
            );
        }
        Ok(())
    }

    pub fn status(&self, id: &str, now: i64) -> Result<Value> {
        let next = self
            .checked_unix_ms
            .map(|t| {
                t.checked_add(i64::from(self.interval_hours) * 3_600_000)
                    .context("invalid subscription timestamp")
            })
            .transpose()?;
        let outcome = if self.updated {
            "updated"
        } else if self.checked_unix_ms.is_some() {
            "unchanged"
        } else {
            "initial"
        };
        let changed_searches = if self.updated {
            self.last_update
                .iter()
                .flat_map(|last| &last.results)
                .filter(|r| r.changed())
                .map(|r| &r.name)
                .collect::<Vec<_>>()
        } else {
            Vec::new()
        };
        let due = next.is_none_or(|t| now >= t) || self.checked_unix_ms.is_some_and(|t| now < t);
        Ok(json!({
            "name": self.name, "state_id": id, "engagement_id": self.engagement_id,
            "source": self.origin.source, "parser": self.origin.parser, "namespace": self.origin.namespace,
            "kind": self.origin.kind, "filters": self.origin.filters, "license": self.origin.license,
            "publisher_authenticated": false, "inbox": self.inbox,
            "baseline": self.baseline, "current": self.current, "searches": self.searches,
            "interval_hours": self.interval_hours, "checked_unix_ms": self.checked_unix_ms,
            "next_check_unix_ms": next, "due": due, "previous_state_id": self.previous_state_id,
            "outcome": outcome, "last_update": self.last_update, "changed_searches": changed_searches
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scheduling_is_inclusive_and_handles_clock_rollback() -> Result<()> {
        let edition = Edition {
            snapshot_id: "initial".into(),
            sha256: "a".repeat(64),
        };
        let mut state = State {
            engagement_id: "local".into(),
            name: "daily".into(),
            generation: Uuid::new_v4().to_string(),
            origin: Origin {
                source: "example".into(),
                parser: "tinybrain.catalog.v1".into(),
                namespace: Some("example".into()),
                license: "Internal".into(),
                kind: None,
                filters: None,
            },
            baseline: edition.clone(),
            current: edition,
            searches: vec![Watch {
                name: "records".into(),
                saved_id: "b".repeat(64),
            }],
            interval_hours: 24,
            inbox: false,
            previous_state_id: None,
            checked_unix_ms: None,
            updated: false,
            last_update: None,
        };
        state.validate()?;
        let legacy = serde_json::to_value(&state)?;
        assert!(legacy.get("inbox").is_none());
        let decoded = State::deserialize(&legacy)?;
        assert!(!decoded.inbox);
        assert_eq!(serde_json::to_value(decoded)?, legacy);
        let id = "c".repeat(64);
        assert_eq!(state.status(&id, 0)?["due"], true);
        state.checked_unix_ms = Some(1000);
        assert!(state.validate().is_err());
        state.previous_state_id = Some("d".repeat(64));
        state.validate()?;
        for (now, due) in [
            (999, true),
            (1000, false),
            (86_400_999, false),
            (86_401_000, true),
        ] {
            let status = state.status(&id, now)?;
            assert_eq!(status["due"], due);
            assert_eq!(status["next_check_unix_ms"], 86_401_000);
        }
        state.checked_unix_ms = Some(i64::MAX);
        assert!(state.status(&id, 0).is_err());
        state.baseline.sha256.clear();
        assert!(state.validate().is_err());
        Ok(())
    }
}
