//! A read-time join over the two publishers' exact CVE identifiers. Source
//! editions and claims stay separate, including disagreements and omissions.
use super::NvdLookup;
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
    /// Reuse the exact source selection returned by an earlier lookup.
    #[arg(long, conflicts_with_all = ["set_id", "kev_snapshot_id"])]
    pin: Option<String>,
}

// IDs cannot contain colons. An empty field pins the absence of that source.
// A checksum detects accidental edits and same-name KEV acquisitions in
// divergent restores. Access still requires the engagement-scoped reader.
struct Selection<'a> {
    owner: &'a str,
    nvd: Option<&'a str>,
    kev: Option<&'a str>,
}

impl<'a> Selection<'a> {
    fn parse(pin: &'a str) -> Result<Self> {
        ensure!(pin.len() <= 300, "invalid CVE pin");
        let mut parts = pin.split(':');
        let [
            Some("v1"),
            Some(owner),
            Some(nvd),
            Some(kev),
            Some(checksum),
            None,
        ] = std::array::from_fn(|_| parts.next())
        else {
            anyhow::bail!("invalid CVE pin")
        };
        ensure!(
            uuid::Uuid::try_parse(owner).is_ok()
                && is_digest(checksum)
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
        })
    }

    fn pin(&self, snapshot: &Value) -> Result<String> {
        let prefix = format!(
            "v1:{}:{}:{}",
            self.owner,
            self.nvd.unwrap_or_default(),
            self.kev.unwrap_or_default()
        );
        // Freeze v1 to stored identity and provenance. License wording and
        // new display fields in the KEV manifest can change between builds.
        let digest = store::sha256_hex(&serde_json::to_vec(&(
            &prefix,
            &snapshot["parser"],
            &snapshot["sha256"],
            &snapshot["source"],
            &snapshot["acquired_unix_ms"],
        ))?);
        Ok(format!("{prefix}:{digest}"))
    }
}

impl CveLookup {
    pub(super) fn validate(&self) -> Result<()> {
        ensure!(kev::catalog::valid_cve(&self.cve), "invalid CVE ID");
        if let Some(pin) = &self.pin {
            ensure!(
                self.set_id.is_none() && self.kev_snapshot_id.is_none(),
                "choose either a pin or individual source IDs"
            );
            Selection::parse(pin)?;
        }
        ensure!(
            self.set_id.as_deref().is_none_or(is_digest),
            "invalid NVD set ID"
        );
        if let Some(id) = &self.kev_snapshot_id {
            store::validate_id(id)?;
        }
        Ok(())
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let replay = self.pin.as_deref().map(Selection::parse).transpose()?;
        let (set_id, kev_id) = if let Some(saved) = &replay {
            ensure!(
                saved.owner == owner,
                "CVE pin belongs to another engagement"
            );
            (saved.nvd, saved.kev.map(str::to_owned))
        } else {
            let id = match self.kev_snapshot_id {
                Some(id) => Some(id),
                None => single_kev(client, owner).await?,
            };
            (self.set_id.as_deref(), id)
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

        let selection = Selection {
            owner,
            nvd: nvd["set_id"].as_str(),
            kev: kev_id.as_deref(),
        };
        let pin = selection.pin(&kev["snapshot"])?;
        ensure!(
            self.pin.is_none_or(|expected| expected == pin),
            "CVE pin does not match these sources"
        );
        let links = cwe_links(&nvd, &kev)?;
        Ok(json!({
            "format":"tinybrain.cve-evidence.v1", "engagement_id":owner, "cve":self.cve,
            "pin":pin, "nvd":nvd, "kev":kev, "cwe_links":links
        }))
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
fn cwe_links(nvd: &Value, kev: &Value) -> Result<Vec<Value>> {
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
            json!({
                "relation":"references_cwe", "target":target, "nvd_latest":claims.nvd_latest,
                "nvd_history":claims.nvd_history, "kev":claims.kev
            })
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
        }
        .pin(&Value::Null)?;
        let saved = Selection::parse(&empty)?;
        assert!(saved.kev.is_none() && saved.nvd.is_none());
        let hash = "a".repeat(64);
        let id = "z".repeat(128);
        let full = Selection {
            owner,
            nvd: Some(&hash),
            kev: Some(&id),
        };
        let mut snapshot =
            json!({"parser":kev::PARSER,"sha256":hash,"source":"first","acquired_unix_ms":123});
        let pin = full.pin(&snapshot)?;
        let saved = Selection::parse(&pin)?;
        assert_eq!(saved.pin(&snapshot)?, pin);
        assert_eq!(
            pin.rsplit(':').next(),
            Some("0d93e98c2b2166b931ebf804dc690ab36d473eee25ec7c064768654cabe2a681")
        );
        snapshot["license_scope"] = json!("Revised display wording");
        assert_eq!(saved.pin(&snapshot)?, pin);
        snapshot["source"] = json!("other");
        assert_ne!(saved.pin(&snapshot)?, pin);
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
}
