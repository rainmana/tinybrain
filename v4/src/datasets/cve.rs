//! Join exact CVE identifiers and optionally resolve cited IDs in a selected
//! CWE edition. Source claims stay separate, including disagreements.
use super::{Edition, NvdLookup, cwe_edition};
use crate::{artifacts, kev, migration::files::is_digest, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{collections::BTreeMap, path::Path};

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct CveLookup {
    /// Exact uppercase CVE identifier.
    cve: String,
    /// Use this NVD set instead of the current selection.
    #[arg(long)]
    set_id: Option<String>,
    /// Select the KEV edition. Required when more than one is present.
    #[arg(long, allow_hyphen_values = true)]
    kev_snapshot_id: Option<String>,
    /// Resolve explicit CWE references against this local XML snapshot.
    #[arg(long, allow_hyphen_values = true)]
    cwe_snapshot_id: Option<String>,
    /// Reuse the exact source selection returned by an earlier lookup.
    #[arg(long, conflicts_with_all = ["set_id", "kev_snapshot_id", "cwe_snapshot_id"])]
    pin: Option<String>,
}

// IDs cannot contain colons. An empty field pins the absence of that source.
// A checksum detects accidental edits and same-name acquisitions in
// divergent restores. Access still requires the engagement-scoped reader.
struct Selection<'a> {
    owner: &'a str,
    nvd: Option<&'a str>,
    kev: Option<&'a str>,
    cwe: Option<&'a str>,
}

impl<'a> Selection<'a> {
    fn parse(pin: &'a str) -> Result<Self> {
        // Version, five separators, UUID, two digests and two snapshot IDs.
        ensure!(
            pin.len() <= 2 + 5 + 36 + 2 * 64 + 2 * 128,
            "invalid CVE pin"
        );
        let mut parts = pin.split(':');
        let [Some(version), Some(owner), Some(nvd), Some(kev)] =
            std::array::from_fn(|_| parts.next())
        else {
            anyhow::bail!("invalid CVE pin")
        };
        let cwe = match version {
            "v1" => None,
            "v2" => {
                let id = parts.next().context("invalid CVE pin")?;
                store::validate_id(id)?;
                Some(id)
            }
            _ => anyhow::bail!("invalid CVE pin"),
        };
        ensure!(
            uuid::Uuid::try_parse(owner).is_ok()
                && parts.next().is_some_and(is_digest)
                && parts.next().is_none()
                && (nvd.is_empty() || is_digest(nvd)),
            "invalid CVE pin"
        );
        if !kev.is_empty() {
            store::validate_id(kev)?;
        }
        Ok(Self {
            owner,
            nvd: (!nvd.is_empty()).then_some(nvd),
            kev: (!kev.is_empty()).then_some(kev),
            cwe,
        })
    }

    fn pin(&self, kev: &Value, cwe: Option<&Value>) -> Result<String> {
        ensure!(
            self.cwe.is_some() == cwe.is_some(),
            "incomplete CWE selection"
        );
        let ids = format!(
            "{}:{}:{}",
            self.owner,
            self.nvd.unwrap_or_default(),
            self.kev.unwrap_or_default()
        );
        let prefix = match self.cwe {
            Some(id) => format!("v2:{ids}:{id}"),
            None => format!("v1:{ids}"),
        };
        // Keep the v1 checksum input unchanged. v2 appends the same stored
        // identity fields for CWE. Exclude display wording from both versions.
        let mut identity = vec![Value::String(prefix.clone())];
        for snapshot in std::iter::once(kev).chain(cwe) {
            for key in ["parser", "sha256", "source", "acquired_unix_ms"] {
                identity.push(snapshot[key].clone());
            }
        }
        let digest = store::sha256_hex(&serde_json::to_vec(&identity)?);
        Ok(format!("{prefix}:{digest}"))
    }
}

