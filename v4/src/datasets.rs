//! Versioned local references. Snapshots share the engagement's native original
//! storage. All records and link claims are derived from verified input bytes.
mod across;
pub(crate) use across::SearchAcross;
mod catalog;
mod changes;
mod saved;
mod searches;
mod subscriptions;
pub(crate) use searches::{DiffSearch, RunSearch, Write as SearchWrite};
pub(crate) use subscriptions::inbox::{
    Detail as InboxDetail, Diff as InboxDiff, History as InboxHistory, Impact as InboxImpact,
    List as InboxList, ReassessmentQueue, VerifyReport,
};
pub(crate) use subscriptions::{
    Diff as SubscriptionDiff, Status as SubscriptionStatus, Write as SubscriptionWrite,
};
mod citations;
use citations::{citation, object_slices};
mod csf;
mod mapping;
pub(crate) use mapping::Lookup as MappingLookup;
mod cve;
mod cwe;
pub(crate) use cve::CveLookup;
mod feed;
mod nvd_sets;
pub(crate) use nvd_sets::{
    Lookup as NvdLookup, Pin as NvdPin, Preview as NvdPreview, Status as NvdStatus,
};
pub(crate) mod provenance;
mod query;
mod rss;
mod selection;
mod trace;
pub(crate) use trace::Trace;
mod stix;
mod top10;
pub(crate) use top10::Lookup as Top10Lookup;
mod unique;

use crate::{artifacts, kev, migration::files::is_digest, platform, store};
use anyhow::{Context, Result, ensure};
use catalog::{Catalog, MAX_BYTES, Metadata};
use helix_db::Client;
pub(crate) use query::{Diff, List, Search};
use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    io::Read as _,
    path::{Path, PathBuf},
};

// Serde errors may quote attacker-controlled keys and terminal escapes.
fn json_error(label: &str, error: serde_json::Error) -> anyhow::Error {
    anyhow::anyhow!(
        "invalid {label} at line {}, column {}",
        error.line(),
        error.column()
    )
}

const JSON: &str = "tinybrain.catalog.v1";
const LINES: &str = "tinybrain.lines.v1";

#[derive(clap::Subcommand)]
pub(crate) enum Command {
    #[command(flatten)]
    Subscription(SubscriptionWrite),
    /// Verify and save a complete query under a new engagement-local name.
    SaveSearch(searches::Save),
    /// Delete a saved query and its retained comparisons by saved ID.
    DeleteSearch(searches::Delete),
    /// Compare a saved query with explicitly substituted local editions.
    #[command(name = "diff-search")]
    CompareSearch {
        #[command(flatten)]
        input: DiffSearch,
        /// Keep this comparison pin and counts within the saved history limit.
        #[arg(long)]
        remember: bool,
    },
    /// Publish an immutable NVD selection after validating each new snapshot.
    PinNvd(NvdPin),
    /// Preserve all ten OWASP Top 10 2025 English category pages as one snapshot.
    ImportTop10(top10::Input),
    /// Import a NIST CSF 2.0 Reference Tool JSON export without informative references.
    ImportCsf {
        #[command(flatten)]
        input: Import,
        /// The filters you selected in the Reference Tool (for example, "Active only").
        #[arg(long)]
        filters: String,
    },
    /// Preserve separately attributed claims between two pinned framework editions.
    ImportMapping(Import),
    /// Preserve a local RSS 2.0 feed as attributed notifications (up to 4 MiB).
    ImportRss {
        #[command(flatten)]
        input: Import,
        /// Stable identity for this feed across updates.
        #[arg(long)]
        namespace: String,
        /// Label for this particular copy.
        #[arg(long)]
        edition: String,
        /// Source terms or usage restrictions.
        #[arg(long)]
        license: String,
    },
    /// Import a local STIX 2.1 bundle with --attack or explicit catalog metadata.
    ImportStix {
        #[command(flatten)]
        input: Import,
        /// Read the edition and namespace from a MITRE ATT&CK collection.
        #[arg(long, conflicts_with_all = ["namespace", "edition", "license"])]
        attack: bool,
        #[arg(long, required_unless_present = "attack")]
        namespace: Option<String>,
        #[arg(long, required_unless_present = "attack")]
        edition: Option<String>,
        #[arg(long, required_unless_present = "attack")]
        license: Option<String>,
    },
    /// Preserve an uncompressed MITRE CWE XML edition (up to 32 MiB).
    ImportCwe(Import),
    /// Stream a complete, uncompressed NVD CVE JSON 2.0 edition.
    ImportNvd(feed::Input),
    /// Stream one tinybrain.catalog.v1 record per UTF-8 line.
    ImportJsonl {
        #[command(flatten)]
        input: feed::Input,
        #[arg(long)]
        namespace: String,
        #[arg(long)]
        edition: String,
        #[arg(long)]
        license: String,
    },
    /// Continue an interrupted feed from the notebook's verified original.
    Resume {
        snapshot_id: String,
        #[arg(long,value_parser=clap::value_parser!(u32).range(1..))]
        max_batches: Option<u32>,
    },
    /// Validate and preserve a tinybrain.catalog.v1 JSON file.
    Import(Import),
    /// Preserve a UTF-8 list. Each line is a literal, including comments and blanks.
    ImportLines {
        #[command(flatten)]
        input: Import,
        /// Stable identifier for this collection.
        #[arg(long)]
        namespace: String,
        #[arg(long)]
        edition: String,
        /// License reference or internal restrictions supplied by the owner.
        #[arg(long)]
        license: String,
        /// Type assigned to every line.
        #[arg(long)]
        kind: String,
    },
    #[command(flatten)]
    Read(Read),
}

