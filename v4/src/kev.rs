//! Engagement-owned local editions of the CISA Known Exploited Vulnerabilities catalog.
pub(crate) mod catalog;

use crate::{artifacts, migration::files::is_digest, platform, store};
use anyhow::{Context, Result, ensure};
use catalog::{Catalog, MAX_BYTES, valid_cve};
use helix_db::Client;
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    io::Read as _,
    path::{Path, PathBuf},
};

pub(crate) const PARSER: &str = "tinybrain.kev.v1";

#[derive(clap::Subcommand)]
pub(crate) enum Command {
    /// Validate a local catalog and preserve its exact bytes as a native original.
    Import {
        snapshot_id: String,
        /// A local JSON file up to 4 MiB.
        #[arg(long)]
        file: PathBuf,
        /// Acquisition origin, recorded verbatim. No URL is fetched.
        #[arg(long)]
        source: String,
        /// Expected lowercase SHA-256 of the complete file.
        #[arg(long)]
        sha256: String,
    },
    #[command(flatten)]
    Read(Read),
}

#[derive(clap::Subcommand)]
pub(crate) enum Read {
    /// Recheck the original and print the edition manifest.
    Verify { snapshot_id: String },
    /// Read full records in ascending CVE ID order.
    Search(Search),
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Search {
    /// Immutable acquisition ID in this engagement.
    snapshot_id: String,
    /// Exact uppercase CVE ID, mutually exclusive with text.
    #[arg(long)]
    cve: Option<String>,
    /// Literal substring of vendor, product, name, description or action. ASCII case insensitive.
    #[arg(long)]
    text: Option<String>,
    /// Repeat the previous filters and supply the returned next_after token.
    #[arg(long)]
    after: Option<String>,
    /// Records per page, default 20.
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

impl Command {
    pub async fn execute(self, path: &Path) -> Result<Vec<u8>> {
        match self {
            Self::Read(read) => store::execute(path, store::Action::Kev(read)).await,
            Self::Import {
                snapshot_id,
                file,
                source,
                sha256,
            } => {
                store::validate_id(&snapshot_id)?;
                store::validate_source(&source)?;
                ensure!(is_digest(&sha256), "invalid expected SHA-256");
                // Validate before locking and publish this buffer, never reopen the input path.
                let mut bytes = Vec::new();
                platform::regular(&file)?
                    .take(MAX_BYTES + 1)
                    .read_to_end(&mut bytes)?;
                ensure!(bytes.len() as u64 <= MAX_BYTES, "KEV catalog exceeds 4 MiB");
                ensure!(store::sha256_hex(&bytes) == sha256, "KEV SHA-256 mismatch");
                let edition = Catalog::parse(&bytes)?;
                let lock = platform::lock_engagement(path, true)?;
                let root = platform::locked_root(&lock)?;
                let input = artifacts::Input::Dataset {
                    parser: PARSER,
                    metadata: None,
                    bytes: &bytes,
                };
                let receipt =
                    artifacts::put(&root, &snapshot_id, &source, input, Some(&sha256)).await?;
                Ok(serde_json::to_vec(
                    &json!({"snapshot":manifest(&edition, &receipt), "created":receipt["created"]}),
                )?)
            }
        }
    }
}

/// Use the same parser and manifest as KEV search for cross-edition comparisons.
pub(crate) fn edition(
    bytes: &[u8],
    receipt: &Value,
) -> Result<(
    Value,
    impl ExactSizeIterator<Item = (String, Value)> + use<>,
)> {
    let catalog = Catalog::parse(bytes)?;
    let snapshot = manifest(&catalog, receipt);
    let rows = catalog
        .rows
        .into_iter()
        .map(|row| (row.id().to_owned(), row.0));
    Ok((snapshot, rows))
}

fn manifest(catalog: &Catalog, receipt: &Value) -> Value {
    json!({
        "parser":PARSER, "catalog":"CISA KEV", "license":"CC0-1.0",
        "license_scope":"CISA catalog data only. Third-party content retains its own terms.",
        "publisher_authenticated":false,
        "license_url":"https://github.com/cisagov/kev-data/blob/b1ef00331a9d0310564b42d15796615e02b73a28/LICENSE",
        "engagement_id":receipt["engagement_id"], "snapshot_id":receipt["artifact_id"],
        "source":receipt["source"], "sha256":receipt["sha256"], "bytes":receipt["bytes"],
        "acquired_unix_ms":receipt["acquired_unix_ms"], "catalog_version":catalog.catalog_version,
        "date_released":catalog.date_released, "count":catalog.rows.len()
    })
}

async fn open_snapshot(
    root: &Path,
    client: &Client,
    owner: &str,
    id: &str,
) -> Result<(Vec<u8>, Catalog, Value)> {
    let receipt = artifacts::record(client, owner, id)
        .await?
        .context("snapshot not found")?;
    let bytes = artifacts::dataset_bytes(root, &receipt, &[PARSER], MAX_BYTES)?;
    let edition = Catalog::parse(&bytes)?;
    let snapshot = manifest(&edition, &receipt);
    Ok((bytes, edition, snapshot))
}

/// Resolve an explicit KEV acquisition within the caller's existing read.
pub(crate) async fn lookup(
    root: &Path,
    client: &Client,
    owner: &str,
    snapshot_id: &str,
    cve: &str,
) -> Result<Value> {
    store::validate_id(snapshot_id)?;
    ensure!(valid_cve(cve), "invalid CVE ID");
    let (bytes, edition, snapshot) = open_snapshot(root, client, owner, snapshot_id).await?;
    let Some((record, citation)) = edition.lookup(&bytes, cve)? else {
        return Ok(json!({
            "outcome":"not_found", "snapshot":snapshot, "record":null, "citation":null
        }));
    };
    Ok(json!({
        "outcome":"found", "snapshot":snapshot, "record":record, "citation":citation
    }))
}

impl Read {
    pub fn validate(&self) -> Result<()> {
        match self {
            Self::Verify { snapshot_id } => store::validate_id(snapshot_id),
            Self::Search(query) => {
                store::validate_id(&query.snapshot_id)?;
                ensure!(
                    query.cve.is_none() || query.text.is_none(),
                    "choose either cve or text"
                );
                ensure!(query.cve.as_deref().is_none_or(valid_cve), "invalid CVE ID");
                ensure!(
                    query
                        .text
                        .as_ref()
                        .is_none_or(|s| !s.trim().is_empty() && s.len() <= 256),
                    "search text must contain 1 to 256 bytes"
                );
                ensure!(
                    query.limit.is_none_or(|n| (1..=100).contains(&n)),
                    "limit must be 1 to 100"
                );
                ensure!(
                    query.after.as_ref().is_none_or(|s| s.len() <= 96),
                    "invalid KEV cursor"
                );
                Ok(())
            }
        }
    }

    pub async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Vec<u8>> {
        let id = match &self {
            Self::Verify { snapshot_id } => snapshot_id,
            Self::Search(query) => &query.snapshot_id,
        };
        let (_, edition, snapshot) = open_snapshot(root, client, owner, id).await?;
        let mut result = json!({"snapshot":snapshot});
        if let Self::Search(query) = self {
            query.page(edition, &mut result)?;
        }
        Ok(serde_json::to_vec(&result)?)
    }
}

impl Search {
    fn page(self, mut edition: Catalog, result: &mut Value) -> Result<()> {
        // Detect accidental reuse across queries. Authorization comes from the bound reader.
        // Page size may change.
        let cursor = |id: &str| -> Result<String> {
            let scope = serde_json::to_vec(&(&result["snapshot"], &self.cve, &self.text, id))?;
            Ok(format!("{id}.{}", store::sha256_hex(&scope)))
        };
        let mut after = "";
        if let Some(token) = &self.after {
            let (id, _) = token.split_once('.').context("invalid KEV cursor")?;
            ensure!(
                valid_cve(id) && cursor(id)? == *token,
                "KEV cursor does not match this search"
            );
            after = id;
        }
        let text = self.text.as_deref().map(str::to_ascii_lowercase);
        edition.rows.sort_unstable_by(|a, b| a.id().cmp(b.id()));
        let mut hits = edition.rows.into_iter().filter(|row| {
            row.id() > after
                && self.cve.as_deref().is_none_or(|id| row.id() == id)
                && text.as_ref().is_none_or(|s| row.matches(s))
        });
        let limit = self.limit.unwrap_or(20) as usize;
        let records: Vec<_> = hits.by_ref().take(limit).collect();
        let next = if hits.next().is_some() {
            Some(cursor(records.last().context("empty KEV page")?.id())?)
        } else {
            None
        };
        result["records"] = Value::Array(records.into_iter().map(|row| row.0).collect());
        result["next_after"] = json!(next);
        Ok(())
    }
}