impl CveLookup {
    pub(super) fn validate(&self) -> Result<()> {
        ensure!(kev::catalog::valid_cve(&self.cve), "invalid CVE ID");
        if let Some(pin) = &self.pin {
            ensure!(
                self.set_id.is_none()
                    && self.kev_snapshot_id.is_none()
                    && self.cwe_snapshot_id.is_none(),
                "choose either a pin or individual source IDs"
            );
            Selection::parse(pin)?;
        }
        ensure!(
            self.set_id.as_deref().is_none_or(is_digest),
            "invalid NVD set ID"
        );
        for id in self.kev_snapshot_id.iter().chain(&self.cwe_snapshot_id) {
            store::validate_id(id)?;
        }
        Ok(())
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let replay = self.pin.as_deref().map(Selection::parse).transpose()?;
        let (set_id, kev_id, cwe_id) = if let Some(saved) = &replay {
            ensure!(
                saved.owner == owner,
                "CVE pin belongs to another engagement"
            );
            (saved.nvd, saved.kev.map(str::to_owned), saved.cwe)
        } else {
            let id = match self.kev_snapshot_id {
                Some(id) => Some(id),
                None => single_kev(client, owner).await?,
            };
            (self.set_id.as_deref(), id, self.cwe_snapshot_id.as_deref())
        };

        let kev = if let Some(id) = &kev_id {
            kev::lookup(root, client, owner, id, &self.cve).await?
        } else {
            json!({"outcome":"unavailable", "snapshot":null, "record":null, "citation":null})
        };
        let nvd = if replay.is_some() && set_id.is_none() {
            None
        } else {
            NvdLookup::optional(root, client, owner, &self.cve, set_id).await?
        }
        .unwrap_or_else(|| json!({"outcome":"unavailable", "set_id":null, "matches":[]}));

        let cwe = match cwe_id {
            Some(id) => Some(cwe_edition(root, client, owner, id).await?),
            None => None,
        };
        let selection = Selection {
            owner,
            nvd: nvd["set_id"].as_str(),
            kev: kev_id.as_deref(),
            cwe: cwe_id,
        };
        let pin = selection.pin(&kev["snapshot"], cwe.as_ref().map(|e| &e.snapshot))?;
        ensure!(
            self.pin.is_none_or(|expected| expected == pin),
            "CVE pin does not match these sources"
        );
        let links = cwe_links(&nvd, &kev, cwe.as_ref())?;
        let mut answer = json!({
            "format":"tinybrain.cve-evidence.v1", "engagement_id":owner, "cve":self.cve,
            "pin":pin, "nvd":nvd, "kev":kev
        });
        answer["cwe_links"] = Value::Array(links);
        if let Some(edition) = cwe {
            answer["format"] = json!("tinybrain.cve-evidence.v2");
            answer["cwe_snapshot"] = edition.snapshot;
        }
        Ok(answer)
    }
}

async fn single_kev(client: &Client, owner: &str) -> Result<Option<String>> {
    let rows = artifacts::datasets(client, owner, None, 2, Some(kev::PARSER)).await?;
    match rows.as_slice() {
        [] => Ok(None),
        [row] => Ok(Some(
            row["artifact_id"]
                .as_str()
                .context("missing KEV snapshot ID")?
                .into(),
        )),
        _ => anyhow::bail!("multiple KEV editions. Choose kev_snapshot_id from datasets list"),
    }
}

#[derive(Default)]
struct Claims {
    nvd_latest: Vec<String>,
    nvd_history: Vec<String>,
    kev: Vec<String>,
}