#[derive(clap::Args)]
pub(crate) struct Import {
    #[command(flatten)]
    publication: Publication,
    /// Local regular file. STIX accepts 64 MiB, CWE XML 32 MiB, other inline catalogs 4 MiB.
    #[arg(long)]
    file: PathBuf,
}

#[derive(clap::Args)]
struct Publication {
    /// Reject a change of notebook between approval and import.
    #[arg(long, conflicts_with = "dry_run")]
    expected_engagement: Option<String>,
    /// A new native acquisition ID for this edition.
    snapshot_id: String,
    /// Origin and attribution, recorded verbatim. No URL is fetched.
    #[arg(long)]
    source: String,
    /// Expected lowercase SHA-256. Required to commit.
    #[arg(long, required_unless_present = "dry_run")]
    sha256: Option<String>,
    /// Validate the input and display its digest without opening the notebook.
    #[arg(long)]
    dry_run: bool,
}

#[derive(clap::Subcommand)]
pub(crate) enum Read {
    /// List retained subscription changes, open items by default, oldest first.
    ListInbox(InboxList),
    /// Verify retained changes and summarize their review history, including closed items.
    InboxHistory(InboxHistory),
    /// Read one inbox item and its attributed reviews, verifying linked observations and research.
    InboxItem(InboxDetail),
    /// Replay a retained change from both verified editions.
    DiffInboxItem(InboxDiff),
    /// Find research cited on earlier updates where a record, trace start or relationship changed again.
    InboxImpact(InboxImpact),
    /// Group reasons to revisit each earlier research decision across open intelligence changes.
    ReassessmentQueue(ReassessmentQueue),
    /// Export a page of cited reasons for one exact research decision. Redirect stdout to a private JSON file.
    ReassessmentReport(ReassessmentQueue),
    /// Verify the selected reasons in an exported report against retained history and originals.
    VerifyReassessmentReport(VerifyReport),
    /// List subscriptions, local check times and whether the next check is due.
    ListSubscriptions(List),
    /// Show the last accepted local edition and comparison summaries without fetching.
    SubscriptionStatus(SubscriptionStatus),
    /// Replay one saved query's last subscription update with cited changes.
    DiffSubscription(SubscriptionDiff),
    /// List saved search pins by name. Use the last name with --after.
    ListSearches(List),
    /// Rerun the original verified search or trace.
    RunSearch(RunSearch),
    #[command(skip)]
    DiffSearch(DiffSearch),
    /// Preview a proposed NVD selection without publishing it. Uses already imported snapshots.
    PreviewNvd(NvdPreview),
    /// Show the currently pinned NVD files or a prior set by digest.
    NvdStatus(NvdStatus),
    /// Look up OWASP category links in an explicitly selected MITRE CWE XML edition.
    LookupTop10(Top10Lookup),
    /// Resolve explicit claims against the two exact editions named in a mapping.
    LookupMapping(MappingLookup),
    /// Compare local NVD and KEV claims and optionally resolve cited IDs in a CWE edition.
    LookupCve(CveLookup),
    /// Find a CVE in the selected annual and rolling NVD files.
    LookupNvd(NvdLookup),
    /// Inspect a pending or completed feed checkpoint.
    Status { snapshot_id: String },
    /// List dataset acquisition receipts in snapshot ID order without reading the files.
    List(List),
    /// Recheck an original and return the verified edition manifest.
    Verify { snapshot_id: String },
    /// Search an OWASP Top 10, CSF, mapping, NVD, RSS, STIX, CWE, JSON Lines, catalog or literal list edition. Use kev search for KEV records.
    Search(Search),
    /// Search selected editions by exact identifier or literal text, with citations.
    SearchAcross(SearchAcross),
    /// Follow cited relationships from a record across selected local editions.
    Trace(Trace),
    /// Compare two editions of one dataset by record ID, including KEV.
    Diff(Diff),
}

