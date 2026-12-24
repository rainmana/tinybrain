//! Mapping claims are a separate original. Resolve their explicit, directed
//! identifiers only against the two pinned editions. Missing IDs stay missing.
use super::{
    Catalog, Edition,
    catalog::{MAX_BYTES, Object, valid_id},
    query::{page, publication_time, validate_page},
};
use crate::{artifacts, migration::files::is_digest, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::path::Path;

pub(super) const PARSER: &str = "tinybrain.mapping.v1";

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Pin {
    namespace: String,
    edition: String,
    sha256: String,
}

#[derive(Serialize)]
pub(super) struct Details {
    from: Pin,
    to: Pin,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Envelope {
    format: String,
    namespace: String,
    edition: String,
    license: String,
    from: Object<Pin>,
    to: Object<Pin>,
    records: Vec<Object<Claim>>,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Claim {
    id: String,
    source: String,
    relation: String,
    target: String,
    attribution: String,
    basis: String,
    effective_from: String,
    text: String,
}

fn insert(catalog: &mut Catalog, bytes: &[u8], raw: &[u8], claim: Claim) -> Result<()> {
    ensure!(
        [&claim.id, &claim.source, &claim.target]
            .into_iter()
            .all(|id| valid_id(id)),
        "invalid claim or endpoint ID"
    );
    store::validate_id(&claim.relation).context("invalid mapping relation")?;
    ensure!(
        matches!(claim.basis.as_str(), "analyst" | "publisher"),
        "invalid mapping basis"
    );
    ensure!(
        !claim.attribution.trim().is_empty() && claim.attribution.len() <= 512,
        "invalid mapping attribution"
    );
    ensure!(claim.text.len() <= 8192, "mapping text exceeds 8192 bytes");
    publication_time(&claim.effective_from)?;
    let mut row = serde_json::to_value(&claim)?;
    row["kind"] = json!("mapping");
    row["links"] = json!([{"relation":claim.relation, "target":claim.target}]);
    row["citation"] = super::citation(bytes, raw, &claim.id);
    ensure!(
        catalog.records.insert(claim.id, row).is_none(),
        "duplicate mapping ID"
    );
    Ok(())
}

pub(super) fn parse(bytes: &[u8]) -> Result<Catalog> {
    ensure!(bytes.len() as u64 <= MAX_BYTES, "mapping exceeds 4 MiB");
    let Object(input): Object<Envelope> =
        serde_json::from_slice(bytes).map_err(|e| super::json_error("mapping JSON", e))?;
    ensure!(input.format == PARSER, "unsupported mapping format");
    ensure!(
        input.records.len() <= 10_000,
        "more than 10000 mapping claims"
    );
    let mut catalog = Catalog::empty(input.namespace, input.edition, input.license, None)?;
    let details = Details {
        from: input.from.0,
        to: input.to.0,
    };
    for pin in [&details.from, &details.to] {
        store::validate_id(&pin.namespace).context("invalid mapping endpoint namespace")?;
        ensure!(
            !pin.edition.trim().is_empty() && pin.edition.len() <= 128 && is_digest(&pin.sha256),
            "invalid mapping endpoint edition or SHA-256"
        );
    }
    catalog.mapping = Some(details);
    let raw = super::object_slices(bytes, &["records"])?;
    ensure!(
        raw.len() == input.records.len(),
        "mapping citation count mismatch"
    );
    for (index, (Object(claim), slice)) in input.records.into_iter().zip(raw).enumerate() {
        insert(&mut catalog, bytes, slice, claim)
            .with_context(|| format!("invalid mapping record {}", index + 1))?;
    }
    catalog.meta.count = catalog.records.len();
    Ok(catalog)
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Lookup {
    /// Snapshot of the mapping claims.
    mapping_id: String,
    /// Catalog, CSF or Top 10 snapshot pinned by the mapping's from field.
    #[arg(long, allow_hyphen_values = true)]
    from_snapshot: String,
    /// Catalog, CSF or Top 10 snapshot pinned by the mapping's to field.
    #[arg(long, allow_hyphen_values = true)]
    to_snapshot: String,
    /// Exact source record ID.
    #[arg(long, allow_hyphen_values = true)]
    source: Option<String>,
    /// Exact target record ID.
    #[arg(long, allow_hyphen_values = true)]
    target: Option<String>,
    /// Exact relation claimed by the mapping author.
    #[arg(long, allow_hyphen_values = true)]
    relation: Option<String>,
    /// Return claims with a missing source or target record.
    #[arg(long)]
    #[serde(default)]
    unresolved_only: bool,
    /// Repeat the same selection with next_after from the preceding page.
    #[arg(long, allow_hyphen_values = true)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

pub(super) fn matches_pin(pin: &Value, snapshot: &Value) -> bool {
    ["namespace", "edition", "sha256"]
        .iter()
        .all(|key| pin[*key] == snapshot[*key])
}

impl Lookup {
    pub(super) fn validate(&self) -> Result<()> {
        for id in [&self.mapping_id, &self.from_snapshot, &self.to_snapshot] {
            store::validate_id(id)?;
        }
        for id in self.source.iter().chain(&self.target) {
            ensure!(valid_id(id), "invalid mapping endpoint ID");
        }
        if let Some(relation) = &self.relation {
            store::validate_id(relation)?;
        }
        validate_page(self.after.as_deref(), self.limit)
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let mapping = artifacts::record(client, owner, &self.mapping_id)
            .await?
            .context("mapping snapshot not found")?;
        ensure!(
            mapping["dataset_parser"] == PARSER,
            "expected a mapping snapshot"
        );
        let mapping = super::inline(root, &mapping)?;
        let from = endpoint(root, client, owner, &self.from_snapshot).await?;
        let to = endpoint(root, client, owner, &self.to_snapshot).await?;
        self.resolve(&mapping, &from, &to)
    }

    fn resolve(&self, mapping: &Edition, from: &Edition, to: &Edition) -> Result<Value> {
        for (side, edition) in [("from", from), ("to", to)] {
            let pin = &mapping.snapshot["mapping"][side];
            ensure!(
                matches_pin(pin, &edition.snapshot),
                "{side} snapshot does not match mapping pin"
            );
        }
        let scope = json!([
            "lookup-mapping",
            mapping.snapshot,
            from.snapshot,
            to.snapshot,
            self.source,
            self.target,
            self.relation,
            self.unresolved_only
        ]);
        let get = |id: &str| {
            let claim = &mapping.records[id];
            if self.source.as_ref().is_some_and(|v| claim["source"] != *v)
                || self.target.as_ref().is_some_and(|v| claim["target"] != *v)
                || self
                    .relation
                    .as_ref()
                    .is_some_and(|v| claim["relation"] != *v)
            {
                return Ok(None);
            }
            let source = from
                .records
                .get(claim["source"].as_str().context("missing source ID")?);
            let target = to
                .records
                .get(claim["target"].as_str().context("missing target ID")?);
            let resolved = source.is_some() && target.is_some();
            if self.unresolved_only && resolved {
                return Ok(None);
            }
            let status = if resolved { "resolved" } else { "unresolved" };
            Ok(Some(
                json!({"claim":claim, "source":source, "target":target, "status":status}),
            ))
        };
        let (records, next) = page(
            mapping.records.keys().map(String::as_str),
            get,
            scope,
            self.after.as_deref(),
            self.limit,
        )?;
        let status = if records.is_empty() {
            "unknown"
        } else {
            "matched"
        };
        Ok(
            json!({"mapping":mapping.snapshot, "from":from.snapshot, "to":to.snapshot,
            "records":records, "status":status, "next_after":next}),
        )
    }
}

async fn endpoint(root: &Path, client: &Client, owner: &str, id: &str) -> Result<Edition> {
    let receipt = artifacts::record(client, owner, id)
        .await?
        .context("endpoint snapshot not found")?;
    super::framework(root, &receipt)
}

#[cfg(test)]
mod tests {
    use super::*;

    const CLAIM: &str = r#"{ "id":"M.1", "source":"A:1", "target":"B/1", "relation":"supports",
        "attribution":"Test", "basis":"analyst", "effective_from":"2026-01-01T03:30:00+03:30", "text":"" }"#;

    fn document(records: &str) -> String {
        format!(
            r#"{{"format":"{PARSER}","namespace":"review","edition":"α","license":"Local",
          "from":{{"namespace":"a","edition":"1","sha256":"{}"}},
          "to":{{"namespace":"b","edition":"2","sha256":"{}"}},
          "records":[ {records} ]}}"#,
            "a".repeat(64),
            "b".repeat(64)
        )
    }

    #[test]
    fn strict_mapping_and_exact_citation() -> Result<()> {
        let input = document(CLAIM);
        let catalog = parse(input.as_bytes())?;
        let row = &catalog.records["M.1"];
        assert_eq!(
            row["citation"],
            json!({"id":"M.1", "offset":input.find(CLAIM).unwrap(),
            "bytes":CLAIM.len(), "sha256":store::sha256_hex(CLAIM.as_bytes())})
        );
        assert_eq!(
            row["links"],
            json!([{"target":"B/1","relation":"supports"}])
        );
        for bad in [
            document(&format!("{CLAIM},{CLAIM}")),
            document(
                r#"["M.1","A:1","supports","B/1","Test","analyst","2026-01-01T00:00:00Z",""]"#,
            ),
            input.replace(r#""basis":"#, r#""basi\u0073":"analyst","basis":"#),
            input.replace(r#""from":"#, r#""extra":true,"from":"#),
            input.replace("Test", " "),
            input.replace("analyst", "unknown"),
            input.replace("T03:30", "X03:30"),
            input.replace("A:1", "A 1"),
            input.replace(&"a".repeat(64), &"A".repeat(64)),
        ] {
            assert!(parse(bad.as_bytes()).is_err());
        }
        Ok(())
    }

    #[test]
    fn lookup_checks_both_pins_and_never_infers_a_missing_endpoint() -> Result<()> {
        let input = parse(document(CLAIM).as_bytes())?;
        let mapping = Edition {
            snapshot: json!({"mapping":input.mapping}),
            records: input.records,
        };
        let endpoint = |side: &str| Edition {
            snapshot: mapping.snapshot["mapping"][side].clone(),
            records: [("A:1".into(), json!({"id":"A:1"}))].into(),
        };
        let (from, to) = (endpoint("from"), endpoint("to"));
        let mut query: Lookup = serde_json::from_value(json!({
            "mapping_id":"map","from_snapshot":"a","to_snapshot":"b","target":"B/1"
        }))?;
        query.validate()?;
        let page = query.resolve(&mapping, &from, &to)?;
        assert_eq!(page["status"], "matched");
        assert_eq!(page["records"][0]["status"], "unresolved");
        assert!(page["records"][0]["target"].is_null());
        query.source = Some("B/1".into());
        let page = query.resolve(&mapping, &from, &to)?;
        assert_eq!(page["status"], "unknown");
        assert_eq!(page["records"], json!([]));
        for key in ["sha256", "namespace", "edition"] {
            let mut wrong = endpoint("from");
            wrong.snapshot[key] = json!("other");
            assert!(query.resolve(&mapping, &wrong, &to).is_err());
            wrong = endpoint("to");
            wrong.snapshot[key] = json!("other");
            assert!(query.resolve(&mapping, &from, &wrong).is_err());
        }
        Ok(())
    }
}