// JSON pointers refer to this answer, not to the original files. Retain every
// assertion once, without multiplying duplicate claims from different sources.
fn cwe_links(nvd: &Value, kev: &Value, cwe: Option<&Edition>) -> Result<Vec<Value>> {
    let mut by_id = BTreeMap::<&str, Claims>::new();
    let hits = nvd["matches"].as_array().context("missing NVD matches")?;
    for (i, hit) in hits.iter().enumerate() {
        let latest = hit["latest"].as_bool().context("missing NVD rank")?;
        let claims = hit["record"]["weaknesses"]
            .as_array()
            .context("missing NVD claims")?;
        for (j, claim) in claims.iter().enumerate() {
            let id = claim["target"].as_str().context("missing NVD CWE ID")?;
            let group = by_id.entry(id).or_default();
            let bucket = if latest {
                &mut group.nvd_latest
            } else {
                &mut group.nvd_history
            };
            bucket.push(format!("/nvd/matches/{i}/record/weaknesses/{j}"));
        }
    }
    if let Some(claims) = kev["record"].get("cwes") {
        for (i, claim) in claims
            .as_array()
            .context("invalid KEV claims")?
            .iter()
            .enumerate()
        {
            let id = claim.as_str().context("missing KEV CWE ID")?;
            by_id
                .entry(id)
                .or_default()
                .kev
                .push(format!("/kev/record/cwes/{i}"));
        }
    }
    Ok(by_id
        .into_iter()
        .map(|(target, claims)| {
            let mut link = json!({
                "relation":"references_cwe", "target":target, "nvd_latest":claims.nvd_latest,
                "nvd_history":claims.nvd_history, "kev":claims.kev
            });
            if let Some(edition) = cwe {
                let record = edition.records.get(target);
                let outcome = match record {
                    None => "unknown",
                    Some(row) if row["status"] == "Deprecated" => "deprecated",
                    Some(_) => "found",
                };
                link["resolution"] = json!({"outcome":outcome, "record":record});
            }
            link
        })
        .collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn replay_preserves_absence_and_binds_kev_provenance() -> Result<()> {
        let owner = "3bcc80ed-3d86-4b66-ac5a-00870f9054ac";
        let empty = Selection {
            owner,
            nvd: None,
            kev: None,
            cwe: None,
        }
        .pin(&Value::Null, None)?;
        let saved = Selection::parse(&empty)?;
        assert!(saved.kev.is_none() && saved.nvd.is_none() && saved.cwe.is_none());
        let hash = "a".repeat(64);
        let id = "z".repeat(128);
        let full = Selection {
            owner,
            nvd: Some(&hash),
            kev: Some(&id),
            cwe: None,
        };
        let mut snapshot =
            json!({"parser":kev::PARSER,"sha256":hash,"source":"first","acquired_unix_ms":123});
        let pin = full.pin(&snapshot, None)?;
        let saved = Selection::parse(&pin)?;
        assert_eq!(saved.pin(&snapshot, None)?, pin);
        assert_eq!(
            pin.rsplit(':').next(),
            Some("0d93e98c2b2166b931ebf804dc690ab36d473eee25ec7c064768654cabe2a681")
        );
        snapshot["license_scope"] = json!("Revised display wording");
        assert_eq!(saved.pin(&snapshot, None)?, pin);
        snapshot["source"] = json!("other");
        assert_ne!(saved.pin(&snapshot, None)?, pin);
        for invalid in [
            format!("{pin}:"),
            pin.replace("v1:", "v2:"),
            pin.replace(&id, "../bad"),
            pin.replace(&hash, "short"),
        ] {
            assert!(Selection::parse(&invalid).is_err());
        }
        Ok(())
    }

    #[test]
    fn v2_binds_both_acquisitions_and_requires_an_explicit_cwe_id() -> Result<()> {
        let nvd = "a".repeat(64);
        let kev = "k".repeat(128);
        let cwe = "w".repeat(128);
        let selection = Selection {
            owner: "3bcc80ed-3d86-4b66-ac5a-00870f9054ac",
            nvd: Some(&nvd),
            kev: Some(&kev),
            cwe: Some(&cwe),
        };
        let snapshot = json!({"parser":"fixture","sha256":"b".repeat(64),"source":"one","acquired_unix_ms":12});
        let pin = selection.pin(&snapshot, Some(&snapshot))?;
        let saved = Selection::parse(&pin)?;
        assert_eq!(saved.cwe, Some(cwe.as_str()));
        assert_eq!(saved.pin(&snapshot, Some(&snapshot))?, pin);
        assert_eq!(
            pin.rsplit(':').next(),
            Some("5af007e793e0144a573237a9c9d1471653ec56db4e77f05ed8daeb2c2c0bc57d")
        );
        for key in ["parser", "sha256", "source", "acquired_unix_ms"] {
            let mut other = snapshot.clone();
            other[key] = Value::Null;
            assert_ne!(saved.pin(&snapshot, Some(&other))?, pin);
            assert_ne!(saved.pin(&other, Some(&snapshot))?, pin);
        }
        assert!(saved.pin(&snapshot, None).is_err());
        for invalid in [
            pin.replace(&cwe, ""),
            pin.replace(&cwe, "../bad"),
            pin.replace("v2:", "v1:"),
            pin.replace("v2:", "v3:"),
            format!("{pin}:"),
        ] {
            assert!(Selection::parse(&invalid).is_err());
        }
        Ok(())
    }

    #[test]
    fn resolves_exact_ids_once_and_preserves_deprecated_claims() -> Result<()> {
        let nvd =
            json!({"matches":[{"latest":false,"record":{"weaknesses":[{"target":"CWE-2"}]}}]});
        let kev = json!({"record":{"cwes":["CWE-1","CWE-2","CWE-2","CWE-3"]}});
        let edition = Edition {
            snapshot: Value::Null,
            records: BTreeMap::from([
                ("CWE-1".into(), json!({"kind":"category","status":"Stable"})),
                (
                    "CWE-2".into(),
                    json!({"kind":"weakness","status":"Deprecated"}),
                ),
                ("CWE-30".into(), json!({"kind":"weakness","status":"Draft"})),
            ]),
        };
        let mut links = cwe_links(&nvd, &kev, Some(&edition))?;
        assert_eq!(links.len(), 3);
        assert_eq!(links[0]["resolution"]["outcome"], "found");
        assert_eq!(links[0]["resolution"]["record"]["kind"], "category");
        assert_eq!(links[1]["resolution"]["outcome"], "deprecated");
        assert_eq!(links[1]["resolution"]["record"], edition.records["CWE-2"]);
        assert_eq!(
            links[2]["resolution"],
            json!({"outcome":"unknown","record":null})
        );
        for link in &mut links {
            link.as_object_mut().unwrap().remove("resolution");
        }
        assert_eq!(links, cwe_links(&nvd, &kev, None)?);
        Ok(())
    }
}