impl Command {
    pub async fn execute(self, path: &Path) -> Result<Vec<u8>> {
        let result = match self {
            Self::Subscription(input) => {
                return store::execute(path, store::Action::Subscription(input)).await;
            }
            Self::SaveSearch(save) => {
                return store::execute(path, store::Action::SearchWrite(SearchWrite::Save(save)))
                    .await;
            }
            Self::DeleteSearch(del) => {
                return store::execute(path, store::Action::SearchWrite(SearchWrite::Delete(del)))
                    .await;
            }
            Self::CompareSearch { input, remember } => {
                let action = if remember {
                    store::Action::SearchWrite(SearchWrite::Remember(input))
                } else {
                    store::Action::Datasets(Read::DiffSearch(input))
                };
                return store::execute(path, action).await;
            }
            Self::PinNvd(pin) => return store::execute(path, store::Action::PinNvd(pin)).await,
            Self::Read(read) => return store::execute(path, store::Action::Datasets(read)).await,
            Self::ImportTop10(input) => input.import(path).await?,
            Self::ImportCsf { input, filters } => {
                input
                    .import(path, csf::PARSER, |bytes| csf::parse(bytes, filters))
                    .await?
            }
            Self::ImportMapping(input) => {
                input.import(path, mapping::PARSER, mapping::parse).await?
            }
            Self::ImportRss {
                input,
                namespace,
                edition,
                license,
            } => {
                let meta = Catalog::empty(namespace, edition, license, None)?.meta;
                input
                    .import(path, rss::PARSER, |bytes| rss::parse(bytes, meta))
                    .await?
            }
            Self::ImportStix {
                input,
                attack,
                namespace,
                edition,
                license,
            } => {
                let custom = if attack {
                    None
                } else {
                    Some(
                        Catalog::empty(
                            namespace.context("missing namespace")?,
                            edition.context("missing edition")?,
                            license.context("missing license")?,
                            None,
                        )?
                        .meta,
                    )
                };
                input
                    .import(path, stix::PARSER, |bytes| stix::parse(bytes, custom))
                    .await?
            }
            Self::ImportCwe(input) => input.import(path, cwe::PARSER, cwe::parse).await?,
            Self::ImportNvd(input) => input.import(path, None).await?,
            Self::ImportJsonl {
                input,
                namespace,
                edition,
                license,
            } => {
                let meta = Catalog::empty(namespace, edition, license, None)?.meta;
                input.import(path, Some(meta)).await?
            }
            Self::Resume {
                snapshot_id,
                max_batches,
            } => feed::resume(path, &snapshot_id, max_batches).await?,
            Self::Import(input) => input.import(path, JSON, Catalog::json).await?,
            Self::ImportLines {
                input,
                namespace,
                edition,
                license,
                kind,
            } => {
                input
                    .import(path, LINES, |bytes| {
                        Catalog::lines(bytes, &namespace, &edition, &license, &kind)
                    })
                    .await?
            }
        };
        Ok(serde_json::to_vec(&result)?)
    }
}

impl Import {
    fn import(
        self,
        path: &Path,
        parser: &'static str,
        parse: impl FnOnce(&[u8]) -> Result<Catalog>,
    ) -> impl Future<Output = Result<Value>> {
        self.publication
            .publish(path, parser, move || read_file(&self.file, parser), parse)
    }
}

fn read_file(file: &Path, parser: &str) -> Result<Vec<u8>> {
    let limit = inline_limit(parser);
    let mut bytes = Vec::new();
    platform::regular(file)?
        .take(limit + 1)
        .read_to_end(&mut bytes)?;
    ensure!(
        bytes.len() as u64 <= limit,
        "catalog exceeds {} MiB",
        limit >> 20
    );
    Ok(bytes)
}

impl Publication {
    async fn check_owner(&self, root: &Path) -> Result<()> {
        if let Some(expected) = &self.expected_engagement {
            store::inspect(root, async |_, owner| {
                ensure!(owner == expected.as_str(), "engagement identity changed");
                Ok(())
            })
            .await?;
        }
        Ok(())
    }

    async fn publish(
        self,
        path: &Path,
        parser: &'static str,
        load: impl FnOnce() -> Result<Vec<u8>>,
        parse: impl FnOnce(&[u8]) -> Result<Catalog>,
    ) -> Result<Value> {
        store::validate_id(&self.snapshot_id)?;
        store::validate_source(&self.source)?;
        ensure!(
            self.dry_run || self.sha256.is_some(),
            "expected SHA-256 is required"
        );
        ensure!(
            self.sha256.as_deref().is_none_or(is_digest),
            "invalid expected SHA-256"
        );
        let bytes = load()?;
        let digest = store::sha256_hex(&bytes);
        ensure!(
            self.sha256
                .as_ref()
                .is_none_or(|expected| expected == &digest),
            "catalog SHA-256 mismatch"
        );
        let mut catalog = parse(&bytes)?;
        // Only the original and metadata are published. Release potentially large
        // projections before opening the embedded writer.
        catalog.records.clear();
        if self.dry_run {
            return Ok(
                json!({"dry_run":true, "parser":parser, "sha256":digest, "bytes":bytes.len(), "metadata":with_details(serde_json::to_value(&catalog.meta)?, &catalog)}),
            );
        }
        // Publish exactly the bytes that passed validation. Retrying with a
        // different interpretation of a line file must conflict as well.
        let metadata = serde_json::to_string(&catalog.meta)?;
        let input = artifacts::Input::Dataset {
            parser,
            metadata: Some(&metadata),
            bytes: &bytes,
        };
        let guard = platform::lock_engagement(path, true)?;
        let root = platform::locked_root(&guard)?;
        self.check_owner(&root).await?;
        let receipt =
            artifacts::put(&root, &self.snapshot_id, &self.source, input, Some(&digest)).await?;
        Ok(
            json!({"created":receipt["created"], "snapshot":with_details(summary(&receipt)?, &catalog)}),
        )
    }
}

fn metadata(receipt: &Value) -> Result<Metadata> {
    let text = receipt["dataset_meta"]
        .as_str()
        .context("missing dataset metadata")?;
    Ok(serde_json::from_str(text)?)
}

// Older readers strictly decode the cached metadata to list all datasets.
// Add publisher-specific details only after parsing the original.
fn with_details(mut snapshot: Value, catalog: &Catalog) -> Value {
    if let Some(details) = &catalog.top10 {
        snapshot["top10"] = json!(details);
    }
    if let Some(details) = &catalog.csf {
        snapshot["kind"] = Value::Null;
        snapshot["filters"] = json!(catalog.meta.kind);
        snapshot["csf"] = json!(details);
    }
    if let Some(details) = &catalog.mapping {
        snapshot["mapping"] = json!(details);
    }
    if let Some(details) = &catalog.rss {
        snapshot["rss"] = json!(details);
    }
    if let Some(details) = &catalog.cwe {
        snapshot["cwe"] = json!(details);
    }
    if let Some(details) = &catalog.stix {
        snapshot["stix"] = json!(details);
    }
    snapshot
}

fn summary(receipt: &Value) -> Result<Value> {
    let mut snapshot = json!({
        "snapshot_id":receipt["artifact_id"], "engagement_id":receipt["engagement_id"],
        "parser":receipt["dataset_parser"], "sha256":receipt["sha256"], "bytes":receipt["bytes"],
        "source":receipt["source"], "acquired_unix_ms":receipt["acquired_unix_ms"],
        "publisher_authenticated":false
    });
    // Earlier KEV acquisitions have no cached metadata. Read their edition
    // only when the caller explicitly verifies, searches or compares them.
    if receipt["dataset_parser"] != kev::PARSER {
        let meta = metadata(receipt)?;
        snapshot["namespace"] = json!(meta.namespace);
        snapshot["edition"] = json!(meta.edition);
        snapshot["license"] = json!(meta.license);
        if receipt["dataset_parser"] == csf::PARSER {
            snapshot["kind"] = Value::Null;
            snapshot["filters"] = json!(meta.kind);
        } else {
            snapshot["kind"] = json!(meta.kind);
        }
        snapshot["count"] = json!(meta.count);
    }
    Ok(snapshot)
}

struct Edition {
    snapshot: Value,
    records: BTreeMap<String, Value>,
}

async fn load(root: &Path, client: &Client, owner: &str, id: &str) -> Result<Edition> {
    let receipt = artifacts::record(client, owner, id)
        .await?
        .context("snapshot not found")?;
    if receipt.get("feed_plan").is_some() {
        let data = feed::open(root, client, &receipt, true).await?;
        return Ok(Edition {
            snapshot: data.snapshot,
            records: data
                .entries
                .into_iter()
                .map(|(id, (_, _, hash))| (id, Value::String(hash)))
                .collect(),
        });
    }
    inline(root, &receipt)
}

async fn cwe_edition(root: &Path, client: &Client, owner: &str, id: &str) -> Result<Edition> {
    let receipt = artifacts::record(client, owner, id)
        .await?
        .context("CWE snapshot not found")?;
    ensure!(
        receipt["dataset_parser"] == cwe::PARSER,
        "expected a CWE XML snapshot"
    );
    inline(root, &receipt)
}

fn inline_limit(parser: &str) -> u64 {
    match parser {
        cwe::PARSER => cwe::MAX_BYTES,
        stix::PARSER => stix::MAX_BYTES,
        _ => MAX_BYTES,
    }
}

fn framework(root: &Path, receipt: &Value) -> Result<Edition> {
    ensure!(
        matches!(
            receipt["dataset_parser"].as_str(),
            Some(JSON | csf::PARSER | top10::PARSER)
        ),
        "expected a catalog, CSF or Top 10 snapshot"
    );
    read_inline(root, receipt, true)
}

fn inline(root: &Path, receipt: &Value) -> Result<Edition> {
    read_inline(root, receipt, false)
}

fn read_inline(root: &Path, receipt: &Value, cite_catalog: bool) -> Result<Edition> {
    let parser = receipt["dataset_parser"]
        .as_str()
        .context("expected a dataset")?;
    let bytes = artifacts::dataset_bytes(
        root,
        receipt,
        &[
            JSON,
            LINES,
            kev::PARSER,
            cwe::PARSER,
            stix::PARSER,
            rss::PARSER,
            csf::PARSER,
            mapping::PARSER,
            top10::PARSER,
        ],
        inline_limit(parser),
    )?;
    if parser == kev::PARSER {
        let (snapshot, rows) = kev::edition(&bytes, receipt)?;
        let records = if cite_catalog {
            // Pair the validated rows with their original slices before sorting.
            // A KEV extension named "citation" is never authoritative.
            let slices = object_slices(&bytes, &["vulnerabilities"])?;
            ensure!(rows.len() == slices.len(), "KEV citation count mismatch");
            rows.zip(slices)
                .map(|((id, mut row), raw)| {
                    row["citation"] = citation(&bytes, raw, &id);
                    (id, row)
                })
                .collect()
        } else {
            rows.collect()
        };
        return Ok(Edition { snapshot, records });
    }
    let meta = metadata(receipt)?;
    let catalog = if parser == top10::PARSER {
        top10::parse(&bytes)?
    } else if parser == csf::PARSER {
        csf::parse(&bytes, meta.kind.clone().context("missing CSF filters")?)?
    } else if parser == mapping::PARSER {
        mapping::parse(&bytes)?
    } else if parser == stix::PARSER {
        stix::parse(&bytes, meta.kind.is_none().then(|| meta.clone()))?
    } else if parser == rss::PARSER {
        rss::parse(&bytes, meta.clone())?
    } else if parser == cwe::PARSER {
        cwe::parse(&bytes)?
    } else if receipt["dataset_parser"] == LINES {
        Catalog::read_lines(
            &bytes,
            &meta.namespace,
            &meta.edition,
            &meta.license,
            meta.kind.as_deref().context("missing line kind")?,
            cite_catalog,
        )?
    } else {
        Catalog::read_json(&bytes, cite_catalog)?
    };
    ensure!(catalog.meta == meta, "dataset metadata mismatch");
    Ok(Edition {
        snapshot: with_details(summary(receipt)?, &catalog),
        records: catalog.records,
    })
}

impl Read {
    pub fn validate(&self) -> Result<()> {
        match self {
            Self::ListInbox(input) => input.validate(),
            Self::InboxHistory(input) => input.validate(),
            Self::InboxItem(input) => input.validate(),
            Self::DiffInboxItem(input) => input.validate(),
            Self::InboxImpact(input) => input.validate(),
            Self::ReassessmentQueue(input) => input.validate(),
            Self::ReassessmentReport(input) => input.validate_report(),
            Self::VerifyReassessmentReport(input) => input.validate(),
            Self::PreviewNvd(preview) => preview.validate(),
            Self::NvdStatus(status) => status.validate(),
            Self::LookupTop10(lookup) => lookup.validate(),
            Self::LookupMapping(lookup) => lookup.validate(),
            Self::LookupCve(lookup) => lookup.validate(),
            Self::LookupNvd(lookup) => lookup.validate(),
            Self::List(list) | Self::ListSearches(list) | Self::ListSubscriptions(list) => {
                list.validate()
            }
            Self::SubscriptionStatus(input) => input.validate(),
            Self::DiffSubscription(input) => input.validate(),
            Self::RunSearch(input) => input.validate(),
            Self::DiffSearch(input) => input.validate(),
            Self::Status { snapshot_id } | Self::Verify { snapshot_id } => {
                store::validate_id(snapshot_id)
            }
            Self::Search(query) => query.validate(),
            Self::SearchAcross(query) => query.validate(),
            Self::Trace(query) => query.validate(),
            Self::Diff(query) => query.validate(),
        }
    }

    pub async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Vec<u8>> {
        let result = match self {
            Self::PreviewNvd(preview) => preview.apply(root, client, owner).await?,
            Self::SearchAcross(query) => query.apply(root, client, owner).await?,
            Self::Trace(query) => query.apply(root, client, owner).await?,
            Self::NvdStatus(status) => status.apply(client, owner).await?,
            Self::LookupTop10(lookup) => lookup.apply(root, client, owner).await?,
            Self::LookupMapping(lookup) => lookup.apply(root, client, owner).await?,
            Self::LookupCve(lookup) => lookup.apply(root, client, owner).await?,
            Self::LookupNvd(lookup) => lookup.apply(root, client, owner).await?,
            Self::Status { snapshot_id } => feed::status(client, owner, &snapshot_id).await?,
            Self::List(list) => list.apply(client, owner).await?,
            Self::ListInbox(input) => input.apply(client, owner).await?,
            Self::InboxHistory(input) => return Box::pin(input.apply(root, client, owner)).await,
            Self::InboxItem(input) => Box::pin(input.apply(root, client, owner)).await?,
            Self::DiffInboxItem(input) => Box::pin(input.apply(root, client, owner)).await?,
            Self::InboxImpact(input) => Box::pin(input.apply(root, client, owner)).await?,
            Self::ReassessmentQueue(input) => Box::pin(input.apply(root, client, owner)).await?,
            Self::ReassessmentReport(input) => Box::pin(input.report(root, client, owner)).await?,
            Self::VerifyReassessmentReport(input) => {
                return Box::pin(input.apply(root, client, owner)).await;
            }
            Self::ListSubscriptions(list) => subscriptions::list(client, owner, list).await?,
            Self::SubscriptionStatus(input) => input.apply(client, owner).await?,
            Self::DiffSubscription(input) => Box::pin(input.apply(root, client, owner)).await?,
            Self::ListSearches(list) => {
                saved::list(
                    client,
                    owner,
                    list.after.as_deref(),
                    list.limit.unwrap_or(20),
                )
                .await?
            }
            Self::RunSearch(input) => Box::pin(input.apply(root, client, owner)).await?,
            Self::DiffSearch(input) => Box::pin(input.apply(root, client, owner, false)).await?,
            Self::Verify { snapshot_id } => {
                let edition = load(root, client, owner, &snapshot_id).await?;
                json!({"snapshot":edition.snapshot})
            }
            Self::Search(query) => {
                let receipt = artifacts::record(client, owner, &query.snapshot_id)
                    .await?
                    .context("snapshot not found")?;
                if receipt.get("feed_plan").is_some() {
                    let data = feed::open(root, client, &receipt, false).await?;
                    query.feed(data)?
                } else {
                    query.apply(inline(root, &receipt)?)?
                }
            }
            Self::Diff(query) => {
                let before = load(root, client, owner, &query.before_id).await?;
                let after = load(root, client, owner, &query.after_id).await?;
                query.apply(before, after)?
            }
        };
        Ok(serde_json::to_vec(&result)?)
    }
}
